/* LD2410B distances and combined-mode arcs. See fusion.h.
 * Matching: an LD2410B distance matches any LD2450 target (held ones too) within 0.6 m of its
 * range. A moving return also matches a still target: a seated person's fidget reads as motion to
 * the LD2410B while the LD2450 rightly calls them still, and that is not someone else.
 * An unmatched return becomes an arc after 0.5 s and goes 1 s after it was last unmatched; both
 * times count reports that really had the return (not the 3-frame hold that steadies targets). */
#include "fusion.h"

#include <string.h>

#define RANGE_HOLD      3       /* frames a return is kept after it drops out */
#define RANGE_HOLD_MM   80      /* a distance only moves on a change bigger than this */
#define MATCH_MM        600
#define ARC_SHOW_MS     500
#define ARC_HIDE_MS     1000
#define ARC_RESET_MS    300     /* an arc not shown yet forgets a gap longer than this */

typedef struct {
    bool on, fresh;               /* fresh: in the latest report itself */
    uint8_t hold, energy;
    uint16_t range_mm;
} range_t;

typedef struct {
    bool active, shown;
    uint16_t range_mm;
    uint32_t since, last;
} arc_t;

static range_t rng[2];   /* [0] moving return, [1] still return */
static arc_t arcs[2];

void ranges_reset(void) { memset(rng, 0, sizeof rng); }

void ranges_update(const ld2410_report_t *r)
{
    const bool bit[2] = {(r->target & 1) != 0, (r->target & 2) != 0};
    const uint16_t cm[2] = {r->move_cm, r->still_cm};
    const uint8_t en[2] = {r->move_energy, r->still_energy};
    for (int i = 0; i < 2; i++) {
        range_t *g = &rng[i];
        g->fresh = bit[i] && cm[i] > 0;
        if (g->fresh) {
            int mm = cm[i] * 10, d = mm - (int)g->range_mm;
            if (!g->on || d > RANGE_HOLD_MM || d < -RANGE_HOLD_MM) g->range_mm = (uint16_t)mm;   /* steady arcs */
            g->on = true;
            g->hold = RANGE_HOLD;
            g->energy = en[i] > 100 ? 100 : en[i];
        } else if (g->hold > 0) {
            g->hold--;
        } else {
            g->on = false;
        }
    }
}

bool ranges_still(float *m)
{
    if (!rng[1].on) return false;
    *m = rng[1].range_mm / 1000.0f;
    return true;
}

uint8_t ranges_publish(radar_target_t out[RADAR_MAX_TARGETS])
{
    uint8_t n = 0;
    for (int i = 0; i < 2; i++) {
        if (!rng[i].on) continue;
        radar_target_t *o = &out[i];
        o->valid = true;
        o->moving = i == 0;
        o->id = (uint8_t)(i + 1);
        o->range_mm = rng[i].range_mm;
        o->energy = rng[i].energy;
        n++;
    }
    return n;
}

void arcs_reset(void) { memset(arcs, 0, sizeof arcs); }

static bool matched(const radar_frame_t *f, uint16_t mm)
{
    for (int i = 0; i < RADAR_MAX_TARGETS; i++) {
        const radar_target_t *t = &f->target[i];
        int d = (int)t->range_mm - (int)mm;
        if (t->valid && d <= MATCH_MM && d >= -MATCH_MM) return true;
    }
    return false;
}

void arcs_update(radar_frame_t *f, uint32_t now_ms)
{
    f->arc_count = 0;
    for (int i = 0; i < 2; i++) {
        arc_t *a = &arcs[i];
        bool moving = i == 0;
        if (rng[i].fresh && !matched(f, rng[i].range_mm)) {
            if (!a->active) {
                a->active = true;
                a->since = now_ms;
            }
            a->last = now_ms;
            a->range_mm = rng[i].range_mm;
            if (now_ms - a->since >= ARC_SHOW_MS) a->shown = true;
        } else if (a->active && now_ms - a->last > (a->shown ? ARC_HIDE_MS : ARC_RESET_MS)) {
            a->active = a->shown = false;
        }
        if (a->shown) {
            f->arc[f->arc_count].moving = moving;
            f->arc[f->arc_count].range_mm = a->range_mm;
            f->arc_count++;
        }
    }
}
