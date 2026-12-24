/* The simulated room behind the radar demo. See room_sim.h.
 * Each person follows a script: walk a loop of waypoints (stopping where a waypoint has a pause,
 * rounding the corner where it has none), or stay put (standing sways a little, sitting barely
 * moves) with an occasional fidget. Coordinates: sensor at the origin, +y ahead, +x right. */
#include "room_sim.h"

#include <math.h>
#include <string.h>

#define MAX_WP 8
#define PI_F   3.1415927f

typedef struct {
    float x, y, pause;        /* m, m, s (0 = walk through without stopping) */
} wp_t;

typedef struct {
    float speed;              /* walking speed, m/s */
    uint8_t n;                /* waypoints; 1 = stays at wp[0] */
    bool sit;                 /* sitting (only with n == 1) */
    wp_t wp[MAX_WP];
    bool fades;               /* the LD2450 keeps losing this person while they sit still */
} script_t;

typedef struct {
    const char *name;         /* at most 20 characters */
    uint8_t people;
    bool unplugged;
    script_t p[ROOM_MAX_PEOPLE];
} scenario_t;

#define WALKER   {1.1f, 4, false, {{-2.2f, 2.6f, 1.0f}, {0.4f, 4.8f, 0.5f}, {2.4f, 2.4f, 1.5f}, {0.2f, 1.6f, 0.8f}}}
#define SHIFTER  {0.4f, 2, false, {{-1.9f, 1.4f, 14.0f}, {-1.65f, 1.6f, 9.0f}}}
#define WANDERER {0.7f, 3, false, {{-1.4f, 5.2f, 3.0f}, {-2.6f, 4.4f, 2.0f}, {-0.6f, 5.6f, 4.0f}}}

static const scenario_t SCN[] = {
    {"Three people", 3, false, {WALKER, SHIFTER, WANDERER}},
    {"Patrol", 1, false, {{1.2f, 4, false, {{-2.0f, 2.0f, 2.0f}, {2.0f, 2.0f, 0}, {2.0f, 5.0f, 2.0f}, {-2.0f, 5.0f, 0}}}}},
    {"Approach", 1, false, {{1.0f, 2, false, {{0.3f, 5.7f, 3.0f}, {0.1f, 1.0f, 3.0f}}}}},
    {"Crossing paths", 2, false,
     {{1.1f, 2, false, {{-3.0f, 3.0f, 1.0f}, {3.0f, 3.0f, 1.0f}}},
      {1.0f, 2, false, {{3.0f, 3.45f, 1.0f}, {-3.0f, 3.45f, 1.0f}}}}},
    {"Sitting still", 3, false,
     {{0, 1, true, {{-0.8f, 2.0f, 0}}}, {0, 1, true, {{1.5f, 3.5f, 0}}}, {0, 1, true, {{-2.4f, 4.4f, 0}}}}},
    {"Edge of view", 2, false,   /* an arc in and out of the +-60 deg cone, and a walk out past 6 m */
     {{1.0f, 8, false, {{-4.0f, 1.6f, 1.5f}, {-2.6f, 3.2f, 0}, {0.0f, 4.0f, 0}, {2.6f, 3.2f, 0},
                        {4.0f, 1.6f, 1.5f}, {2.6f, 3.2f, 0}, {0.0f, 4.0f, 0}, {-2.6f, 3.2f, 0}}},
      {0.9f, 2, false, {{0.8f, 2.5f, 1.0f}, {1.2f, 6.8f, 1.5f}}}}},
    {"Four people", 4, false,    /* one more than the LD2450 tracks: whoever is left out shows up */
     {{1.0f, 3, false, {{-0.6f, 2.6f, 1.0f}, {-0.8f, 6.6f, 2.0f}, {2.0f, 3.6f, 1.0f}}},  /* past 6 m */
      {0.9f, 3, false, {{3.8f, 1.6f, 2.0f}, {1.2f, 3.8f, 1.0f}, {-1.6f, 4.6f, 1.5f}}},   /* past 60 deg */
      {0, 1, false, {{-1.6f, 1.6f, 0}}}, {0, 1, false, {{2.6f, 5.0f, 0}}}}},           /* when one leaves */
    {"Empty room", 0, false, {{0}}},
    {"Sensor unplugged", 3, true, {WALKER, SHIFTER, WANDERER}},
    {"Still person lost", 2, false,   /* the LD2450 drops the sitter for seconds: both sensors hold the dot */
     {{0, 1, true, {{0.6f, 2.8f, 0}}, true},
      {0.9f, 3, false, {{-2.4f, 2.4f, 1.0f}, {-1.4f, 5.2f, 1.5f}, {-2.8f, 4.2f, 0}}}}},
};
#define N_SCN ((int)(sizeof SCN / sizeof SCN[0]))

typedef struct {
    uint8_t wp;               /* waypoint being walked to */
    float pause;              /* pause left, s */
    float fid_t, fid_len;     /* fidget: time left, length */
    float fid_ax, fid_ay;     /* fidget amplitude, m */
    float next_fid;           /* s until the next fidget */
    float sway;               /* sway phase, 0..1 */
    float fade_t;             /* fades: s until the LD2450 loses / finds this person again */
} state_t;

static struct {
    uint32_t rng;
    int scn;
    float t;
    person_t p[ROOM_MAX_PEOPLE];
    state_t s[ROOM_MAX_PEOPLE];
} R;

float room_rand(void)
{
    uint32_t x = R.rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    R.rng = x;
    return (float)(x >> 8) * (1.0f / 16777216.0f);
}

float room_gauss(void) { return (room_rand() + room_rand() + room_rand() + room_rand() - 2.0f) * 1.7320508f; }

void room_init(uint32_t seed)
{
    memset(&R, 0, sizeof R);
    R.rng = seed ? seed : 0x9E3779B9u;
    room_set_scenario(0);
}

int room_scenario_count(void) { return N_SCN; }

const char *room_scenario_name(int s) { return s >= 0 && s < N_SCN ? SCN[s].name : ""; }

int room_scenario(void) { return R.scn; }

bool room_sensor_connected(void) { return !SCN[R.scn].unplugged; }

const person_t *room_people(void) { return R.p; }

float room_time(void) { return R.t; }

void room_set_scenario(int s)
{
    R.scn = s >= 0 && s < N_SCN ? s : 0;
    R.t = 0;
    memset(R.p, 0, sizeof R.p);
    memset(R.s, 0, sizeof R.s);
    const scenario_t *sc = &SCN[R.scn];
    for (int i = 0; i < sc->people && i < ROOM_MAX_PEOPLE; i++) {
        const script_t *ps = &sc->p[i];
        R.p[i].present = true;
        R.p[i].x = ps->wp[0].x;
        R.p[i].y = ps->wp[0].y;
        R.s[i].wp = ps->n > 1 ? 1 : 0;
        R.s[i].next_fid = 6.0f + 20.0f * room_rand();
        R.s[i].sway = room_rand();
        if (ps->fades) R.s[i].fade_t = 5.0f + 2.0f * room_rand();
    }
}

static void stay(person_t *p, state_t *st, const script_t *ps, float dt)
{
    float f = 0;
    if (st->fid_t > 0) {   /* fidget: a short smooth shift and back */
        st->fid_t -= dt;
        f = sinf(PI_F * fminf(1.0f, fmaxf(0.0f, 1.0f - st->fid_t / st->fid_len)));
    } else if ((st->next_fid -= dt) <= 0) {
        st->fid_len = st->fid_t = 1.0f + 1.5f * room_rand();
        st->fid_ax = (ps->sit ? 0.08f : 0.15f) * (2.0f * room_rand() - 1.0f);
        st->fid_ay = (ps->sit ? 0.06f : 0.12f) * (2.0f * room_rand() - 1.0f);
        st->next_fid = (ps->sit ? 18.0f : 10.0f) + 25.0f * room_rand();
    }
    st->sway += dt / 4.3f;
    if (st->sway >= 1.0f) st->sway -= 1.0f;
    float sway = (ps->sit ? 0.004f : 0.015f) * sinf(2.0f * PI_F * st->sway);
    float nx = ps->wp[0].x + st->fid_ax * f + sway, ny = ps->wp[0].y + st->fid_ay * f;
    p->vx = (nx - p->x) / dt;
    p->vy = (ny - p->y) / dt;
    p->x = nx;
    p->y = ny;
    p->fidget = f;
    if (ps->fades && (st->fade_t -= dt) <= 0) {   /* the LD2450 loses a still sitter now and then */
        p->faint = !p->faint;
        st->fade_t = p->faint ? 4.0f + 4.0f * room_rand() : 6.0f + 3.0f * room_rand();
    }
}

static void walk(person_t *p, state_t *st, const script_t *ps, float dt)
{
    float k = 1.0f - expf(-dt / 0.35f), tx = 0, ty = 0;
    if (st->pause > 0) {
        st->pause -= dt;
    } else {
        const wp_t *w = &ps->wp[st->wp];
        float dx = w->x - p->x, dy = w->y - p->y, d = sqrtf(dx * dx + dy * dy);
        if (w->pause > 0 ? d < 0.05f : d < 0.45f) {   /* arrived: stop there, or round the corner */
            if (w->pause > 0) st->pause = w->pause * (0.8f + 0.4f * room_rand());
            st->wp = (uint8_t)((st->wp + 1) % ps->n);
        } else {
            float v = w->pause > 0 ? fminf(ps->speed, 1.4f * d) : ps->speed;
            tx = dx / d * v;
            ty = dy / d * v;
        }
    }
    p->vx += (tx - p->vx) * k;
    p->vy += (ty - p->vy) * k;
    p->x += p->vx * dt;
    p->y += p->vy * dt;
    p->fidget = 0;
}

void room_step(float dt)
{
    const scenario_t *sc = &SCN[R.scn];
    R.t += dt;
    for (int i = 0; i < ROOM_MAX_PEOPLE; i++) {
        if (!R.p[i].present) continue;
        if (sc->p[i].n <= 1) stay(&R.p[i], &R.s[i], &sc->p[i], dt);
        else walk(&R.p[i], &R.s[i], &sc->p[i], dt);
    }
}
