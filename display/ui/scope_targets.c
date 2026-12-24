/* Targets on the scope: one track per radar id, smoothed every frame between sensor frames.
 *  - LD2450 (has_angle): a dot at the person's true distance and bearing. Moving = lime filled dot
 *    with a history trail; still = green hollow ring. A glow sits under each and flares when the
 *    beam passes. Off the fan (beyond 6 m or 60 deg): clamped to the edge with a chevron.
 *  - LD2410B (range only): an elliptical arc across the whole fan at that distance, solid when
 *    moving, dashed when still. Never a dot: that sensor has no bearing.
 *  - Both sensors: LD2450 dots as above. A dot the LD2410B is holding (the LD2450 lost them) is a
 *    dimmer still ring that breathes slowly at its last position. LD2410B returns that no dot
 *    accounts for are faint arcs that fade in and out (slots A[], one for moving, one for still).
 * Drawing reads only each track's drawn_t copy; every change to it invalidates the old and new
 * areas (through sc_dirty), so only what changed is redrawn. */
#include "scope.h"
#include <stdio.h>
#include <string.h>

#define NT        RADAR_MAX_TARGETS
#define TAU_MS    120.0f    /* position smoothing between ~10 Hz sensor frames */
#define SNAP_M    1.5f      /* a slot that jumps further than this in one frame snaps instead of gliding */
#define FADE_MS   1000      /* a person who disappears fades out over this */
#define FLARE_MS  300       /* glow flare after the beam passes */
#define HIST_N    8         /* trail points, one every HIST_MS: the last 2 s */
#define HIST_MS   250
#define GLOW_R    24        /* half-size of the area a dot, its glow and its ping ring can cover */
#define ARC_EVERY 3         /* range arcs move every 3rd frame (~10 Hz, the sensor's rate), each slot
                             * on its own frame: a move redraws the whole arc, so never two at once */
#define ARC_PAD   5         /* glow (7 px) half-width + 1 */
#define ARC_GLOW  7
#define FAINT     102       /* both sensors: unclaimed LD2410B arcs at 40% of the LD2410B-only look */
#define BREATH_MS 2000      /* a held dot's breathing period */
#define FADEIN_MS 500       /* faint arcs fade in over this */

/* where a range arc is cut into invalidation rects: short pieces where the arc runs diagonally
 * (a diagonal piece's bounding box is mostly empty), long ones where it is flat or steep */
static const float ARC_CUT[] = {-60.0f, -52.5f, -45.0f, -37.5f, -27.5f, -17.5f, 17.5f, 27.5f, 37.5f, 45.0f, 52.5f, 60.0f};
#define ARC_PIECES ((int)(sizeof ARC_CUT / sizeof ARC_CUT[0]) - 1)

typedef struct {            /* what is on screen for one track */
    bool on, arc, moving, out, faint;
    uint8_t opa, flare, nh, id;
    int16_t x, y;           /* dot centre, px */
    int16_t cx, cy;         /* chevron direction x100 when out of view */
    int16_t r;              /* range arc: vertical radius, px */
    int16_t hx[HIST_N], hy[HIST_N];
} drawn_t;

typedef struct {
    bool used, alive, angle, moving, held, faint;
    uint8_t id, nh;
    float x, y, r;          /* smoothed position (m, x right, y ahead) and range (m) */
    float tx, ty, tr;       /* latest sensor values */
    float hx[HIST_N], hy[HIST_N];   /* trail, newest first */
    uint32_t gone_ms, flare_ms, hist_ms, born_ms;
    drawn_t d;
} track_t;

#define NS (2 * NT)          /* slots: 0..NT-1 people by radar id, then ghosts fading where people left */
static track_t T[NS];
static track_t A[2];        /* both sensors: faint unclaimed-return arcs, [0] moving, [1] still */
static uint32_t last_ms, frame_no;

static lv_color_t col_of(bool moving) { return moving ? C_MOVING : C_PHOSPHOR; }

/* ---------- invalidation of drawn state ---------- */

static void inval_dot(const drawn_t *d)
{
    if (!d->on || d->arc) return;
    sc_dirty(d->x - GLOW_R, d->y - GLOW_R, d->x + GLOW_R, d->y + GLOW_R);
    if (d->out) {
        int32_t cx = d->x + d->cx * 16 / 100, cy = d->y + d->cy * 16 / 100;
        sc_dirty(cx - 9, cy - 9, cx + 9, cy + 9);
    }
    if (d->nh) {                                            /* the line from the dot to the trail */
        sc_dirty(LV_MIN(d->x, d->hx[0]) - 3, LV_MIN(d->y, d->hy[0]) - 3,
                 LV_MAX(d->x, d->hx[0]) + 3, LV_MAX(d->y, d->hy[0]) + 3);
    }
}

static void inval_trail(const drawn_t *d)
{
    if (!d->on || d->arc) return;
    for (int i = 0; i < d->nh; i++) {
        int32_t x2 = i + 1 < d->nh ? d->hx[i + 1] : d->hx[i], y2 = i + 1 < d->nh ? d->hy[i + 1] : d->hy[i];
        sc_dirty(LV_MIN(d->hx[i], x2) - 4, LV_MIN(d->hy[i], y2) - 4, LV_MAX(d->hx[i], x2) + 4, LV_MAX(d->hy[i], y2) + 4);
    }
}

/* a range arc between radii r0 and r1 (px, vertical), as ARC_PIECES rects; with send false only
 * returns their summed area */
static float arc_span(int32_t r0, int32_t r1, bool send)
{
    float area = 0;
    for (int s = 0; s < ARC_PIECES; s++) {
        float a0 = ARC_CUT[s], a1 = ARC_CUT[s + 1], x1 = 1e9f, y1 = 1e9f, x2 = -1e9f, y2 = -1e9f;
        for (int k = 0; k < 6; k++) {                       /* ends at both radii, + the top if inside */
            float a = k % 3 == 0 ? a0 : k % 3 == 1 ? a1 : (a0 < 0 && a1 > 0 ? 0.0f : a0);
            sc_pt_t p = sc_polar(a, (k < 3 ? r0 : r1) / (float)SCOPE_R_Y);
            x1 = LV_MIN(x1, p.x); y1 = LV_MIN(y1, p.y); x2 = LV_MAX(x2, p.x); y2 = LV_MAX(y2, p.y);
        }
        area += (x2 - x1 + 2 * ARC_PAD + 2) * (y2 - y1 + 2 * ARC_PAD + 2);
        if (send) sc_dirty((int32_t)x1 - ARC_PAD, (int32_t)y1 - ARC_PAD, (int32_t)x2 + ARC_PAD + 1, (int32_t)y2 + ARC_PAD + 1);
    }
    return area;
}

static void inval_arc(const drawn_t *o, const drawn_t *n)
{
    bool a = o->on && o->arc, b = n->on && n->arc;
    int32_t lo = LV_MIN(o->r, n->r), hi = LV_MAX(o->r, n->r);
    if (a && b && (hi - lo <= 2 * ARC_PAD                   /* a move: one set of rects covering both */
                   || arc_span(lo, hi, false) <= arc_span(lo, lo, false) + arc_span(hi, hi, false))) {
        arc_span(lo, hi, true);                             /* ... when that is no bigger than two sets */
        return;
    }
    if (a) arc_span(o->r, o->r, true);
    if (b) arc_span(n->r, n->r, true);
}

static void apply(track_t *t, const drawn_t *n)
{
    drawn_t *o = &t->d;
    bool dot = o->on != n->on || o->arc != n->arc || o->moving != n->moving || o->out != n->out || o->x != n->x
               || o->y != n->y || o->cx != n->cx || o->cy != n->cy || o->opa != n->opa || o->flare != n->flare
               || o->nh != n->nh || (n->nh && (o->hx[0] != n->hx[0] || o->hy[0] != n->hy[0]));
    bool trail = o->nh != n->nh || o->opa != n->opa || memcmp(o->hx, n->hx, sizeof o->hx) || memcmp(o->hy, n->hy, sizeof o->hy);
    bool arc = o->on != n->on || o->arc != n->arc || o->r != n->r || o->moving != n->moving || o->opa != n->opa
               || o->faint != n->faint;
    if (dot) { inval_dot(o); inval_dot(n); }
    if (trail) { inval_trail(o); inval_trail(n); }
    if (arc) inval_arc(o, n);
    *o = *n;
}

/* ---------- per-frame update ---------- */

static void history(track_t *t, uint32_t now)
{
    if (now - t->hist_ms < HIST_MS) return;
    t->hist_ms = now;
    if (t->alive && t->moving && t->angle && !t->held) {    /* newest first */
        memmove(&t->hx[1], &t->hx[0], (HIST_N - 1) * sizeof(float));
        memmove(&t->hy[1], &t->hy[0], (HIST_N - 1) * sizeof(float));
        t->hx[0] = t->x;
        t->hy[0] = t->y;
        if (t->nh < HIST_N) t->nh++;
    } else if (t->nh) {
        t->nh--;                                            /* standing still or gone: trail runs out */
    }
}

static void build(track_t *t, drawn_t *n, uint32_t now)
{
    memset(n, 0, sizeof *n);
    n->on = true;
    n->id = t->id;
    n->moving = t->moving && !t->held;
    n->arc = !t->angle;
    n->faint = t->faint;
    uint32_t gone = t->alive ? 0 : now - t->gone_ms;
    n->opa = (uint8_t)((255 - LV_MIN(gone, FADE_MS) * 255 / FADE_MS) & ~7u);
    if (t->faint) n->opa = (uint8_t)LV_MIN(n->opa, LV_MIN(now - t->born_ms, FADEIN_MS) * 255 / FADEIN_MS);
    uint32_t fl = now - t->flare_ms;
    n->flare = t->flare_ms && fl < FLARE_MS ? (uint8_t)(((FLARE_MS - fl) * 15 / FLARE_MS) * 17) : 0;
    if (n->arc) {                                           /* moves (and fades) at ARC_MS steps only */
        const drawn_t *o = &t->d;
        int16_t r = (int16_t)(LV_MIN(t->r / SCOPE_RANGE_M, 1.0f) * SCOPE_R_Y + 0.5f);
        int slot = (int)(t - T), phase = t->faint ? (int)(t - A) : slot < NT ? slot : 2;   /* LD2410B arcs:
                                                         * slots 0-1, ghosts 2; faint ones (dots in 0-2) 0-1 */
        bool same = o->on && o->arc && o->moving == n->moving, due = (frame_no + (uint32_t)phase) % ARC_EVERY == 0;
        if (n->opa < 255) n->opa = (uint8_t)LV_MIN(255, (n->opa + 63) / 64 * 64);   /* fades in 4 steps */
        if (same && (!due || (LV_ABS(r - o->r) < 2 && n->opa == o->opa))) {
            n->r = o->r;                                    /* not its turn, or a 1 px wobble: stays put */
            n->opa = o->opa;
        } else {
            n->r = r;
        }
        return;
    }
    float X = t->x / SCOPE_RANGE_M, Y = t->y / SCOPE_RANGE_M, fov = SCOPE_FOV_HALF_DEG;
    float rho = sqrtf(X * X + Y * Y), brg = atan2f(X, Y) / SC_DEG;
    bool was = t->d.on && t->d.out;                         /* chevron only when clearly beyond (noise) */
    n->out = rho > (was ? 1.01f : 1.04f) || fabsf(brg) > fov + (was ? 0.5f : 1.0f);
    sc_pt_t p = {SCOPE_PX_X(t->x), SCOPE_PX_Y(t->y)};
    if (rho > 1.0f || fabsf(brg) > fov) {                   /* pinned to the edge of the fan */
        sc_pt_t c = sc_polar(LV_CLAMP(-fov, brg, fov), LV_MIN(rho, 1.0f));
        float vx = p.x - c.x, vy = p.y - c.y, len = sqrtf(vx * vx + vy * vy);
        if (len < 0.5f) { vx = sinf(brg * SC_DEG); vy = -cosf(brg * SC_DEG); len = 1; }
        n->cx = (int16_t)(vx / len * 100);                  /* the chevron points the way out */
        n->cy = (int16_t)(vy / len * 100);
        if (n->out) { c.x -= vx / len * 16; c.y -= vy / len * 16; }   /* chevron tip on the edge line */
        p = c;
    }
    if (p.y > UI_H - (was ? 11 : 8)) {                      /* close by, wide: below the screen's edge */
        if (!n->out) { n->out = true; n->cx = 0; n->cy = 100; }
        p.y = UI_H - 18;                                    /* chevron tip on the bottom row */
    }
    p.x = LV_CLAMP(8.0f, p.x, UI_W - 9.0f);
    n->x = (int16_t)lroundf(p.x);
    n->y = (int16_t)lroundf(p.y);
    if (t->held) {                                          /* last known position: dimmer, breathing */
        float b = 0.5f - 0.5f * cosf((now % BREATH_MS) * (2.0f * 3.14159265f / BREATH_MS));
        n->opa = (uint8_t)(n->opa * (140 + (int)(b * 4 + 0.5f) * 16) / 255);    /* 55-80%, 5 steps */
        n->flare = 0;
    }
    const drawn_t *o = &t->d;                               /* a still person's jitter: hold under 2 px */
    if (!n->moving && o->on && !o->arc && !o->moving && LV_ABS(n->x - o->x) < 2 && LV_ABS(n->y - o->y) < 2) {
        n->x = o->x;
        n->y = o->y;
    }
    for (int i = 0; !t->held && i < t->nh; i++) {          /* trail points inside the fan only */
        float hx = SCOPE_PX_X(t->hx[i]), hy = SCOPE_PX_Y(t->hy[i]);
        if (!sc_in_fan(hx, hy, 0)) break;
        n->hx[n->nh] = (int16_t)lroundf(hx);
        n->hy[n->nh] = (int16_t)lroundf(hy);
        n->nh++;
    }
}

/* a person left: a ghost slot takes over what is on screen and fades it, the id's slot is free */
static void to_ghost(track_t *t, uint32_t now)
{
    track_t *g = NULL;
    for (int i = NT; i < NS && !g; i++)
        if (!T[i].used) g = &T[i];
    if (!g) {                                               /* all busy: the most faded gives way */
        g = &T[NT];
        for (int i = NT + 1; i < NS; i++)
            if (now - T[i].gone_ms > now - g->gone_ms) g = &T[i];
        drawn_t off;
        memset(&off, 0, sizeof off);
        apply(g, &off);
    }
    *g = *t;
    g->alive = false;
    g->gone_ms = now;
    memset(t, 0, sizeof *t);
}

/* both sensors: LD2410B returns no dot accounts for, as faint arcs that fade in and out */
static void arcs_update(const radar_frame_t *f, bool data, uint32_t now, float k)
{
    bool seen[2] = {false, false};
    int n_arc = data && f->sensor == RADAR_SENSOR_BOTH ? LV_MIN((int)f->arc_count, 2) : 0;
    for (int i = 0; i < n_arc; i++) {
        int s = f->arc[i].moving ? 0 : 1;
        if (seen[s]) s ^= 1;                                /* two of a kind: the other slot */
        seen[s] = true;
        track_t *t = &A[s];
        float r = f->arc[i].range_mm / 1000.0f;
        if (!t->used) {                                     /* appears where it is, fading in */
            memset(t, 0, sizeof *t);
            t->used = t->faint = true;
            t->r = r;
            t->born_ms = now;
        } else if (!t->alive) {                             /* back while fading out: fades in from there */
            t->born_ms = now - (FADE_MS - LV_MIN(now - t->gone_ms, FADE_MS)) * FADEIN_MS / FADE_MS;
        }
        t->alive = true;
        t->moving = f->arc[i].moving;
        t->tr = r;
        if (fabsf(t->tr - t->r) > SNAP_M) t->r = t->tr;
    }
    for (int s = 0; s < 2; s++) {
        track_t *t = &A[s];
        drawn_t n;
        memset(&n, 0, sizeof n);
        if (t->used && t->alive && !seen[s]) { t->alive = false; t->gone_ms = now; }
        if (t->used && !t->alive && now - t->gone_ms >= FADE_MS) t->used = false;
        if (t->used) {
            if (t->alive) t->r += (t->tr - t->r) * k;
            build(t, &n, now);
        }
        apply(t, &n);
    }
}

void sc_targets_update(const radar_frame_t *f, uint32_t now)
{
    float dt = last_ms ? (float)(now - last_ms) : 0.0f, k = dt > 0 ? 1.0f - expf(-dt / TAU_MS) : 1.0f;
    last_ms = now;
    frame_no++;
    bool data = f->link != RADAR_LINK_NO_DATA && f->sensor != RADAR_SENSOR_NONE, seen[NT] = {false};
    for (int i = 0; data && i < NT; i++) {
        const radar_target_t *s = &f->target[i];
        int id = s->id >= 1 && s->id <= NT ? s->id : i + 1;
        if (!s->valid || seen[id - 1]) continue;
        seen[id - 1] = true;
        track_t *t = &T[id - 1];
        if (t->used && t->angle != s->has_angle) to_ghost(t, now);   /* the sensor changed under it */
        bool fresh = !t->used;
        t->used = t->alive = true;
        t->id = (uint8_t)id;
        t->angle = s->has_angle;
        t->moving = s->moving;
        t->held = s->held;
        t->tx = s->x_mm / 1000.0f;
        t->ty = s->y_mm / 1000.0f;
        t->tr = s->range_mm / 1000.0f;
        float jump = t->angle ? hypotf(t->tx - t->x, t->ty - t->y) : fabsf(t->tr - t->r);
        if (fresh || jump > SNAP_M) {                       /* appears where they are, no glide */
            t->x = t->tx;
            t->y = t->ty;
            t->r = t->tr;
            t->nh = 0;
            t->hist_ms = now;
        }
    }
    for (int i = 0; i < NT; i++)
        if (T[i].used && !seen[i]) to_ghost(&T[i], now);
    for (int j = 0; j < NS; j++) {                          /* ghosts first */
        int i = (j + NT) % NS;
        track_t *t = &T[i];
        drawn_t n;
        if (t->used && !t->alive && now - t->gone_ms >= FADE_MS) t->used = false;
        if (!t->used) {
            memset(&n, 0, sizeof n);
            apply(t, &n);
            continue;
        }
        if (t->alive) {
            t->x += (t->tx - t->x) * k;
            t->y += (t->ty - t->y) * k;
            t->r += (t->tr - t->r) * k;
            if (t->angle && sc_sweep_crossed(atan2f(t->x, t->y) / SC_DEG)) t->flare_ms = now;
        }
        history(t, now);
        build(t, &n, now);
        apply(t, &n);
    }
    arcs_update(f, data, now, k);
}

/* ---------- drawing (from drawn_t only) ---------- */

static void dot_shape(lv_layer_t *l, int32_t x, int32_t y, int32_t d, lv_color_t c, lv_opa_t opa, bool filled, int32_t bw)
{
    lv_draw_rect_dsc_t r;
    lv_draw_rect_dsc_init(&r);
    r.radius = LV_RADIUS_CIRCLE;
    r.bg_color = c;
    r.bg_opa = filled ? opa : LV_OPA_TRANSP;
    r.border_color = c;
    r.border_width = filled ? 0 : bw;
    r.border_opa = opa;
    lv_area_t a = {x - d / 2, y - d / 2, x - d / 2 + d - 1, y - d / 2 + d - 1};
    lv_draw_rect(l, &r, &a);
}

static void seg_caps(lv_layer_t *l, float x1, float y1, float x2, float y2, int32_t w, lv_color_t c, lv_opa_t opa,
                     bool r1, bool r2)
{
    lv_draw_line_dsc_t d;
    lv_draw_line_dsc_init(&d);
    d.color = c;
    d.width = w;
    d.opa = opa;
    d.round_start = r1;
    d.round_end = r2;
    d.p1.x = (int32_t)lroundf(x1); d.p1.y = (int32_t)lroundf(y1);
    d.p2.x = (int32_t)lroundf(x2); d.p2.y = (int32_t)lroundf(y2);
    lv_draw_line(l, &d);
}

static void seg(lv_layer_t *l, float x1, float y1, float x2, float y2, int32_t w, lv_color_t c, lv_opa_t opa)
{
    seg_caps(l, x1, y1, x2, y2, w, c, opa, true, true);
}

static void draw_arc(lv_layer_t *l, const drawn_t *d)
{
    lv_color_t c = col_of(d->moving);
    uint32_t opa = d->faint ? d->opa * FAINT / 255u : d->opa;
    float rho = d->r / (float)SCOPE_R_Y, step = d->moving ? 5.0f : 2.5f;
    for (int pass = 0; pass < 2; pass++) {                  /* soft glow, then the line */
        int i = 0;
        for (float a = -SCOPE_FOV_HALF_DEG; a < SCOPE_FOV_HALF_DEG - 0.01f; a += step, i++) {
            if (!d->moving && (i & 1)) continue;            /* still: dashed */
            sc_pt_t p = sc_polar(a, rho), q = sc_polar(a + step, rho);
            bool first = a < -SCOPE_FOV_HALF_DEG + 0.01f, last = a + step > SCOPE_FOV_HALF_DEG - 0.01f;
            bool round = !d->moving;                        /* solid: butt joints, so no beads at them */
            seg_caps(l, p.x, p.y, q.x, q.y, pass ? 3 : ARC_GLOW, c, (lv_opa_t)(opa * (pass ? 255 : 56) / 255),
                     round || first, round || last);
        }
    }
}

static void draw_trail(lv_layer_t *l, const drawn_t *d)
{
    lv_color_t c = col_of(true);
    for (int i = 0; i < d->nh; i++) {
        int32_t x0 = i ? d->hx[i - 1] : d->x, y0 = i ? d->hy[i - 1] : d->y;
        lv_opa_t o = (lv_opa_t)(d->opa * (HIST_N - i) * 12 / 255);           /* fades with age */
        seg(l, x0, y0, d->hx[i], d->hy[i], 2, c, o);
        dot_shape(l, d->hx[i], d->hy[i], i < 3 ? 5 : 4, c, (lv_opa_t)(d->opa * (HIST_N - i) * 20 / 255), true, 0);
    }
}

static void draw_dot(lv_layer_t *l, const drawn_t *d)
{
    lv_color_t c = col_of(d->moving);
    lv_draw_image_dsc_t g;                                  /* glow, brighter for the beam flare */
    lv_draw_image_dsc_init(&g);
    g.src = sc_blip(d->moving);
    g.opa = (lv_opa_t)(d->opa * (110 + d->flare * 145 / 255) / 255);
    int32_t s = sc_blip_size(), h = (s - 1) / 2;
    lv_area_t ga = {d->x - h, d->y - h, d->x - h + s - 1, d->y - h + s - 1};
    lv_draw_image(l, &g, &ga);
    if (d->flare) {                                         /* ping ring expanding from the dot */
        lv_draw_arc_dsc_t a;
        lv_draw_arc_dsc_init(&a);
        a.center.x = d->x;
        a.center.y = d->y;
        a.radius = (uint16_t)(9 + (255 - d->flare) * 12 / 255);
        a.width = 2;
        a.start_angle = 0;
        a.end_angle = 360;
        a.color = c;
        a.opa = (lv_opa_t)(d->opa * d->flare / 255 * 200 / 255);
        lv_draw_arc(l, &a);
    }
    if (d->moving) dot_shape(l, d->x, d->y, 12, c, d->opa, true, 0);
    else dot_shape(l, d->x, d->y, 14, c, d->opa, false, 2);
    if (d->out) {                                           /* chevron: there is more beyond the edge */
        float ux = d->cx / 100.0f, uy = d->cy / 100.0f, tx = d->x + ux * 17, ty = d->y + uy * 17;
        seg(l, tx - ux * 6 - uy * 5, ty - uy * 6 + ux * 5, tx, ty, 2, c, d->opa);
        seg(l, tx - ux * 6 + uy * 5, ty - uy * 6 - ux * 5, tx, ty, 2, c, d->opa);
    }
}

void sc_targets_draw(lv_layer_t *layer)
{
    for (int s = 0; s < 2; s++)                             /* faint arcs under everything */
        if (A[s].d.on) draw_arc(layer, &A[s].d);
    for (int j = 0; j < NS; j++) {                          /* ghosts under the living */
        const drawn_t *d = &T[(j + NT) % NS].d;
        if (d->on && d->arc) draw_arc(layer, d);
    }
    for (int j = 0; j < NS; j++) {
        const drawn_t *d = &T[(j + NT) % NS].d;
        if (d->on && !d->arc) draw_trail(layer, d);
    }
    for (int pass = 0; pass < 2; pass++)                    /* still rings under moving dots */
        for (int j = 0; j < NS; j++) {
            const drawn_t *d = &T[(j + NT) % NS].d;
            if (d->on && !d->arc && d->moving == (pass == 1)) draw_dot(layer, d);
        }
}
