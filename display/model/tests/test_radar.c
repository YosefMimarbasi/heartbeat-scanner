/* Native end-to-end test of the radar model: every scenario through the simulated LD2450 (real
 * frames through the real parser and tracker), checked against the room's ground truth; the
 * LD2410B range-only path; and the device path (radar_feed: auto-detect, link timeout, garbage).
 * Build + run (from display/):
 *   zig cc -target x86_64-windows-gnu -O2 -DRADAR_SIM -Imodel model/tests/test_radar.c model/radar.c
 *       model/room_sim.c model/sensor_sim.c model/ld2450.c model/ld2410.c -o build/test_radar.exe
 * The whole file is skipped in the wasm build (build.py defines UI_SIM). */
#ifndef UI_SIM
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../ld2410.h"
#include "../ld2450.h"
#include "../radar.h"
#include "../room_sim.h"

static int fails, checks;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("  FAIL line %d: ", __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

typedef struct {
    int frames, count_ok, max_count, pos_n, cls_n, cls_ok, id_switch, nodata_ticks, ticks, no_angle;
    double pos_sum;
    float pos_max, ang_max, range_max;
} stats_t;

static uint32_t now = 1000;

static int scenario(const char *name)
{
    for (int i = 0; i < radar_scenario_count(); i++)
        if (!strcmp(radar_scenario_name(i), name)) return i;
    printf("  no scenario %s\n", name);
    return 0;
}

static bool sees(const person_t *p)   /* what the LD2450 can see */
{
    float r = sqrtf(p->x * p->x + p->y * p->y), a = atan2f(p->x, p->y) * 57.29578f;
    return p->present && r >= 0.3f && r <= 6.0f && fabsf(a) <= 60.0f;
}

static void run(const char *name, radar_sensor_t sensor, float secs, float from, stats_t *st)
{
    memset(st, 0, sizeof *st);
    radar_set_sim_sensor(sensor);
    radar_set_scenario(scenario(name));
    uint32_t t0 = now, seq = radar_get()->seq;
    int last_id[ROOM_MAX_PEOPLE] = {0};
    float walk_t[ROOM_MAX_PEOPLE] = {0}, stop_t[ROOM_MAX_PEOPLE] = {0};
    while (now - t0 < (uint32_t)(secs * 1000)) {
        uint32_t dt = 16 + (now % 3 == 0);
        now += dt;
        radar_tick(now);
        const person_t *pp = room_people();
        for (int i = 0; i < ROOM_MAX_PEOPLE; i++) {   /* how long each person has walked / stood */
            float gs = sqrtf(pp[i].vx * pp[i].vx + pp[i].vy * pp[i].vy);
            walk_t[i] = gs > 0.4f ? walk_t[i] + dt / 1000.0f : 0;
            stop_t[i] = gs < 0.05f && pp[i].fidget < 0.05f ? stop_t[i] + dt / 1000.0f : 0;
        }
        const radar_frame_t *f = radar_get();
        if (now - t0 < (uint32_t)(from * 1000)) continue;
        st->ticks++;
        st->nodata_ticks += f->link == RADAR_LINK_NO_DATA;
        if (f->seq == seq) continue;
        seq = f->seq;
        st->frames++;
        int nv = 0;
        for (int i = 0; i < ROOM_MAX_PEOPLE; i++) nv += sees(&pp[i]);
        st->count_ok += f->count == (nv < 3 ? nv : 3);
        if (f->count > st->max_count) st->max_count = f->count;
        for (int s = 0; s < RADAR_MAX_TARGETS; s++) {
            const radar_target_t *t = &f->target[s];
            if (!t->valid) continue;
            CHECK(t->id == s + 1, "slot %d holds id %d", s, t->id);
            if (t->range_mm / 1000.0f > st->range_max) st->range_max = t->range_mm / 1000.0f;
            if (!t->has_angle) {
                st->no_angle++;
                continue;
            }
            if (fabsf(t->angle_cdeg / 100.0f) > st->ang_max) st->ang_max = fabsf(t->angle_cdeg / 100.0f);
            float best = 1e9f;
            int bi = -1;
            for (int i = 0; i < ROOM_MAX_PEOPLE; i++) {
                if (!pp[i].present) continue;
                float d = hypotf(t->x_mm / 1000.0f - pp[i].x, t->y_mm / 1000.0f - pp[i].y);
                if (d < best) best = d, bi = i;
            }
            st->pos_sum += best;
            st->pos_n++;
            if (best > st->pos_max) st->pos_max = best;
            float second = 1e9f;   /* distance to the next-nearest person: identity is only clear when far */
            for (int i = 0; i < ROOM_MAX_PEOPLE; i++)
                if (pp[i].present && i != bi) second = fminf(second, hypotf(t->x_mm / 1000.0f - pp[i].x, t->y_mm / 1000.0f - pp[i].y));
            if (bi < 0 || best > 0.6f) continue;
            if (walk_t[bi] >= 1.0f || stop_t[bi] >= 3.0f) {   /* clear cases only: hysteresis is wanted */
                st->cls_n++;
                st->cls_ok += t->moving == (walk_t[bi] >= 1.0f);
            }
            if (second < 1.2f) continue;
            if (last_id[bi] && last_id[bi] != t->id) st->id_switch++;
            last_id[bi] = t->id;
        }
    }
}

static void print(const char *name, const stats_t *st)
{
    printf("%-17s frames %4d (%.1f Hz)  count ok %5.1f%%  max %d  pos err mean %.3f max %.2f m  "
           "moving/still ok %5.1f%% of %d  id switches %d  |angle| <= %.1f  range <= %.2f m\n",
           name, st->frames, st->ticks ? st->frames / (st->ticks * 0.01667f) : 0.0f,
           st->frames ? 100.0f * st->count_ok / st->frames : 0.0f, st->max_count,
           st->pos_n ? st->pos_sum / st->pos_n : 0.0, st->pos_max, st->cls_n ? 100.0f * st->cls_ok / st->cls_n : 0.0f,
           st->cls_n, st->id_switch, st->ang_max, st->range_max);
}

static void test_scenarios(void)
{
    stats_t st;
    const char *tracked[] = {"Three people", "Patrol", "Approach", "Crossing paths", "Sitting still"};
    for (size_t i = 0; i < sizeof tracked / sizeof tracked[0]; i++) {
        run(tracked[i], RADAR_SENSOR_LD2450, 90, 5, &st);
        print(tracked[i], &st);
        CHECK(st.frames > 800, "%s: frames %d", tracked[i], st.frames);
        CHECK(st.count_ok > 0.9 * st.frames, "%s: count right in %d of %d", tracked[i], st.count_ok, st.frames);
        CHECK(st.pos_sum / st.pos_n < 0.18 && st.pos_max < 0.8f, "%s: position error mean %.3f max %.2f", tracked[i],
              st.pos_sum / st.pos_n, st.pos_max);
        CHECK(st.cls_n == 0 || st.cls_ok > 0.9 * st.cls_n, "%s: moving/still %d of %d", tracked[i], st.cls_ok, st.cls_n);
        CHECK(st.id_switch <= 1, "%s: %d id switches", tracked[i], st.id_switch);
        CHECK(radar_get()->link == RADAR_LINK_SIM && radar_get()->sensor == RADAR_SENSOR_LD2450, "%s: link", tracked[i]);
    }
    run("Edge of view", RADAR_SENSOR_LD2450, 90, 5, &st);
    print("Edge of view", &st);
    CHECK(st.ang_max <= 60.01f && st.range_max <= 6.4f, "edge: angle %.1f range %.2f", st.ang_max, st.range_max);
    CHECK(st.count_ok > 0.85 * st.frames, "edge: count right in %d of %d", st.count_ok, st.frames);
    run("Four people", RADAR_SENSOR_LD2450, 90, 5, &st);
    print("Four people", &st);
    CHECK(st.max_count == 3 && st.count_ok > 0.9 * st.frames, "four people: at most 3 tracked");
    run("Empty room", RADAR_SENSOR_LD2450, 20, 1, &st);
    print("Empty room", &st);
    CHECK(st.max_count == 0 && st.frames > 150 && st.nodata_ticks == 0, "empty room: frames but no targets");
    run("Sensor unplugged", RADAR_SENSOR_LD2450, 10, 1.1f, &st);
    print("Sensor unplugged", &st);
    CHECK(st.frames == 0 && st.nodata_ticks == st.ticks && radar_get()->count == 0, "unplugged: NO_DATA, no targets");

    run("Three people", RADAR_SENSOR_LD2410B, 60, 5, &st);   /* the same room, range only */
    print("Three people 2410B", &st);
    CHECK(st.frames > 500 && st.no_angle > 0 && st.pos_n == 0 && st.max_count <= 2, "LD2410B: range-only targets");
    CHECK(radar_get()->sensor == RADAR_SENSOR_LD2410B, "LD2410B sensor");
}

static void feed_frames(const uint8_t *frame, size_t n, int count)
{
    for (int i = 0; i < count; i++) {
        now += 100;
        radar_feed(frame, n, now);
        radar_tick(now);
    }
}

static void test_device(void)
{
    uint8_t f50[LD2450_REPORT_LEN], f10[64];
    const uint8_t manual[30] = {0xAA, 0xFF, 0x03, 0x00, 0x0E, 0x03, 0xB1, 0x86, 0x10, 0x00, 0x40, 0x01, [28] = 0x55, 0xCC};
    memcpy(f50, manual, sizeof f50);
    feed_frames(f50, sizeof f50, 20);   /* real bytes switch the simulator off */
    const radar_frame_t *f = radar_get();
    CHECK(f && f->link == RADAR_LINK_OK && f->sensor == RADAR_SENSOR_LD2450 && f->count == 1, "device: LD2450 live");
    const radar_target_t *t = &f->target[0];
    CHECK(t->valid && t->has_angle && t->x_mm == LD2450_X_SIGN * -782 && t->y_mm == 1713 && t->range_mm == 1883,
          "manual target: x %d y %d range %u", t->x_mm, t->y_mm, t->range_mm);
    CHECK(t->angle_cdeg == (int16_t)lroundf(atan2f(LD2450_X_SIGN * -0.782f, 1.713f) * 5729.578f),
          "bearing %d", t->angle_cdeg);
    for (int i = 0; i < 12; i++) radar_tick(now += 100);   /* the sensor goes quiet */
    CHECK(f->link == RADAR_LINK_NO_DATA && f->count == 0 && !f->target[0].valid, "1.2 s of silence -> NO_DATA");

    ld2410_report_t r = {.type = LD2410_TYPE_ENGINEERING, .target = 3, .move_cm = 240, .move_energy = 70,
                         .still_cm = 180, .still_energy = 90, .detect_cm = 180, .move_gates = 9, .still_gates = 9};
    size_t n10 = ld2410_encode_report(&r, f10);
    feed_frames(f10, n10, 2);
    CHECK(f->sensor == RADAR_SENSOR_LD2450, "a stray LD2410 frame or two does not switch the sensor");
    feed_frames(f10, n10, 3);
    CHECK(f->sensor == RADAR_SENSOR_LD2410B && f->link == RADAR_LINK_OK && f->count == 2, "auto-detect LD2410B");
    CHECK(f->target[0].valid && !f->target[0].has_angle && f->target[0].moving && f->target[0].range_mm == 2400 &&
              f->target[1].valid && !f->target[1].moving && f->target[1].range_mm == 1800 && f->target[1].energy == 90,
          "LD2410B range-only targets");
    r.still_cm = 183;   /* a 3 cm wobble is held, a 10 cm step is not */
    feed_frames(f10, ld2410_encode_report(&r, f10), 1);
    CHECK(f->target[1].range_mm == 1800, "LD2410B range held within 8 cm: %u", f->target[1].range_mm);
    r.still_cm = 190;
    feed_frames(f10, ld2410_encode_report(&r, f10), 1);
    CHECK(f->target[1].range_mm == 1900, "LD2410B range follows a 10 cm step: %u", f->target[1].range_mm);
    uint8_t junk[64];
    for (int i = 0; i < 64; i++) junk[i] = (uint8_t)(i * 37 + 11);
    for (int i = 0; i < 15; i++) {
        now += 100;
        radar_feed(junk, sizeof junk, now);
        radar_tick(now);
    }
    CHECK(f->link == RADAR_LINK_NO_DATA && f->count == 0, "garbage only -> NO_DATA");
    feed_frames(f50, sizeof f50, 3);
    CHECK(f->sensor == RADAR_SENSOR_LD2450 && f->link == RADAR_LINK_OK, "back to the LD2450 after 3 frames");

    for (int i = 0; i < 12; i++) radar_tick(now += 100);   /* start clean: NO_DATA clears the tracks */
    ld2450_report_t rs = {0};   /* someone standing still, wobbling +-2 cm, is drawn perfectly still */
    rs.t[0].present = true;
    rs.t[0].resolution_mm = 320;
    int changes = 0, x0 = 0, y0 = 0;
    for (int i = 0; i < 90; i++) {
        int base = i < 60 ? 600 : 900;   /* then a 30 cm step, which must still show */
        rs.t[0].x_mm = (int16_t)(LD2450_X_SIGN * (base + (i * 7 % 5) * 10 - 20));
        rs.t[0].y_mm = (int16_t)(2500 + (i * 3 % 5) * 10 - 20);
        feed_frames(f50, ld2450_encode_report(&rs, f50), 1);
        const radar_target_t *s = &f->target[0];
        if (i > 30 && i < 60) changes += s->x_mm != x0 || s->y_mm != y0;
        x0 = s->x_mm;
        y0 = s->y_mm;
    }
    CHECK(f->target[0].valid && !f->target[0].moving && changes == 0, "still target held: %d moves, moving %d",
          changes, f->target[0].moving);
    CHECK(abs(f->target[0].x_mm - 900) <= 50 && abs(f->target[0].y_mm - 2500) <= 50,
          "still target follows a 30 cm step: (%d, %d)", f->target[0].x_mm, f->target[0].y_mm);
}

int main(void)
{
    radar_init();
    CHECK(radar_get() && radar_get()->link == RADAR_LINK_SIM, "starts in the simulator");
    CHECK(radar_scenario_count() >= 8, "scenarios");
    for (int i = 0; i < radar_scenario_count(); i++)
        CHECK(strlen(radar_scenario_name(i)) > 0 && strlen(radar_scenario_name(i)) <= 20, "name %d", i);
    test_scenarios();
    test_device();
    printf("%s: %d checks, %d failures\n", fails ? "FAILED" : "ALL OK", checks, fails);
    return fails != 0;
}
#endif
