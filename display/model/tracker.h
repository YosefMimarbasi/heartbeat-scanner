/* LD2450 people tracker: keeps each person's id stable from frame to frame, decides moving / still
 * with hysteresis, and in combined mode (LD2410B next to the LD2450) holds a still person the
 * LD2450 has lost in place while the LD2410B still sees something still at their range.
 * Positions in metres, sensor at the origin, +y ahead, +x right (radar.h). */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "ld2450.h"
#include "radar.h"

typedef struct {           /* what the LD2410B says right now (combined mode only) */
    bool alive;            /* its stream is live */
    bool still_on;         /* it reports a still return ... */
    float still_m;         /* ... at this distance */
} tracker_aux_t;

void tracker_reset(uint32_t now_ms);
/* one LD2450 report; aux may be NULL (no LD2410B) */
void tracker_update(const ld2450_report_t *r, const tracker_aux_t *aux, uint32_t now_ms);
/* fills out[id - 1] for every tracked person (the caller zeroes out) and returns how many */
uint8_t tracker_publish(radar_target_t out[RADAR_MAX_TARGETS]);
