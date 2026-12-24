/* Radar data contract between the sensor layer (model/) and the display (ui/).
 *
 * One frame = what the radar reported last: up to 3 people.
 *  - HLK-LD2450 tracks up to 3 people and gives each an X/Y position (has_angle = true).
 *  - HLK-LD2410B gives only the distance of its strongest moving and strongest still return
 *    (has_angle = false). The display must never invent a direction for those.
 *  - Both at once (RADAR_SENSOR_BOTH): LD2450 targets, kept on screen (held = true) while the
 *    LD2450 has lost a still person that the LD2410B still sees at that range; LD2410B returns
 *    that match no target are listed separately as arcs.
 *
 * Coordinates: the sensor is the origin, +y = straight ahead (the way it faces),
 * +x = to the right as seen from behind the sensor (= right on the screen). */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define RADAR_MAX_TARGETS   3
#define RADAR_FOV_HALF_DEG  60      /* the LD2450 sees +-60 deg */
#define RADAR_RANGE_MM      6000    /* display range; the LD2450 is rated about 0.75-6 m */

typedef enum { RADAR_SENSOR_NONE = 0, RADAR_SENSOR_LD2450, RADAR_SENSOR_LD2410B, RADAR_SENSOR_BOTH } radar_sensor_t;
typedef enum { RADAR_LINK_OK = 0, RADAR_LINK_SIM, RADAR_LINK_NO_DATA } radar_link_t;

typedef struct {
    bool     valid;        /* this slot holds a person */
    bool     has_angle;    /* x/y/angle are real (LD2450); false = range only (LD2410B) */
    bool     moving;       /* the model's moving/still decision (with hysteresis) */
    uint8_t  id;           /* 1..3, stable while the same person stays tracked */
    int16_t  x_mm;         /* + = right of the facing direction (has_angle only) */
    int16_t  y_mm;         /* forward distance (has_angle only) */
    uint16_t range_mm;     /* straight-line distance from the sensor (always set) */
    int16_t  angle_cdeg;   /* bearing in 0.01 deg, + = right, 0 = straight ahead (has_angle only) */
    int16_t  speed_cms;    /* radial speed in cm/s, + = moving away; 0 if unknown */
    uint8_t  energy;       /* 0-100 return strength (LD2410B); 0 if unknown */
    bool     held;         /* BOTH: the LD2450 lost this person but the LD2410B still sees something
                              still at their range, so the dot stays at its last position */
} radar_target_t;

typedef struct {
    bool     moving;       /* an LD2410B moving return (else still) */
    uint16_t range_mm;
} radar_arc_t;             /* BOTH: an LD2410B return that matches no LD2450 target */

typedef struct {
    uint32_t       t_ms;     /* when this frame arrived */
    uint32_t       seq;      /* +1 for every new sensor frame */
    radar_link_t   link;
    radar_sensor_t sensor;
    uint8_t        count;    /* number of valid targets */
    radar_target_t target[RADAR_MAX_TARGETS];   /* index = slot; check .valid */
    uint8_t        arc_count;   /* BOTH: number of valid arcs (not counted in count) */
    radar_arc_t    arc[2];      /* arc[0 .. arc_count-1] */
} radar_frame_t;

/* lifecycle */
void radar_init(void);
void radar_tick(uint32_t now_ms);    /* sim: advance the simulated room; device: link timeout */
void radar_feed(const uint8_t *bytes, size_t n, uint32_t now_ms);   /* device: raw UART bytes, either sensor */
void radar_feed_aux(const uint8_t *bytes, size_t n, uint32_t now_ms);   /* device, BOTH: the LD2410B
                                                                          stream (I2C-UART adapter) */
const radar_frame_t *radar_get(void);                               /* never NULL */

/* demo / simulator control */
int            radar_scenario_count(void);
const char    *radar_scenario_name(int s);
void           radar_set_scenario(int s);
int            radar_get_scenario(void);
void           radar_set_sim_sensor(radar_sensor_t s);   /* which sensor(s) the simulator emulates */
radar_sensor_t radar_get_sim_sensor(void);
