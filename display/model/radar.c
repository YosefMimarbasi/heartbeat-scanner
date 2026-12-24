/* The radar data model behind radar.h.
 *
 * Device: radar_feed() takes the main UART's bytes. Both protocol parsers see every byte, and the
 * sensor is whichever one yields reports (a switch needs 3 frames in a row from the other one, so
 * a stray frame can't flip it). LD2450 reports go through tracker.c (stable ids, moving / still);
 * LD2410B reports become range-only targets (fusion.c). No frame on the main stream for more than
 * 1 s -> RADAR_LINK_NO_DATA and no targets.
 * Combined mode: radar_feed_aux() takes the bytes of an LD2410B that sits next to an LD2450 on
 * the main UART. While both streams are live the frame says RADAR_SENSOR_BOTH: a still person the
 * LD2450 loses is held in place while the LD2410B still sees them (tracker.c), and LD2410B
 * returns that match no target are published as arcs (fusion.c). Frames follow the LD2450.
 * Simulator (on in the wasm build, or after radar_set_scenario / radar_set_sim_sensor):
 * room_sim.c moves people, sensor_sim.c encodes what each sensor would send, and those bytes take
 * exactly the same parser paths as the UARTs'. */
#include "radar.h"

#include <string.h>

#include "fusion.h"
#include "ld2410.h"
#include "ld2450.h"
#include "room_sim.h"
#include "sensor_sim.h"
#include "tracker.h"

#define LINK_TIMEOUT_MS 1000
#define SWITCH_FRAMES   3       /* frames in a row from the other sensor before switching to it */
#define SIM_STEP_MS     10
#define CATCHUP_MS      2000    /* after a stall, simulate at most this much */
#define SIM_SEED        0x2545F491u

#if defined(UI_SIM) || defined(RADAR_SIM)
#define SIM_DEFAULT true
#else
#define SIM_DEFAULT false
#endif

static struct {
    radar_frame_t f;
    bool sim_on, sim_started, aux_seen;
    radar_sensor_t sim_sensor, detected;   /* detected: the sensor on the main stream */
    uint8_t other;                         /* frames in a row from the sensor we are not on */
    uint32_t now, last_frame, aux_last;
    uint32_t sim_t, next_frame, last_sim_frame, next_aux, last_sim_aux;
    ld2450_parser_t p50;
    ld2410_parser_t p10, paux;
} M;

static bool aux_alive(void) { return M.aux_seen && (int32_t)(M.now - M.aux_last) <= LINK_TIMEOUT_MS; }

static void clear_targets(void)
{
    tracker_reset(M.now);
    ranges_reset();
    arcs_reset();
    M.f.count = M.f.arc_count = 0;
    memset(M.f.target, 0, sizeof M.f.target);
    memset(M.f.arc, 0, sizeof M.f.arc);
}

static void publish(void)
{
    radar_frame_t *f = &M.f;
    f->t_ms = M.now;
    f->seq++;
    f->link = M.sim_on ? RADAR_LINK_SIM : RADAR_LINK_OK;
    f->sensor = M.detected;
    f->count = f->arc_count = 0;
    memset(f->target, 0, sizeof f->target);
    memset(f->arc, 0, sizeof f->arc);
    if (M.detected == RADAR_SENSOR_LD2450) {
        f->count = tracker_publish(f->target);
        if (aux_alive()) {
            f->sensor = RADAR_SENSOR_BOTH;
            arcs_update(f, M.now);
        } else {
            arcs_reset();
        }
    } else if (M.detected == RADAR_SENSOR_LD2410B) {
        f->count = ranges_publish(f->target);
    }
    M.last_frame = M.now;
}

/* ---------------------------------------------------------------- byte paths */

static bool accept(radar_sensor_t s)
{
    if (M.detected == s) {
        M.other = 0;
        return true;
    }
    if (M.detected != RADAR_SENSOR_NONE && ++M.other < SWITCH_FRAMES) return false;
    M.detected = s;
    M.other = 0;
    clear_targets();
    return true;
}

static void on_ld2450(void *user, const ld2450_report_t *r)
{
    (void)user;
    if (!accept(RADAR_SENSOR_LD2450)) return;
    tracker_aux_t aux = {aux_alive(), false, 0};
    if (aux.alive) aux.still_on = ranges_still(&aux.still_m);
    tracker_update(r, &aux, M.now);
    publish();
}

static void on_ld2410(void *user, const ld2410_report_t *r)   /* an LD2410B on the main stream */
{
    (void)user;
    if (!accept(RADAR_SENSOR_LD2410B)) return;
    ranges_update(r);
    publish();
}

static void on_aux(void *user, const ld2410_report_t *r)   /* the LD2410B next to an LD2450 */
{
    (void)user;
    M.aux_seen = true;
    M.aux_last = M.now;
    if (M.detected != RADAR_SENSOR_LD2410B) ranges_update(r);
}

static void ingest(const uint8_t *b, size_t n, uint32_t now)
{
    M.now = now;
    ld2450_feed(&M.p50, b, n);
    ld2410_feed(&M.p10, b, n);
}

static void ingest_aux(const uint8_t *b, size_t n, uint32_t now)
{
    M.now = now;
    ld2410_feed(&M.paux, b, n);
}

static void reset_parsers(void)
{
    ld2450_parser_init(&M.p50, on_ld2450, NULL, NULL);
    ld2410_parser_init(&M.p10, on_ld2410, NULL, NULL);
    ld2410_parser_init(&M.paux, on_aux, NULL, NULL);
    M.other = 0;
    M.aux_seen = false;
}

static void go_live(uint32_t now_ms)   /* real bytes win over the simulator */
{
    if (!M.sim_on) return;
    M.sim_on = false;
    M.detected = RADAR_SENSOR_NONE;
    M.f.link = RADAR_LINK_NO_DATA;
    M.f.sensor = RADAR_SENSOR_NONE;
    M.f.seq++;
    M.f.t_ms = M.now = now_ms;
    reset_parsers();
    clear_targets();
}

/* ---------------------------------------------------------------- simulator */

static void sim_restart(radar_sensor_t s)   /* the sim takes over, on sensor(s) s, from an empty frame */
{
    M.sim_on = true;
    M.sim_sensor = s;
    M.detected = s == RADAR_SENSOR_LD2410B ? RADAR_SENSOR_LD2410B : RADAR_SENSOR_LD2450;
    sensor_sim_reset();
    reset_parsers();
    clear_targets();
    M.f.link = RADAR_LINK_SIM;
    M.f.sensor = s;
    M.f.seq++;
    M.f.t_ms = M.now;
    M.last_frame = M.sim_started ? M.sim_t : M.now;
    M.next_aux = M.last_sim_aux = M.sim_t;   /* the LD2410B speaks first, so frames say BOTH at once */
}

static size_t line_noise(uint8_t *buf)   /* now and then a few stray bytes: the parsers resync */
{
    size_t n = 0;
    if (room_rand() < 0.02f)
        for (int k = 1 + (int)(room_rand() * 4.0f); k > 0; k--) buf[n++] = (uint8_t)(room_rand() * 256.0f);
    return n;
}

static void sim_emit(uint32_t t, float dt)
{
    uint8_t buf[SENSOR_FRAME_MAX + 8];
    size_t n = line_noise(buf);
    if (M.sim_sensor == RADAR_SENSOR_LD2410B) n += sensor_sim_ld2410(room_people(), dt, buf + n);
    else n += sensor_sim_ld2450(room_people(), buf + n);
    ingest(buf, n, t);
}

static void sim_emit_aux(uint32_t t, float dt)
{
    uint8_t buf[SENSOR_FRAME_MAX + 8];
    size_t n = line_noise(buf);
    n += sensor_sim_ld2410(room_people(), dt, buf + n);
    ingest_aux(buf, n, t);
}

static void sim_run(uint32_t now)
{
    if (!M.sim_started) {
        M.sim_started = true;
        M.sim_t = M.last_sim_frame = M.last_sim_aux = M.last_frame = now;
        M.next_frame = now + 50;
        M.next_aux = now + 10;
    }
    if ((int32_t)(now - M.sim_t) > CATCHUP_MS) {
        M.sim_t = now - CATCHUP_MS;
        if ((int32_t)(M.next_frame - M.sim_t) < 0) M.next_frame = M.sim_t;
        if ((int32_t)(M.next_aux - M.sim_t) < 0) M.next_aux = M.sim_t;
    }
    while ((int32_t)(now - M.sim_t) >= SIM_STEP_MS) {
        M.sim_t += SIM_STEP_MS;
        room_step(SIM_STEP_MS / 1000.0f);
        bool on = room_sensor_connected();
        if (M.sim_sensor == RADAR_SENSOR_BOTH && (int32_t)(M.sim_t - M.next_aux) >= 0) {
            float dt = (float)(int32_t)(M.sim_t - M.last_sim_aux) / 1000.0f;
            M.last_sim_aux = M.sim_t;
            M.next_aux += 95u + (uint32_t)(room_rand() * 11.0f);   /* its own ~10 Hz clock */
            if (on) sim_emit_aux(M.sim_t, dt);
        }
        if ((int32_t)(M.sim_t - M.next_frame) < 0) continue;
        float dt = (float)(int32_t)(M.sim_t - M.last_sim_frame) / 1000.0f;
        M.last_sim_frame = M.sim_t;
        M.next_frame += 95u + (uint32_t)(room_rand() * 11.0f);   /* ~10 Hz with jitter */
        if (on) sim_emit(M.sim_t, dt);
    }
}

/* ---------------------------------------------------------------- radar.h */

void radar_init(void)
{
    memset(&M, 0, sizeof M);
    room_init(SIM_SEED);
    sensor_sim_reset();
    reset_parsers();
    clear_targets();
    M.sim_on = SIM_DEFAULT;
    M.sim_sensor = RADAR_SENSOR_LD2450;
    M.detected = M.sim_on ? M.sim_sensor : RADAR_SENSOR_NONE;
    M.f.link = M.sim_on ? RADAR_LINK_SIM : RADAR_LINK_NO_DATA;
    M.f.sensor = M.detected;
}

void radar_tick(uint32_t now_ms)
{
    if (M.sim_on) sim_run(now_ms);
    M.now = now_ms;
    if (M.f.link != RADAR_LINK_NO_DATA && (int32_t)(now_ms - M.last_frame) > LINK_TIMEOUT_MS) {
        M.f.link = RADAR_LINK_NO_DATA;   /* never leave stale positions up */
        clear_targets();
    }
}

void radar_feed(const uint8_t *bytes, size_t n, uint32_t now_ms)
{
    if (!bytes || n == 0) return;
    go_live(now_ms);
    ingest(bytes, n, now_ms);
}

void radar_feed_aux(const uint8_t *bytes, size_t n, uint32_t now_ms)
{
    if (!bytes || n == 0) return;
    go_live(now_ms);
    ingest_aux(bytes, n, now_ms);
}

const radar_frame_t *radar_get(void) { return &M.f; }

int radar_scenario_count(void) { return room_scenario_count(); }

const char *radar_scenario_name(int s) { return room_scenario_name(s); }

void radar_set_scenario(int s)
{
    if (s < 0 || s >= room_scenario_count()) return;
    room_set_scenario(s);
    sim_restart(M.sim_sensor);
}

int radar_get_scenario(void) { return room_scenario(); }

void radar_set_sim_sensor(radar_sensor_t s)
{
    if (s != RADAR_SENSOR_LD2450 && s != RADAR_SENSOR_LD2410B && s != RADAR_SENSOR_BOTH) return;
    sim_restart(s);   /* same room, other sensor(s) */
}

radar_sensor_t radar_get_sim_sensor(void) { return M.sim_sensor; }
