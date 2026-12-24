/* LD2410B distances (its nearest moving and nearest still return, kept steady) and, in combined
 * mode, the arcs: LD2410B returns that match no LD2450 target. See radar.c. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "ld2410.h"
#include "radar.h"

void ranges_reset(void);
void ranges_update(const ld2410_report_t *r);
bool ranges_still(float *m);                                      /* the still return, if any */
uint8_t ranges_publish(radar_target_t out[RADAR_MAX_TARGETS]);    /* LD2410B-only mode: id 1 moving, 2 still */

void arcs_reset(void);
void arcs_update(radar_frame_t *f, uint32_t now_ms);   /* combined mode: sets f->arc[] / arc_count */
