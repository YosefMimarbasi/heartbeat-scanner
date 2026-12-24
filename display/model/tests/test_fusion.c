/* Native tests of the combined LD2450 + LD2410B mode, end to end: real frames into radar_feed
 * (LD2450) and radar_feed_aux (LD2410B), checked on radar_get(). Then the simulator in BOTH mode
 * on "Still person lost", against the room's ground truth.
 * Build + run (from display/):
 *   zig cc -target x86_64-windows-gnu -O2 -DRADAR_SIM -Imodel model/tests/test_fusion.c model/radar.c
 *       model/tracker.c model/fusion.c model/room_sim.c model/sensor_sim.c model/ld2450.c
 *       model/ld2410.c -o build/test_fusion.exe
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

static uint32_t now = 1000;
static const radar_frame_t *F;

typedef struct { bool on; int x, y, speed; } p50_t;   /* one LD2450 detection (mm, cm/s) */

/* 100 ms: one LD2410B frame (move_cm / still_cm, 0 = none; aux = false sends none), then one
 * LD2450 frame with person p */
static void step2(p50_t p, int move_cm, int still_cm, bool aux)
{
    uint8_t b[64];
    if (aux) {
        ld2410_report_t a = {.type = LD2410_TYPE_ENGINEERING, .move_gates = 9, .still_gates = 9};
        if (move_cm) a.target |= 1, a.move_cm = (uint16_t)move_cm, a.move_energy = 60;
        if (still_cm) a.target |= 2, a.still_cm = (uint16_t)still_cm, a.still_energy = 60;
        a.detect_cm = a.target & 2 ? a.still_cm : a.move_cm;
        now += 50;
        radar_feed_aux(b, ld2410_encode_report(&a, b), now);
        radar_tick(now);
    } else {
        now += 50;
    }
    ld2450_report_t r = {0};
    if (p.on) {
        r.t[0].present = true;
        r.t[0].x_mm = (int16_t)(LD2450_X_SIGN * p.x);
        r.t[0].y_mm = (int16_t)p.y;
        r.t[0].speed_cms = (int16_t)(LD2450_SPEED_SIGN * p.speed);
        r.t[0].resolution_mm = 320;
    }
    now += 50;
    radar_feed(b, ld2450_encode_report(&r, b), now);
    radar_tick(now);
}

static void step(p50_t p, int move_cm, int still_cm) { step2(p, move_cm, still_cm, true); }

static void quiet(void)   /* 1.3 s of silence: NO_DATA clears everything */
{
    for (int i = 0; i < 13; i++) radar_tick(now += 100);
}

static int nvalid(void)
{
    int n = 0;
    for (int i = 0; i < RADAR_MAX_TARGETS; i++) n += F->target[i].valid;
    return n;
}

static const radar_target_t *first(void)
{
    for (int i = 0; i < RADAR_MAX_TARGETS; i++)
        if (F->target[i].valid) return &F->target[i];
    return NULL;
}

static const p50_t SIT = {true, 500, 2500, 0}, GONE = {false, 0, 0, 0};   /* range 2550 mm */

static void test_hold_and_release(void)
{
    quiet();
    for (int i = 0; i < 30; i++) step(SIT, 0, 255);
    const radar_target_t *t = first();
    CHECK(F->sensor == RADAR_SENSOR_BOTH && F->count == 1 && F->arc_count == 0 && t && !t->held && !t->moving,
          "seen by both: sensor %d count %d arcs %d", F->sensor, F->count, F->arc_count);
    if (!t) return;
    int id = t->id, x = t->x_mm, y = t->y_mm, bad = 0, held_n = 0;
    for (int i = 0; i < 100; i++) {   /* the LD2450 drops them; the LD2410B still sees them */
        step(GONE, 0, 255);
        t = first();
        bad += !t || F->count != 1 || nvalid() != 1 || t->id != id || t->x_mm != x || t->y_mm != y || F->arc_count;
        held_n += t && t->held;
    }
    CHECK(bad == 0 && held_n >= 95, "hold on still dropout: %d bad frames, held in %d of 100", bad, held_n);
    int gone_at = -1;
    for (int i = 0; i < 20 && gone_at < 0; i++) {   /* the LD2410B loses them too */
        step(GONE, 0, 0);
        if (!first()) gone_at = i + 1;
    }
    CHECK(gone_at >= 3 && gone_at <= 12, "release on LD2410B loss after %d frames (want about 1 s)", gone_at);
    CHECK(F->count == 0 && F->arc_count == 0, "nothing left after the release");
}

static void test_cap(void)
{
    quiet();
    for (int i = 0; i < 30; i++) step(SIT, 0, 255);
    for (int i = 0; i < 600; i++) step(GONE, 0, 255);   /* 60 s since the dropout */
    const radar_target_t *t = first();
    CHECK(t && t->held, "still held 60 s after the dropout (59.6 s into the hold)");
    for (int i = 0; i < 10; i++) step(GONE, 0, 255);
    CHECK(!first() && F->count == 0, "the hold is capped at 60 s");
}

static void test_reacquire(void)
{
    quiet();
    for (int i = 0; i < 30; i++) step(SIT, 0, 255);
    int id = first() ? first()->id : -1;
    for (int i = 0; i < 30; i++) step(GONE, 0, 255);
    CHECK(first() && first()->held, "held before the pick-up");
    p50_t back = {true, 800, 2700, 25};   /* 0.36 m away, moving a little, as people are when the LD2450 finds them */
    int bad = 0;
    for (int i = 0; i < 30; i++) {
        step(back, 0, 275);
        const radar_target_t *t = first();
        bad += !t || nvalid() != 1 || F->count != 1 || t->id != id || t->held;
    }
    CHECK(bad == 0, "re-acquire merges: same id %d, not held, no duplicate (%d bad frames)", id, bad);
    CHECK(first() && abs(first()->x_mm - 800) < 120, "follows the new position: x %d", first() ? first()->x_mm : 0);
}

static void test_arcs(void)
{
    quiet();
    for (int i = 0; i < 20; i++) step(SIT, 0, 255);
    CHECK(F->arc_count == 0, "no arc before the extra return");
    int shown_at = -1;
    for (int i = 0; i < 12; i++) {   /* someone moving at 4.5 m that the LD2450 doesn't report */
        step(SIT, 450, 255);
        if (shown_at < 0 && F->arc_count) shown_at = i + 1;
    }
    CHECK(shown_at >= 5 && shown_at <= 7, "unmatched moving return becomes an arc after %d frames (want 0.5 s)", shown_at);
    CHECK(F->arc_count == 1 && F->arc[0].moving && F->arc[0].range_mm == 4500 && F->count == 1,
          "arc: %d arcs, moving %d, %u mm, %d targets", F->arc_count, F->arc[0].moving, F->arc[0].range_mm, F->count);
    int hidden_at = -1;
    for (int i = 0; i < 25 && hidden_at < 0; i++) {   /* it goes away */
        step(SIT, 0, 255);
        if (!F->arc_count) hidden_at = i + 1;
    }
    CHECK(hidden_at >= 10 && hidden_at <= 12, "the arc hides after %d frames (want 1 s)", hidden_at);
    int blips = 0;
    for (int i = 0; i < 20; i++) {   /* a 0.3 s blip never shows */
        step(SIT, i % 10 < 3 ? 450 : 0, 255);
        blips += F->arc_count;
    }
    CHECK(blips == 0, "short blips are debounced (%d frames with an arc)", blips);
    for (int i = 0; i < 10; i++) step(SIT, 0, 400);   /* the nearest still return is someone else */
    CHECK(F->arc_count == 1 && !F->arc[0].moving && F->arc[0].range_mm == 4000, "unmatched still return -> still arc");
    quiet();   /* a fidget: a moving return at a still person's range is that person, not an arc */
    int fidget = 0;
    for (int i = 0; i < 40; i++) {
        step(SIT, i >= 10 ? 260 : 0, 255);
        fidget += F->arc_count;
    }
    CHECK(fidget == 0 && F->count == 1, "moving return within 0.6 m of a still target: no arc (%d arc frames)", fidget);
    for (int i = 0; i < 10; i++) step(SIT, 330, 255);   /* 0.75 m away: someone else */
    CHECK(F->arc_count == 1 && F->arc[0].moving && F->arc[0].range_mm == 3300, "moving return 0.75 m from a still target -> arc");
}

static void test_all_matched(void)
{
    quiet();
    p50_t walker = {true, 0, 3000, 40};
    int arcs = 0, wrong = 0;
    for (int i = 0; i < 60; i++) {
        step(walker, 300, 300);
        arcs += F->arc_count;
        wrong += F->count != 1 || F->sensor != RADAR_SENSOR_BOTH;
    }
    CHECK(arcs == 0 && wrong == 0, "everything matches: %d arc frames, %d wrong frames", arcs, wrong);
}

static void test_aux_lost(void)
{
    quiet();
    for (int i = 0; i < 30; i++) step(SIT, 0, 255);
    for (int i = 0; i < 10; i++) step(GONE, 0, 255);
    CHECK(first() && first()->held, "held before the LD2410B stream stops");
    int gone_at = -1;
    for (int i = 0; i < 30 && gone_at < 0; i++) {   /* the LD2410B stream stops; the LD2450 goes on */
        step2(GONE, 0, 0, false);
        if (!first()) gone_at = i + 1;
    }
    CHECK(gone_at > 0 && gone_at <= 20, "the hold ends when the LD2410B stream stops (%d frames)", gone_at);
    CHECK(F->sensor == RADAR_SENSOR_LD2450 && F->link == RADAR_LINK_OK && F->arc_count == 0, "back to LD2450 alone");
}

static void test_sim(void)
{
    int scn = -1;
    for (int i = 0; i < radar_scenario_count(); i++)
        if (!strcmp(radar_scenario_name(i), "Still person lost")) scn = i;
    CHECK(scn >= 0, "scenario Still person lost exists");
    if (scn < 0) return;
    for (int mode = 0; mode < 2; mode++) {
        radar_sensor_t s = mode ? RADAR_SENSOR_BOTH : RADAR_SENSOR_LD2450;
        radar_set_sim_sensor(s);
        radar_set_scenario(scn);
        uint32_t t0 = now, seq = F->seq;
        int frames = 0, both = 0, shown = 0, faint = 0, held_faint = 0, dup = 0, over = 0;
        while (now - t0 < 120000) {
            radar_tick(now += 16 + (now % 3 == 0));
            if (F->seq == seq || now - t0 < 3000) {
                seq = F->seq;
                continue;
            }
            seq = F->seq;
            frames++;
            both += F->sensor == RADAR_SENSOR_BOTH;
            over += F->count > 3;
            const person_t *sit = &room_people()[0];
            bool near = false, held = false;
            for (int i = 0; i < RADAR_MAX_TARGETS; i++) {
                const radar_target_t *t = &F->target[i];
                if (!t->valid) continue;
                if (hypotf(t->x_mm / 1000.0f - sit->x, t->y_mm / 1000.0f - sit->y) < 0.6f) near = true, held |= t->held;
                for (int j = i + 1; j < RADAR_MAX_TARGETS; j++)
                    dup += F->target[j].valid && hypotf((t->x_mm - F->target[j].x_mm) / 1000.0f, (t->y_mm - F->target[j].y_mm) / 1000.0f) < 0.5f;
            }
            shown += near;
            faint += sit->faint;
            held_faint += sit->faint && held;
        }
        printf("%-7s Still person lost: %d frames, sensor BOTH %d, sitter on screen %.1f%%, LD2450 lost them in %d frames, "
               "held through %d of those, duplicates %d\n", mode ? "BOTH" : "LD2450", frames, both, 100.0 * shown / frames,
               faint, held_faint, dup);
        CHECK(over == 0 && dup == 0, "no more than 3 targets, no duplicate dots");
        if (mode) {
            CHECK(both == frames && shown > 0.97 * frames && held_faint > 0.9 * faint && faint > 200,
                  "BOTH: the sitter stays on screen through the LD2450's dropouts");
        } else {
            CHECK(shown < 0.8 * frames && held_faint == 0, "LD2450 alone loses the sitter (so the demo shows the difference)");
        }
    }
}

int main(void)
{
    radar_init();
    F = radar_get();
    test_hold_and_release();
    test_cap();
    test_reacquire();
    test_arcs();
    test_all_matched();
    test_aux_lost();
    test_sim();
    printf("%s: %d checks, %d failures\n", fails ? "FAILED" : "ALL OK", checks, fails);
    return fails != 0;
}
#endif
