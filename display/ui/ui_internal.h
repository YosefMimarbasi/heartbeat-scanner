/* Internal UI contract: the scope (radar picture) and the HUD (corner read-outs) are two layers
 * on one 800x480 screen. ui.c creates both and calls the updates from one 33 ms timer.
 * Weak stand-ins in ui_stubs.c keep the build linking while either part is unfinished. */
#pragma once
#include "lvgl.h"
#include "radar.h"
#include "radar_geom.h"
#include "ui_theme.h"

/* scope: background, sweep, one dot per person, trails, range-only arcs (scope*.c) */
lv_obj_t *scope_create(lv_obj_t *parent);
void      scope_update(const radar_frame_t *f, uint32_t now_ms);   /* every tick */

/* HUD: target list, counts, sensor/link status, legend, warnings (hud*.c) */
lv_obj_t *hud_create(lv_obj_t *parent);
void      hud_update(const radar_frame_t *f, uint32_t now_ms);     /* every tick */
