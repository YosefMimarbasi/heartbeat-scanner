/* Simulated radar front ends: room people -> real LD2450 / LD2410B frames. See sensor_sim.h. */
#include "sensor_sim.h"

#include <math.h>
#include <string.h>

#include "ld2410.h"
#include "ld2450.h"

#define PI_F      3.1415927f
#define DEG       (PI_F / 180.0f)
#define FOV_DEG   60.0f
#define MIN_M     0.3f
#define MAX_M     6.0f
#define HOLD_S    5.0f     /* LD2410B "no one" duration, factory default */
#define GATE_M    0.75f
#define LD2410_MAX_M 6.75f   /* the end of gate 8 */

static struct {
    int8_t slot[LD2450_TARGETS];                    /* person in each LD2450 slot, -1 = free */
    float nr[LD2450_TARGETS], na[LD2450_TARGETS];   /* smooth range (m) and bearing (deg) noise */
    uint8_t drop[ROOM_MAX_PEOPLE];                  /* frames of dropout left */
    float hold;                                     /* LD2410B presence hold left, s */
    uint16_t hold_cm;
} S;

void sensor_sim_reset(void)
{
    memset(&S, 0, sizeof S);
    for (int i = 0; i < LD2450_TARGETS; i++) S.slot[i] = -1;
}

static float clampf(float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }

/* the LD2410B's distances are coarse: they land on half-gate steps (37.5 cm) plus a little noise */
static uint16_t coarse_cm(float r, float noise_cm)
{
    return (uint16_t)clampf(roundf(r / (GATE_M / 2.0f)) * (GATE_M * 50.0f) + noise_cm * room_gauss(), 0, 900);
}

/* range (m), bearing (deg, + = right), radial speed (m/s, + = away) */
static void polar(const person_t *p, float *r, float *a, float *vr)
{
    *r = sqrtf(p->x * p->x + p->y * p->y);
    *a = atan2f(p->x, p->y) / DEG;
    *vr = *r > 0.01f ? (p->x * p->vx + p->y * p->vy) / *r : 0.0f;
}

static float ground_speed(const person_t *p) { return sqrtf(p->vx * p->vx + p->vy * p->vy); }

size_t sensor_sim_ld2450(const person_t *pp, uint8_t *out)
{
    bool seen[ROOM_MAX_PEOPLE] = {0}, shown[ROOM_MAX_PEOPLE] = {0}, taken[ROOM_MAX_PEOPLE] = {0};
    float r[ROOM_MAX_PEOPLE] = {0}, a[ROOM_MAX_PEOPLE] = {0}, vr[ROOM_MAX_PEOPLE] = {0};
    for (int i = 0; i < ROOM_MAX_PEOPLE; i++) {
        if (!pp[i].present) {
            S.drop[i] = 0;
            continue;
        }
        polar(&pp[i], &r[i], &a[i], &vr[i]);
        seen[i] = !pp[i].faint && r[i] >= MIN_M && r[i] <= MAX_M && fabsf(a[i]) <= FOV_DEG;
        if (!seen[i]) {
            S.drop[i] = 0;
            continue;
        }
        if (S.drop[i] == 0 && room_rand() < (ground_speed(&pp[i]) > 0.25f ? 0.004f : 0.015f))
            S.drop[i] = (uint8_t)(1.0f + room_rand() * 3.0f);   /* missed for 1-3 frames */
        shown[i] = S.drop[i] == 0;
        if (S.drop[i] > 0) S.drop[i]--;
    }
    for (int s = 0; s < LD2450_TARGETS; s++) {   /* a person keeps their slot until they leave the view */
        if (S.slot[s] >= 0 && !seen[S.slot[s]]) S.slot[s] = -1;
        if (S.slot[s] >= 0) taken[S.slot[s]] = true;
    }
    for (int s = 0; s < LD2450_TARGETS; s++) {   /* free slots go to the nearest people without one */
        if (S.slot[s] >= 0) continue;
        int best = -1;
        for (int i = 0; i < ROOM_MAX_PEOPLE; i++)
            if (shown[i] && !taken[i] && (best < 0 || r[i] < r[best])) best = i;
        if (best < 0) break;
        S.slot[s] = (int8_t)best;
        taken[best] = true;
        S.nr[s] = S.na[s] = 0;
    }
    ld2450_report_t rep;
    memset(&rep, 0, sizeof rep);
    for (int s = 0; s < LD2450_TARGETS; s++) {
        int i = S.slot[s];
        if (i < 0 || !shown[i]) continue;   /* a dropout reads as an empty slot */
        bool mv = ground_speed(&pp[i]) > 0.25f;
        float e = a[i] / FOV_DEG;
        float sr = 0.03f + 0.008f * r[i] + (mv ? 0.02f : 0.0f), sa = 1.0f + 2.0f * e * e + (mv ? 0.8f : 0.0f);
        S.nr[s] = 0.75f * S.nr[s] + 0.66f * sr * room_gauss();   /* AR(1): smooth, not white */
        S.na[s] = 0.75f * S.na[s] + 0.66f * sa * room_gauss();
        float rm = r[i] + S.nr[s], am = clampf(a[i] + S.na[s], -FOV_DEG, FOV_DEG) * DEG;
        float v = mv || pp[i].fidget > 0.2f ? vr[i] * 100.0f + 1.5f * room_gauss() : 0.8f * room_gauss();
        ld2450_target_t *t = &rep.t[s];
        t->present = true;
        t->x_mm = (int16_t)lroundf(LD2450_X_SIGN * rm * sinf(am) * 1000.0f);
        t->y_mm = (int16_t)lroundf(fmaxf(rm * cosf(am), 0.05f) * 1000.0f);
        t->speed_cms = (int16_t)lroundf(LD2450_SPEED_SIGN * v);
        t->resolution_mm = 320;
    }
    return ld2450_encode_report(&rep, out);
}

size_t sensor_sim_ld2410(const person_t *pp, float dt_s, uint8_t *out)
{
    static const float floor_s[LD2410_GATES] = {12, 9, 6, 5, 4, 4, 3, 3, 3};
    static const float floor_m[LD2410_GATES] = {6, 5, 4, 3, 3, 2, 2, 2, 2};
    static const uint8_t thr_m[LD2410_GATES] = {50, 50, 40, 30, 20, 15, 15, 15, 15};
    static const uint8_t thr_s[LD2410_GATES] = {40, 40, 40, 40, 30, 30, 20, 20, 20};  /* 0-1 not settable */
    float gm[LD2410_GATES], gs[LD2410_GATES], best_m = 0, best_s = 0, rm = 0, rs = 0;
    for (int g = 0; g < LD2410_GATES; g++) {
        gm[g] = floor_m[g] + 2.0f * fabsf(room_gauss());
        gs[g] = floor_s[g] + 2.5f * fabsf(room_gauss()) + (g == 5 ? 12.0f : 0.0f);   /* a wall ~4 m away */
    }
    for (int i = 0; i < ROOM_MAX_PEOPLE; i++) {
        if (!pp[i].present) continue;
        float r, a, vr, v = ground_speed(&pp[i]);
        polar(&pp[i], &r, &a, &vr);
        if (fabsf(a) > FOV_DEG || r > LD2410_MAX_M) continue;
        float k = fminf(1.0f, 1.6f / (r + 0.6f));
        float em = 100.0f * k * (v > 0.25f ? 0.55f + 0.45f * fminf(1.0f, v / 1.2f) : 0.14f + 0.6f * pp[i].fidget);
        float es = 100.0f * powf(k, 1.1f) * (v > 0.25f ? 0.45f : 1.0f);
        int pg = (int)clampf(r / GATE_M, 0, LD2410_GATES - 1);
        for (int g = 0; g < LD2410_GATES; g++) {
            float c = (g + 0.5f) * GATE_M, zm = (c - r) / 0.55f, zs = (c - r) / 0.42f;
            gm[g] = fmaxf(gm[g], floor_m[g] + em * expf(-0.5f * zm * zm));
            gs[g] = fmaxf(gs[g], floor_s[g] + es * expf(-0.5f * zs * zs));
        }
        float zp = ((pg + 0.5f) * GATE_M - r) / 0.55f, peak_m = floor_m[pg] + em * expf(-0.5f * zp * zp);
        float zq = ((pg + 0.5f) * GATE_M - r) / 0.42f, peak_s = floor_s[pg] + es * expf(-0.5f * zq * zq);
        if (peak_m > thr_m[pg] && (best_m == 0 || r < rm)) best_m = em, rm = r;   /* the nearest of each */
        if (peak_s > thr_s[pg] && (best_s == 0 || r < rs)) best_s = es, rs = r;
    }
    ld2410_report_t rep;
    memset(&rep, 0, sizeof rep);
    rep.type = LD2410_TYPE_ENGINEERING;
    rep.move_gates = rep.still_gates = LD2410_GATES;
    rep.has_aux = true;
    rep.light = 80;
    uint8_t mmax = 0, smax = 0;
    for (int g = 0; g < LD2410_GATES; g++) {
        rep.move_gate[g] = (uint8_t)clampf(gm[g] + 0.5f, 0, 100);
        rep.still_gate[g] = (uint8_t)clampf(gs[g] + 0.5f, 0, 100);
        if (rep.move_gate[g] > mmax) mmax = rep.move_gate[g];
        if (rep.still_gate[g] > smax) smax = rep.still_gate[g];
    }
    if (best_m > 0) {
        rep.target |= 1;
        rep.move_cm = coarse_cm(rm, 3.0f);
        rep.move_energy = mmax;
    }
    if (best_s > 0) {
        rep.target |= 2;
        rep.still_cm = coarse_cm(rs, 2.0f);
        rep.still_energy = smax;
    }
    if (rep.target) {   /* the sensor holds a detection for its "no one" duration */
        S.hold = HOLD_S;
        S.hold_cm = rep.still_cm ? rep.still_cm : rep.move_cm;
    } else if (S.hold > 0) {
        S.hold -= dt_s;
        rep.target = 2;
        rep.still_cm = S.hold_cm;
        rep.still_energy = smax;
    }
    if (rep.target == 3) rep.detect_cm = rep.move_cm < rep.still_cm ? rep.move_cm : rep.still_cm;
    else rep.detect_cm = rep.target == 1 ? rep.move_cm : rep.still_cm;
    rep.out_pin = rep.target != 0;
    return ld2410_encode_report(&rep, out);
}
