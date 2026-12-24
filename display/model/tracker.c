/* LD2450 people tracker. See tracker.h.
 *  - Association: the best assignment of the (at most 3) detections to the tracks, on predicted
 *    position and Doppler speed (that tells two people apart when they cross). A track coasts over
 *    3 missed frames; a released id rests 150 ms so its slot reads empty before reuse.
 *  - Moving / still: Doppler (radial) speed AND how far the smoothed track wandered lately
 *    (someone walking across the beam has almost no radial speed), with hysteresis. A still
 *    target is drawn at its 1.6 s average, which only moves past 5 cm.
 *  - Hold (combined mode): a still or slow track that the LD2450 loses is kept at its last
 *    position while the LD2410B reports something still within 0.6 m of its range, at most 60 s.
 *    It ends 0.7 s after that support stops (about 1 s with the LD2410B's own 3-frame hold).
 *    A detection within 0.8 m picks it back up with the same id. */
#include "tracker.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#define COAST_FRAMES    3       /* a track survives this many frames without a detection */
#define GATE_M          1.0f    /* association gate, plus 2 m/s for the time since the last fix */
#define POS_SIGMA_M     0.25f   /* association cost: position error over this, squared ... */
#define DOPPLER_SIGMA   30.0f   /* ... plus radial speed change (cm/s) over this, squared */
#define MOVE_CMS        15      /* moving evidence: radial speed at least this ... */
#define MOVE_SPREAD_M   0.5f    /* ... or the track wandered this far within the history window */
#define STILL_CMS       8       /* still evidence: radial speed below this ... */
#define STILL_SPREAD_M  0.3f    /* ... and the track stayed within this */
#define TO_MOVING_MS    200     /* evidence must last this long to flip the state */
#define TO_STILL_MS     1000
#define SMOOTH_S        0.3f    /* position smoothing for the moving / still test */
#define STILL_HOLD_M    0.05f   /* a still target is drawn in place until it shifts more than this */
#define HIST            16      /* smoothed positions kept per track (1.6 s at 10 Hz) */
#define ID_REST_MS      150     /* a released id stays unused this long (its slot reads empty) */
#define MATCH_M         0.6f    /* an LD2410B still distance this close to the range supports a hold */
#define REACQUIRE_M     0.8f    /* a detection this close to a held person is that person */
#define HOLD_SLOW_MPS   0.3f    /* "slow": under this ground speed (and under MOVE_CMS radially) */
#define HOLD_GRACE_MS   700     /* a hold ends this long after the LD2410B stops supporting it */
#define HOLD_MAX_MS     60000

typedef struct {
    bool used, moving, pinned, held;
    uint8_t id, missed, hn, hi;
    int8_t ev;                    /* current evidence: 1 moving, -1 still, 0 neither */
    int16_t speed;                /* radial, cm/s, + = away */
    float x, y, sx, sy, vx, vy;   /* last fix, smoothed position (m); velocity (m/s) */
    float px, py;                 /* where a still (pinned) or held target is drawn */
    float held_m;                 /* its range when the hold began */
    uint32_t t_last, ev_t, held_since, support_t;
    float hx[HIST], hy[HIST];
    uint32_t ht[HIST];
} track_t;

static struct {
    track_t trk[RADAR_MAX_TARGETS];
    uint32_t freed_at[RADAR_MAX_TARGETS + 1];
    uint32_t now;
} T;

void tracker_reset(uint32_t now_ms)
{
    memset(&T, 0, sizeof T);
    T.now = now_ms;
    for (int i = 0; i <= RADAR_MAX_TARGETS; i++) T.freed_at[i] = now_ms - 60000u;
}

static void track_velocity(track_t *k)
{
    k->vx = k->vy = 0;
    if (k->hn < 6) return;
    int lag = k->hn >= 11 ? 8 : k->hn - 3;   /* compare the last 3 fixes with 3 from ~0.8 s before */
    float ax = 0, ay = 0, bx = 0, by = 0, dt = 0;
    uint32_t t0 = k->ht[(k->hi + HIST - 1) % HIST];
    for (int j = 0; j < 3; j++) {
        int a = (k->hi + HIST - 1 - j) % HIST, b = (k->hi + 2 * HIST - 1 - j - lag) % HIST;
        ax += k->hx[a];
        ay += k->hy[a];
        bx += k->hx[b];
        by += k->hy[b];
        dt += (float)(int32_t)(k->ht[a] - t0) - (float)(int32_t)(k->ht[b] - t0);
    }
    dt /= 3000.0f;
    if (dt < 0.2f) return;
    k->vx = (ax - bx) / 3.0f / dt;
    k->vy = (ay - by) / 3.0f / dt;
}

/* moving / still from Doppler (radial) and from how far the smoothed track wandered lately
 * (tangential walkers): position noise of a few cm can't fake half a metre */
static void classify(track_t *k, bool fresh)
{
    float spread = 0;
    for (int j = 0; j < k->hn; j++) {
        float dx = k->hx[j] - k->sx, dy = k->hy[j] - k->sy, d = sqrtf(dx * dx + dy * dy);
        if (d > spread) spread = d;
    }
    int sp = abs(k->speed);
    int8_t ev = (sp >= MOVE_CMS || spread >= MOVE_SPREAD_M) ? 1 : (sp < STILL_CMS && spread < STILL_SPREAD_M) ? -1 : 0;
    if (fresh || ev != k->ev) {
        k->ev = ev;
        k->ev_t = T.now;
    }
    if (fresh) {
        k->moving = sp >= MOVE_CMS;
        return;
    }
    uint32_t held = T.now - k->ev_t;
    if (!k->moving && ev == 1 && held >= TO_MOVING_MS) k->moving = true;
    if (k->moving && ev == -1 && held >= TO_STILL_MS) k->moving = false;
}

static void track_fix(track_t *k, float x, float y, int16_t speed, bool fresh)
{
    float a = fresh ? 1.0f : 1.0f - expf(-(float)(int32_t)(T.now - k->t_last) / 1000.0f / SMOOTH_S);
    k->sx += (x - k->sx) * a;
    k->sy += (y - k->sy) * a;
    k->x = x;
    k->y = y;
    k->speed = speed;
    k->missed = 0;
    k->t_last = T.now;
    k->hx[k->hi] = k->sx;
    k->hy[k->hi] = k->sy;
    k->ht[k->hi] = T.now;
    k->hi = (uint8_t)((k->hi + 1) % HIST);
    if (k->hn < HIST) k->hn++;
    track_velocity(k);
    classify(k, fresh);
}

/* the free id released longest ago, or 0 if every free id was released in the last ID_REST_MS:
 * a slot reads empty for at least a frame before it holds someone else, so the UI never takes a
 * new person for the old one jumping */
static uint8_t new_id(void)
{
    int best = 0;
    int32_t best_age = ID_REST_MS - 1;
    for (int id = 1; id <= RADAR_MAX_TARGETS; id++) {
        bool busy = false;
        for (int i = 0; i < RADAR_MAX_TARGETS; i++) busy |= T.trk[i].used && T.trk[i].id == id;
        int32_t age = (int32_t)(T.now - T.freed_at[id]);
        if (!busy && age > best_age) best_age = age, best = id;
    }
    return (uint8_t)best;
}

/* where the target is drawn: moving = the latest fix; still = its average over the history
 * window, moved only past STILL_HOLD_M (a dot that stands still stays still); held = frozen */
static void display_pos(track_t *k, float *x, float *y)
{
    if (k->moving && !k->held) {
        k->pinned = false;
        *x = k->x;
        *y = k->y;
        return;
    }
    if (!k->held) {
        float mx = k->sx, my = k->sy;
        if (k->hn) {
            mx = my = 0;
            for (int j = 0; j < k->hn; j++) {
                mx += k->hx[j];
                my += k->hy[j];
            }
            mx /= (float)k->hn;
            my /= (float)k->hn;
        }
        float dx = mx - k->px, dy = my - k->py;
        if (!k->pinned || dx * dx + dy * dy > STILL_HOLD_M * STILL_HOLD_M) {
            k->px = mx;
            k->py = my;
            k->pinned = true;
        }
    }
    *x = k->px;
    *y = k->py;
}

static void release(track_t *k)
{
    T.freed_at[k->id] = T.now;
    k->used = false;
}

static bool supported(const tracker_aux_t *aux, float range_m)
{
    return aux && aux->alive && aux->still_on && fabsf(aux->still_m - range_m) <= MATCH_M;
}

/* the LD2450 has lost this track for good: hold it if it was still or slow and the LD2410B
 * still sees something still at its range, else let it go */
static void lose(track_t *k, const tracker_aux_t *aux)
{
    bool slow = !k->moving || (abs(k->speed) < MOVE_CMS && hypotf(k->vx, k->vy) < HOLD_SLOW_MPS);
    float x, y;
    display_pos(k, &x, &y);
    float r = sqrtf(x * x + y * y);
    if (!slow || !supported(aux, r)) {
        release(k);
        return;
    }
    k->held = k->pinned = true;
    k->moving = false;
    k->px = x;
    k->py = y;
    k->held_m = r;
    k->held_since = k->support_t = T.now;
}

void tracker_update(const ld2450_report_t *r, const tracker_aux_t *aux, uint32_t now_ms)
{
    T.now = now_ms;
    float dx[LD2450_TARGETS], dy[LD2450_TARGETS];
    int16_t ds[LD2450_TARGETS];
    int nd = 0;
    for (int i = 0; i < LD2450_TARGETS; i++) {
        if (!r->t[i].present) continue;
        dx[nd] = LD2450_X_SIGN * r->t[i].x_mm / 1000.0f;
        dy[nd] = r->t[i].y_mm / 1000.0f;
        ds[nd] = (int16_t)(LD2450_SPEED_SIGN * r->t[i].speed_cms);
        nd++;
    }
    /* best assignment of detections to tracks: most matches first, then the lowest cost */
    int best[LD2450_TARGETS] = {-1, -1, -1}, best_n = -1;
    float best_cost = 0;
    for (int code = 0; code < 64; code++) {
        int c[3] = {code % 4 - 1, code / 4 % 4 - 1, code / 16 % 4 - 1}, n = 0;
        float cost = 0;
        bool ok = true;
        for (int d = 0; d < 3 && ok; d++) {
            if (c[d] < 0) continue;
            const track_t *k = &T.trk[c[d]];
            if (d >= nd || !k->used || (d > 0 && c[d] == c[0]) || (d > 1 && c[d] == c[1])) {
                ok = false;
                break;
            }
            float dt = (float)(int32_t)(T.now - k->t_last) / 1000.0f;
            float ex = dx[d] - (k->held ? k->px : k->x + k->vx * dt), ey = dy[d] - (k->held ? k->py : k->y + k->vy * dt);
            float gate = k->held ? REACQUIRE_M : GATE_M + 2.0f * dt;
            if (ex * ex + ey * ey > gate * gate) ok = false;
            float es = (ds[d] - (k->held ? 0 : k->speed)) / DOPPLER_SIGMA;   /* tells apart two people crossing */
            cost += (ex * ex + ey * ey) / (POS_SIGMA_M * POS_SIGMA_M) + es * es;
            n++;
        }
        if (ok && (n > best_n || (n == best_n && cost < best_cost))) {
            best_n = n;
            best_cost = cost;
            memcpy(best, c, sizeof best);
        }
    }
    bool hit[RADAR_MAX_TARGETS] = {0};
    for (int d = 0; d < nd; d++) {
        if (best[d] < 0) continue;
        track_t *k = &T.trk[best[d]];
        hit[best[d]] = true;
        bool back = k->held;   /* a held person picked up again: same id, a fresh start */
        if (back) {
            k->held = k->pinned = false;
            k->hn = k->hi = 0;
        }
        track_fix(k, dx[d], dy[d], ds[d], back);
    }
    for (int i = 0; i < RADAR_MAX_TARGETS; i++) {   /* coast over a dropout, then hold or let go */
        track_t *k = &T.trk[i];
        if (!k->used || hit[i]) continue;
        if (k->missed < 255) k->missed++;
        if (k->held) {
            if (supported(aux, k->held_m)) k->support_t = T.now;
            if (T.now - k->support_t > HOLD_GRACE_MS || T.now - k->held_since > HOLD_MAX_MS) release(k);
        } else if (k->missed > COAST_FRAMES) {
            lose(k, aux);
        }
    }
    for (int d = 0; d < nd; d++) {   /* someone new: a free track with a rested id, else wait */
        if (best[d] >= 0) continue;
        int slot = -1;
        for (int i = 0; i < RADAR_MAX_TARGETS && slot < 0; i++)
            if (!T.trk[i].used) slot = i;
        uint8_t id = slot >= 0 ? new_id() : 0;
        if (!id) continue;
        track_t *k = &T.trk[slot];
        memset(k, 0, sizeof *k);
        k->id = id;
        k->used = true;
        track_fix(k, dx[d], dy[d], ds[d], true);
    }
}

uint8_t tracker_publish(radar_target_t out[RADAR_MAX_TARGETS])
{
    uint8_t n = 0;
    for (int i = 0; i < RADAR_MAX_TARGETS; i++) {
        track_t *k = &T.trk[i];
        if (!k->used) continue;
        float x, y;
        display_pos(k, &x, &y);
        radar_target_t *o = &out[k->id - 1];
        o->valid = o->has_angle = true;
        o->moving = k->moving;
        o->held = k->held;
        o->id = k->id;
        o->x_mm = (int16_t)lroundf(x * 1000.0f);
        o->y_mm = (int16_t)lroundf(y * 1000.0f);
        o->range_mm = (uint16_t)lroundf(sqrtf(x * x + y * y) * 1000.0f);
        o->angle_cdeg = (int16_t)lroundf(atan2f(x, y) * 5729.578f);
        o->speed_cms = k->held ? 0 : k->speed;
        n++;
    }
    return n;
}
