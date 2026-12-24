/* The sweep: a decorative beam swinging back and forth across the fan, SWEEP_MS per pass, with a
 * phosphor-like trail. Each bearing glows by how long ago the beam last crossed it, so at a turn
 * the old trail fades out in place while the beam sweeps back over it. It never gates updates.
 *
 * Cost: the beam is composited in software straight into the working copy of the background,
 * only over the sector lit last frame or this frame (~20 deg), and invalidated as a few row bands
 * whose bounding boxes hug the sector. No image transforms, no LVGL masks. */
#include "scope.h"

#define FOV       ((float)SCOPE_FOV_HALF_DEG)
#define TRAIL_DEG 15.0f     /* trail length behind the beam */
#define DECAY_DEG 5.0f      /* e-folding length of the trail */
#define A_TRAIL   0.55f     /* trail strength right behind the beam */
#define A_EDGE    0.90f     /* the leading edge line */
#define DIM       0.35f     /* sweep strength while the radar sends nothing */
#define BANDS     12        /* row bands per update, before merging */
#define LUT_N     64
#define UT_N      64        /* trail samples across the sector per update */

static struct {
    uint16_t *fb;
    const uint16_t *bg;
    bool init;
    float b, from, lo, hi;  /* beam bearing, edge this pass started at, bearings lit last frame */
    int dir;                /* +1 sweeping right, -1 left */
    float pb;               /* bearing before the last update */
    int pdir;
    float gain;
    float ux, uy;           /* beam direction, unit vector in px space */
    uint8_t lut[LUT_N + 1]; /* trail strength by age (deg behind the beam) */
    float cr, cg, cb;       /* beam colour in RGB565 code units (0..31 / 0..63) */
} W;

/* blending happens in RGB565 code units with an ordered-dither threshold, so a = 0 gives the
 * background pixel back exactly and faint trail pixels dither instead of banding */
static const float THR[16] = {0.03125f, 0.53125f, 0.15625f, 0.65625f, 0.78125f, 0.28125f, 0.90625f, 0.40625f,
                              0.21875f, 0.71875f, 0.09375f, 0.59375f, 0.96875f, 0.46875f, 0.84375f, 0.34375f};

void sc_sweep_init(uint16_t *fb, const uint16_t *bg)
{
    W.fb = fb;
    W.bg = bg;
    for (int i = 0; i <= LUT_N; i++) {
        float a = TRAIL_DEG * i / LUT_N, edge = 1.0f - a / TRAIL_DEG;   /* fades to 0 at the end */
        W.lut[i] = (uint8_t)(255.0f * expf(-a / DECAY_DEG) * LV_MIN(1.0f, edge * 4.0f) + 0.5f);
    }
    W.cr = C_PHOSPHOR.red * 31.0f / 255.0f;
    W.cg = C_PHOSPHOR.green * 63.0f / 255.0f;
    W.cb = C_PHOSPHOR.blue * 31.0f / 255.0f;
}

/* bearings that glow for a beam at b moving dir, whose pass started at `from` */
static void lit(float b, int dir, float from, float *lo, float *hi)
{
    float e = b - dir * TRAIL_DEG, rem = TRAIL_DEG - fabsf(b - from);
    *lo = LV_MIN(b, e);
    *hi = LV_MAX(b, e);
    if (rem > 0) {                                      /* the previous pass, folded at the edge */
        float e3 = from + dir * rem;
        *lo = LV_MIN(*lo, LV_MIN(from, e3));
        *hi = LV_MAX(*hi, LV_MAX(from, e3));
    }
    *lo = LV_MAX(*lo, -FOV);
    *hi = LV_MIN(*hi, FOV);
}

/* degrees since the beam last crossed bearing phi */
static inline float age_of(float phi)
{
    float behind = (W.b - phi) * W.dir, folded = fabsf(W.b - W.from) + fabsf(phi - W.from);
    return behind >= 0 && behind < folded ? behind : folded;
}

/* trail strength (0..1, before the radial factor) of bearing phi */
static float trail_at(float phi)
{
    float age = age_of(phi);
    return age < TRAIL_DEG ? W.lut[(int)(age * (LUT_N / TRAIL_DEG))] * (1.0f / 255.0f) : 0.0f;
}

/* recompose bearings [lo, hi] and invalidate them as row bands that hug the sector.
 * Per pixel this is a table lookup: the trail is sampled across the sector once per update,
 * uniformly in u = tan(bearing) = dx / (dy * k), which each row walks linearly. */
static void compose(float lo, float hi)
{
    const float k = (float)SCOPE_R_X / SCOPE_R_Y, te = tanf(FOV * SC_DEG), irx2 = 1.0f / ((float)SCOPE_R_X * SCOPE_R_X);
    float ulo = tanf(lo * SC_DEG), uhi = tanf(hi * SC_DEG), tab[UT_N + 2];
    float du = (uhi - ulo) / UT_N, idu = du > 1e-6f ? 1.0f / du : 0.0f;
    for (int j = 0; j <= UT_N + 1; j++) tab[j] = W.gain * A_TRAIL * trail_at(sc_atan_deg(ulo + j * du));
    float ex = W.ux / W.uy, ew = 1.7f / W.uy, ea = W.gain * A_EDGE;   /* beam line: x per row, half-window */
    float near = lo > 0 ? lo : hi < 0 ? -hi : 0.0f;     /* bearing nearest straight ahead: the top row */
    int y0 = LV_MAX(SCOPE_APEX_Y - (int)(SCOPE_R_Y * cosf(near * SC_DEG)) - 1, SCOPE_APEX_Y - SCOPE_R_Y);
    int y_end = LV_MIN(SCOPE_APEX_Y, UI_H);                 /* the apex may sit below the screen */
    int bh = (y_end - y0 + BANDS - 1) / BANDS;
    int32_t bx1 = INT32_MAX, bx2 = INT32_MIN, by1 = 0;
    for (int y = y0; y < y_end; y++) {
        float dy = (float)(SCOPE_APEX_Y - y), q = dy / SCOPE_R_Y;
        if (q < 1.0f) {
            float hw = LV_MIN(SCOPE_R_X * sqrtf(1.0f - q * q), dy * k * te);   /* fan half-width */
            float xl = LV_MAX(SCOPE_APEX_X + dy * k * ulo - 4.0f, SCOPE_APEX_X - hw);   /* + edge line */
            float xr = LV_MIN(SCOPE_APEX_X + dy * k * uhi + 4.0f, SCOPE_APEX_X + hw);
            int xa = LV_MAX((int)floorf(xl + 0.5f), 0), xb = LV_MIN((int)floorf(xr + 0.5f), UI_W - 1);
            float t_row = 1.0f / (dy * k), fl = SCOPE_APEX_X - hw, fr = SCOPE_APEX_X + hw;
            float rad_y = 0.55f + 0.45f * q * q, xc = dy * ex;
            const float *thr = THR + (y & 3) * 4;
            const uint16_t *src = W.bg + y * UI_W;
            uint16_t *row = W.fb + y * UI_W;
            for (int x = xa; x <= xb; x++) {
                float dx = (float)(x - SCOPE_APEX_X), fj = (dx * t_row - ulo) * idu, a = 0.0f;
                if (fj >= 0.0f && fj < UT_N + 1) {
                    int j = (int)fj;
                    a = (tab[j] + (tab[j + 1] - tab[j]) * (fj - j)) * (rad_y + 0.45f * dx * dx * irx2);
                }
                float off = fabsf(dx - xc);
                if (off < ew) a += ea * LV_MIN(1.0f, (1.7f - off * W.uy) * (1.0f / 1.1f));
                float m = LV_MIN(x + 0.5f - fl, fr - (x - 0.5f));            /* coverage at the fan edge */
                if (m < 1.0f) a *= LV_MAX(m, 0.0f);
                uint16_t p = src[x];
                if (a > 0.002f) {
                    if (a > 1.0f) a = 1.0f;
                    float t = thr[x & 3];
                    int r = p >> 11, g = (p >> 5) & 63, b = p & 31;
                    r = (int)(r + (W.cr - r) * a + t);
                    g = (int)(g + (W.cg - g) * a + t);
                    b = (int)(b + (W.cb - b) * a + t);
                    p = (uint16_t)(LV_MIN(r, 31) << 11 | LV_MIN(g, 63) << 5 | LV_MIN(b, 31));
                }
                row[x] = p;
            }
            if (xa <= xb) {
                if (bx1 == INT32_MAX) by1 = y;
                bx1 = LV_MIN(bx1, xa);
                bx2 = LV_MAX(bx2, xb);
            }
        }
        if (((y - y0) % bh == bh - 1 || y == y_end - 1) && bx1 != INT32_MAX) {
            sc_dirty(bx1, by1, bx2, y);
            bx1 = INT32_MAX;
            bx2 = INT32_MIN;
        }
    }
}

void sc_sweep_update(uint32_t now_ms, bool dim)
{
    if (!W.fb) return;
    uint32_t ph = now_ms % (2u * SWEEP_MS);
    W.pb = W.b;
    W.pdir = W.dir;
    if (ph < SWEEP_MS) { W.dir = 1;  W.from = -FOV; W.b = -FOV + 2 * FOV * ph / SWEEP_MS; }
    else               { W.dir = -1; W.from = FOV;  W.b = FOV - 2 * FOV * (ph - SWEEP_MS) / SWEEP_MS; }
    if (!W.init) { W.pb = W.b; W.pdir = W.dir; }
    W.gain = dim ? DIM : 1.0f;
    float vx = SCOPE_R_X * sinf(W.b * SC_DEG), vy = SCOPE_R_Y * cosf(W.b * SC_DEG), n = sqrtf(vx * vx + vy * vy);
    W.ux = vx / n;
    W.uy = vy / n;
    float lo, hi;
    lit(W.b, W.dir, W.from, &lo, &hi);
    if (W.init) {                                       /* what glowed last frame must be repainted too */
        lo = LV_MIN(lo, W.lo);
        hi = LV_MAX(hi, W.hi);
    }
    compose(lo, hi);
    lit(W.b, W.dir, W.from, &W.lo, &W.hi);
    W.init = true;
}

static bool between(float v, float a, float b) { return v >= LV_MIN(a, b) && v <= LV_MAX(a, b); }

bool sc_sweep_crossed(float bearing)
{
    if (!W.init || W.pb == W.b) return false;
    if (W.pdir == W.dir) return between(bearing, W.pb, W.b);
    float edge = W.pdir * FOV;                          /* turned at an edge in between */
    return between(bearing, W.pb, edge) || between(bearing, edge, W.b);
}
