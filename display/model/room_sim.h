/* The simulated room behind the radar demo: up to 4 people who walk between waypoints, pause,
 * stand or sit. Ground truth in metres; the sensor sits at the origin and faces +y, +x is to its
 * right (seen from behind it). sensor_sim.c turns this into real sensor bytes. Deterministic. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define ROOM_MAX_PEOPLE 4

typedef struct {
    bool present;        /* this person is in the room */
    float x, y;          /* m */
    float vx, vy;        /* m/s */
    float fidget;        /* 0..1: a small movement while sitting or standing */
    bool faint;          /* the LD2450 has lost this still person for now (the LD2410B still sees them) */
} person_t;

void room_init(uint32_t seed);
int room_scenario_count(void);
const char *room_scenario_name(int s);   /* "" when out of range */
void room_set_scenario(int s);           /* restarts the room with that scenario's people */
int room_scenario(void);
bool room_sensor_connected(void);        /* false in "Sensor unplugged" */
void room_step(float dt);                /* advance the people by dt seconds */
const person_t *room_people(void);       /* ROOM_MAX_PEOPLE entries, check .present */
float room_time(void);                   /* seconds since the scenario started */

float room_rand(void);                   /* 0..1, the shared deterministic PRNG */
float room_gauss(void);                  /* N(0, 1) */
