/* Private header of the scope layer (scope.c, scope_bg.c, scope_sweep.c, scope_targets.c).
 *
 * How the scope draws, cheaply enough for an ESP32-S3:
 *  - The static picture (rings, spokes, fan) is a clean 800x480 RGB565 background: the baked
 *    img_scope_bg when the assets have it, else one rendered here at start-up.
 *  - The sweep beam is composited in software into a working copy of that background, but only
 *    over the thin sector it touched this frame. LVGL then shows the working copy as a canvas.
 *  - Targets, trails, tags and range arcs are drawn by LVGL on top, from a "drawn" copy of their
 *    state. Every change to that copy invalidates the old and the new area, nothing else.
 *  - All invalidations of one update go through sc_dirty(), which merges them so LVGL's invalid
 *    area buffer (32 entries) never overflows into a full-screen redraw. */
#pragma once
#include "ui_internal.h"
#include <math.h>
#include <stdbool.h>
#include <stdint.h>

#ifndef SCOPE_MALLOC
#include <stdlib.h>
#define SCOPE_MALLOC(n) malloc(n)   /* device: heap_caps_malloc(n, MALLOC_CAP_SPIRAM) */
#endif

#define SC_DEG    0.017453293f      /* radians per degree */
#define SC_KX     ((float)SCOPE_R_X / SCOPE_RANGE_M)   /* px per metre, horizontal */
#define SC_KY     ((float)SCOPE_R_Y / SCOPE_RANGE_M)   /* px per metre, vertical */

typedef struct { float x, y; } sc_pt_t;

/* bearing (deg, + right) and rho (0..1 = sensor..6 m) -> screen px; rings are ellipses in px */
static inline sc_pt_t sc_polar(float bearing_deg, float rho)
{
    float a = bearing_deg * SC_DEG;
    return (sc_pt_t){SCOPE_APEX_X + rho * SCOPE_R_X * sinf(a), SCOPE_APEX_Y - rho * SCOPE_R_Y * cosf(a)};
}

/* do two rectangles share a pixel (LVGL keeps its own version private) */
static inline bool sc_overlap(const lv_area_t *a, const lv_area_t *b)
{
    return a->x1 <= b->x2 && b->x1 <= a->x2 && a->y1 <= b->y2 && b->y1 <= a->y2;
}

/* true when the screen point lies inside the fan, at least `inset` px from its edges */
bool sc_in_fan(float x, float y, float inset);

/* fast atan in degrees (|error| < 0.01 deg) */
float sc_atan_deg(float t);

/* dirty rectangles, collected during one scope_update() and merged before LVGL sees them */
void sc_dirty(int32_t x1, int32_t y1, int32_t x2, int32_t y2);

/* 8-bit RGB -> RGB565 with a 4x4 ordered dither at screen position (x, y) */
uint16_t sc_dither565(int r, int g, int b, int x, int y);

/* scope_bg.c: clean background (baked or rendered here) and the target glow sprites */
const uint16_t *sc_bg_create(void);
void sc_blips_create(void);
const lv_image_dsc_t *sc_blip(bool moving);
int sc_blip_size(void);

/* scope_sweep.c: the decorative beam, composited into the working buffer */
void sc_sweep_init(uint16_t *fb, const uint16_t *bg);
void sc_sweep_update(uint32_t now_ms, bool dim);
bool sc_sweep_crossed(float bearing_deg);   /* did the beam pass this bearing in the last update */

/* scope_targets.c: dots, trails, tags, range-only arcs */
void sc_targets_update(const radar_frame_t *f, uint32_t now_ms);
void sc_targets_draw(lv_layer_t *layer);
