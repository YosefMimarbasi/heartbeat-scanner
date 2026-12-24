/* The radar scope: one 800x480 canvas (background + composited sweep), fixed range and bearing
 * labels, and the targets drawn on top. See scope.h for how the redraw is kept small. */
#include "scope.h"
#include <string.h>

#define SC_MAX_DIRTY 64      /* rects collected per update */
#define SC_MAX_INV   18      /* rects handed to LVGL per update: its buffer holds 32 (more = full redraw),
                              * and the HUD needs the rest */

static struct {
    lv_obj_t *canvas;
    uint16_t *fb;
    lv_area_t dirty[SC_MAX_DIRTY];
    int ndirty;
} S;

/* ---------- small maths shared by the scope files ---------- */

float sc_atan_deg(float t)
{
    bool inv = t > 1.0f || t < -1.0f;
    float u = inv ? 1.0f / t : t, u2 = u * u;
    float a = u * (0.99997726f + u2 * (-0.33262347f + u2 * (0.19354346f + u2 * (-0.11643287f
              + u2 * (0.05265332f - u2 * 0.01172120f)))));
    if (inv) a = (t > 0 ? 1.5707963f : -1.5707963f) - a;
    return a * 57.29578f;
}

bool sc_in_fan(float x, float y, float inset)
{
    static float ex, ey;                                   /* unit vector of the right fan edge, px */
    if (ex == 0) {
        float vx = SCOPE_R_X * sinf(SCOPE_FOV_HALF_DEG * SC_DEG), vy = SCOPE_R_Y * cosf(SCOPE_FOV_HALF_DEG * SC_DEG);
        float n = sqrtf(vx * vx + vy * vy);
        ex = vx / n;
        ey = vy / n;
    }
    float dx = x - SCOPE_APEX_X, dy = SCOPE_APEX_Y - y;
    if (dy < inset) return false;
    if (fabsf(dx) * ey - dy * ex > -inset) return false;  /* beyond a fan edge */
    float X = dx / SCOPE_R_X, Y = dy / SCOPE_R_Y;
    return sqrtf(X * X + Y * Y) * SCOPE_R_Y <= SCOPE_R_Y - inset;
}

uint16_t sc_dither565(int r, int g, int b, int x, int y)
{
    static const uint8_t M[16] = {0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5};
    int m = M[(y & 3) * 4 + (x & 3)];                      /* 0..15 */
    int r5 = (r * 31 * 16 + 255 * m + 127) / (255 * 16);
    int g6 = (g * 63 * 16 + 255 * m + 127) / (255 * 16);
    int b5 = (b * 31 * 16 + 255 * m + 127) / (255 * 16);
    r5 = LV_CLAMP(0, r5, 31);
    g6 = LV_CLAMP(0, g6, 63);
    b5 = LV_CLAMP(0, b5, 31);
    return (uint16_t)(r5 << 11 | g6 << 5 | b5);
}

/* ---------- dirty rectangles ---------- */

static int32_t area_of(const lv_area_t *a) { return lv_area_get_width(a) * lv_area_get_height(a); }

static lv_area_t joined(const lv_area_t *a, const lv_area_t *b)
{
    lv_area_t u = {LV_MIN(a->x1, b->x1), LV_MIN(a->y1, b->y1), LV_MAX(a->x2, b->x2), LV_MAX(a->y2, b->y2)};
    return u;
}

/* merge the pair whose union adds the fewest pixels that nobody asked to redraw */
static void merge_cheapest(void)
{
    int bi = 0, bj = 1;
    int32_t best = INT32_MAX;
    for (int i = 0; i < S.ndirty; i++) {
        for (int j = i + 1; j < S.ndirty; j++) {
            const lv_area_t *a = &S.dirty[i], *b = &S.dirty[j];
            lv_area_t u = joined(a, b);
            int32_t cost = area_of(&u) - area_of(a) - area_of(b);
            if (sc_overlap(a, b)) {                         /* pixels counted twice above */
                lv_area_t o = {LV_MAX(a->x1, b->x1), LV_MAX(a->y1, b->y1), LV_MIN(a->x2, b->x2), LV_MIN(a->y2, b->y2)};
                cost += area_of(&o);
            }
            if (cost < best) { best = cost; bi = i; bj = j; }
        }
    }
    S.dirty[bi] = joined(&S.dirty[bi], &S.dirty[bj]);
    S.dirty[bj] = S.dirty[--S.ndirty];
}

void sc_dirty(int32_t x1, int32_t y1, int32_t x2, int32_t y2)
{
    lv_area_t r = {LV_MAX(x1, 0), LV_MAX(y1, 0), LV_MIN(x2, UI_W - 1), LV_MIN(y2, UI_H - 1)};
    if (r.x1 > r.x2 || r.y1 > r.y2) return;
    for (int i = 0; i < S.ndirty; i++) {                    /* overlapping and cheaper as one: join */
        const lv_area_t *d = &S.dirty[i];
        if (!sc_overlap(&r, d)) continue;
        lv_area_t u = joined(&r, d);
        if (area_of(&u) > area_of(&r) + area_of(d)) continue;
        S.dirty[i] = S.dirty[--S.ndirty];
        sc_dirty(u.x1, u.y1, u.x2, u.y2);                   /* the union may now join another */
        return;
    }
    if (S.ndirty == SC_MAX_DIRTY) merge_cheapest();
    S.dirty[S.ndirty++] = r;
}

static void dirty_flush(void)
{
    while (S.ndirty > SC_MAX_INV) merge_cheapest();
    for (int i = 0; i < S.ndirty; i++) lv_obj_invalidate_area(S.canvas, &S.dirty[i]);
    S.ndirty = 0;
}

/* ---------- fixed labels (text never goes into the baked background) ---------- */

/* Boxes labels must keep clear of: the HUD's list, then every label already placed. */
static lv_area_t keep[24];
static int nkeep;

static const lv_area_t HUD_LIST = {12, 360, 150, 472};     /* the HUD's target list (reserved by the shell) */

static bool fits(const lv_area_t *a, bool inside)
{
    if (a->x1 < 2 || a->y1 < 1 || a->x2 > UI_W - 3 || a->y2 > UI_H - 2) return false;
    for (int i = 0; i < nkeep; i++)
        if (sc_overlap(a, &keep[i])) return false;
    if (inside) {                                           /* wholly inside the fan, corners and all */
        int32_t xs[2] = {a->x1, a->x2}, ys[2] = {a->y1, a->y2};
        for (int i = 0; i < 4; i++)
            if (!sc_in_fan(xs[i & 1], ys[i >> 1], 2)) return false;
    }
    return true;
}

/* put txt next to point p: pushed off a line through p along unit normal n until the box clears
 * it, then slid along unit direction d (both ways, up to max px) until it fits on screen and
 * clear of everything placed so far. Returns false (and draws nothing) when it fits nowhere. */
static bool place(const char *txt, sc_pt_t p, sc_pt_t n, sc_pt_t d, int max, bool inside)
{
    int32_t w = lv_text_get_width(txt, (uint32_t)strlen(txt), F_HUD_XS, 0), h = lv_font_get_line_height(F_HUD_XS);
    float push = w * 0.5f * fabsf(n.x) + h * 0.5f * fabsf(n.y) + 3.0f;
    for (int k = 0; k <= 2 * max; k += 2) {
        float s = (k / 2) % 2 ? -(float)(k / 4 + 1) * 2 : (float)(k / 4) * 2;   /* 0, -2, 2, -4, 4 ... */
        float cx = p.x + n.x * push + d.x * s, cy = p.y + n.y * push + d.y * s;
        lv_area_t a = {(int32_t)lroundf(cx - w * 0.5f), (int32_t)lroundf(cy - h * 0.5f), 0, 0};
        a.x2 = a.x1 + w - 1;
        a.y2 = a.y1 + h - 1;
        if (!fits(&a, inside)) continue;
        lv_obj_t *l = lv_label_create(S.canvas);
        lv_label_set_text_static(l, txt);
        lv_obj_set_style_text_font(l, F_HUD_XS, 0);
        lv_obj_set_style_text_color(l, C_TEXT_2, 0);
        lv_obj_set_pos(l, a.x1, a.y1);
        if (nkeep < (int)(sizeof keep / sizeof keep[0])) keep[nkeep++] = (lv_area_t){a.x1 - 3, a.y1 - 1, a.x2 + 3, a.y2 + 1};
        return true;
    }
    return false;
}

static sc_pt_t unit(float x, float y) { float n = sqrtf(x * x + y * y); return (sc_pt_t){x / n, y / n}; }

static void labels_create(void)
{
    nkeep = 0;
    if (HUD_LIST.x2 >= HUD_LIST.x1) keep[nkeep++] = HUD_LIST;
    /* bearings first (they are pinned to the rim; ring labels can slide), just inside the rim, beside each spoke's end on the side towards straight ahead */
    static const char *const brg[] = {"60L", "30L", "0", "30R", "60R"};
    for (int i = 0; i < 5; i++) {
        float a = (i - 2) * 30.0f, sa = sinf(a * SC_DEG), ca = cosf(a * SC_DEG);
        sc_pt_t out = unit(sa / SCOPE_R_X, -ca / SCOPE_R_Y);   /* ellipse normal, outwards */
        sc_pt_t tan = unit(SCOPE_R_X * ca, SCOPE_R_Y * sa);     /* along the rim, clockwise */
        sc_pt_t q = sc_polar(a, 1.0f);
        float side = a > 0 ? -1.0f : 1.0f;                     /* towards 0 (the "0" goes right) */
        int32_t w = lv_text_get_width(brg[i], (uint32_t)strlen(brg[i]), F_HUD_XS, 0);
        q.x += tan.x * side * (w * 0.5f + 5);
        q.y += tan.y * side * (w * 0.5f + 5);
        place(brg[i], q, (sc_pt_t){-out.x, -out.y}, tan, 60, true);
    }
    /* distances at both ends of every ring, just inside the fan edges, below the ring line */
    static const char *const ring[] = {"1 m", "2 m", "3 m", "4 m", "5 m", "6 m"};
    float back = lv_font_get_line_height(F_HUD_XS) * 0.5f + 4;     /* off the ring, towards the apex */
    for (int k = SCOPE_RANGE_M; k >= 1; k--)
        for (int sgn = -1; sgn <= 1; sgn += 2) {
            float a = sgn * (float)SCOPE_FOV_HALF_DEG;
            sc_pt_t e = unit(SCOPE_R_X * sinf(a * SC_DEG), -SCOPE_R_Y * cosf(a * SC_DEG));   /* out along the edge */
            sc_pt_t in = {e.y, -e.x};
            if (in.y > 0) in = (sc_pt_t){-in.x, -in.y};     /* into the fan is upwards */
            sc_pt_t q = sc_polar(a, (float)k / SCOPE_RANGE_M);
            sc_pt_t at = {q.x - e.x * back, q.y - e.y * back};
            if (!place(ring[k - 1], at, in, e, 30, true))          /* no room inside (the 6 m tips): */
                place(ring[k - 1], at, (sc_pt_t){-in.x, -in.y}, e, 30, false);   /* just outside the edge */
        }
}

static void draw_cb(lv_event_t *e) { sc_targets_draw(lv_event_get_layer(e)); }

/* ---------- public ---------- */

lv_obj_t *scope_create(lv_obj_t *parent)
{
    const uint16_t *bg = sc_bg_create();
    S.fb = SCOPE_MALLOC((size_t)UI_W * UI_H * 2);
    if (!bg || !S.fb) {                                     /* no memory: say so instead of crashing */
        lv_obj_t *l = lv_label_create(parent);
        lv_label_set_text_static(l, "SCOPE: OUT OF MEMORY");
        lv_obj_set_style_text_color(l, C_WARN, 0);
        lv_obj_center(l);
        return l;
    }
    memcpy(S.fb, bg, (size_t)UI_W * UI_H * 2);
    S.canvas = lv_canvas_create(parent);
    lv_canvas_set_buffer(S.canvas, S.fb, UI_W, UI_H, LV_COLOR_FORMAT_RGB565);
    lv_obj_set_pos(S.canvas, 0, 0);
    lv_obj_remove_flag(S.canvas, LV_OBJ_FLAG_CLICKABLE | LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_event_cb(S.canvas, draw_cb, LV_EVENT_DRAW_POST, NULL);   /* targets over labels */
    labels_create();
    sc_blips_create();
    sc_sweep_init(S.fb, bg);
    return S.canvas;
}

void scope_update(const radar_frame_t *f, uint32_t now_ms)
{
    if (!S.canvas || !f) return;
    bool no_data = f->link == RADAR_LINK_NO_DATA || f->sensor == RADAR_SENSOR_NONE;
    sc_sweep_update(now_ms, no_data);
    sc_targets_update(f, now_ms);
    dirty_flush();
}
