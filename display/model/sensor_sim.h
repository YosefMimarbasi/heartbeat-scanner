/* Turns the simulated room into the exact bytes a real radar would send over its UART.
 *  - HLK-LD2450: up to 3 people in 3 slots with X/Y and speed. Like the module it keeps a person
 *    in their slot, gives free slots to the nearest untracked people (so a 4th person is not
 *    reported), drops a frame now and then (more often for people sitting still), and adds
 *    smooth position noise that grows with range and toward the edge of the +-60 deg view.
 *  - HLK-LD2410B (engineering mode): per-gate moving / still energies from everyone in its beam,
 *    the strongest moving and strongest still return as distances (no direction), factory
 *    thresholds, and its 5 s "no one" hold. */
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "room_sim.h"

#define SENSOR_FRAME_MAX 64

void sensor_sim_reset(void);
size_t sensor_sim_ld2450(const person_t *people, uint8_t *out);              /* 30 bytes */
size_t sensor_sim_ld2410(const person_t *people, float dt_s, uint8_t *out);  /* 45 bytes */
