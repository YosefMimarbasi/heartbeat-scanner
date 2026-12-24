/* Native tests for the LD2450 protocol module: the worked example from the Hi-Link instruction
 * manual, command builders, ACK decoders, corruption and resynchronisation, and a fuzz run of 3000
 * frames buried in hostile garbage and fed in random chunks.
 * Build + run (from display/):
 *   zig cc -target x86_64-windows-gnu -O2 -Imodel model/tests/test_ld2450.c model/ld2450.c -o build/test_ld2450.exe
 * The whole file is skipped in the wasm build (build.py defines UI_SIM). */
#ifndef UI_SIM
#include <stdio.h>
#include <string.h>

#include "../ld2450.h"

static int fails, checks;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("  FAIL line %d: ", __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static size_t unhex(const char *s, uint8_t *out)
{
    size_t n = 0;
    unsigned v;
    int k;
    while (sscanf(s, " %2x%n", &v, &k) == 1) {
        out[n++] = (uint8_t)v;
        s += k;
    }
    return n;
}

static void bytes_eq(const char *name, const uint8_t *got, size_t n, const char *hex)
{
    uint8_t want[128];
    size_t m = unhex(hex, want);
    bool ok = n == m && memcmp(got, want, n) == 0;
    CHECK(ok, "%s: got %zu bytes, want %zu", name, n, m);
    if (!ok) {
        printf("    got :");
        for (size_t i = 0; i < n; i++) printf(" %02X", got[i]);
        printf("\n    want: %s\n", hex);
    }
}

#define MAXF 3100
static ld2450_report_t reps[MAXF];
static ld2450_ack_t acks[8];
static int nrep, nack;

static void on_rep(void *u, const ld2450_report_t *r)
{
    (void)u;
    if (nrep < MAXF) reps[nrep] = *r;
    nrep++;
}

static void on_ack(void *u, const ld2450_ack_t *a)
{
    (void)u;
    if (nack < 8) acks[nack] = *a;
    nack++;
}

static void reset(ld2450_parser_t *p)
{
    ld2450_parser_init(p, on_rep, on_ack, NULL);
    nrep = nack = 0;
}

static void feed_hex(ld2450_parser_t *p, const char *hex)
{
    uint8_t b[512];
    ld2450_feed(p, b, unhex(hex, b));
}

/* the example frame in chapter 6 of the Hi-Link "HLK-LD2450 Instruction manual" V1.00 */
static const char *MANUAL =
    "AA FF 03 00 0E 03 B1 86 10 00 40 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 55 CC";

static void test_manual_example(void)
{
    ld2450_parser_t p;
    reset(&p);
    feed_hex(&p, MANUAL);
    const ld2450_target_t *t = &reps[0].t[0];
    CHECK(nrep == 1 && p.bad_frames == 0, "manual frame: %d reports", nrep);
    CHECK(t->present && t->x_mm == -782 && t->y_mm == 1713 && t->speed_cms == -16 && t->resolution_mm == 320,
          "manual: x %d y %d speed %d res %u (want -782 1713 -16 320)", t->x_mm, t->y_mm, t->speed_cms,
          t->resolution_mm);
    CHECK(!reps[0].t[1].present && !reps[0].t[2].present, "targets 2 and 3 absent");
    uint8_t b[32];
    bytes_eq("encode manual frame", b, ld2450_encode_report(&reps[0], b), MANUAL);
    CHECK(ld2450_decode_value(0x00, 0x80) == 0 && ld2450_decode_value(0xFF, 0xFF) == 32767 &&
              ld2450_decode_value(0xFF, 0x7F) == -32767, "sign-magnitude edges");
}

static void test_builders(void)
{
    uint8_t b[LD2450_CMD_MAX];
    bytes_eq("enable config", b, ld2450_cmd_enable_config(b), "FD FC FB FA 04 00 FF 00 01 00 04 03 02 01");
    bytes_eq("end config", b, ld2450_cmd_end_config(b), "FD FC FB FA 02 00 FE 00 04 03 02 01");
    bytes_eq("single target", b, ld2450_cmd_tracking(b, false), "FD FC FB FA 02 00 80 00 04 03 02 01");
    bytes_eq("multi target", b, ld2450_cmd_tracking(b, true), "FD FC FB FA 02 00 90 00 04 03 02 01");
    bytes_eq("query tracking", b, ld2450_cmd_query_tracking(b), "FD FC FB FA 02 00 91 00 04 03 02 01");
    bytes_eq("read version", b, ld2450_cmd_read_version(b), "FD FC FB FA 02 00 A0 00 04 03 02 01");
    bytes_eq("factory reset", b, ld2450_cmd_factory_reset(b), "FD FC FB FA 02 00 A2 00 04 03 02 01");
    bytes_eq("restart", b, ld2450_cmd_restart(b), "FD FC FB FA 02 00 A3 00 04 03 02 01");
    uint8_t big[32] = {0};
    CHECK(ld2450_cmd(b, 0x0001, big, 21) == 0, "an over-long value must be refused");
}

static void test_acks(void)
{
    ld2450_parser_t p;
    reset(&p);
    feed_hex(&p, "FD FC FB FA 08 00 FF 01 00 00 01 00 40 00 04 03 02 01");   /* enable config */
    feed_hex(&p, "FD FC FB FA 06 00 91 01 00 00 02 00 04 03 02 01");         /* tracking: multi */
    feed_hex(&p, "FD FC FB FA 0C 00 A0 01 00 00 00 00 02 01 16 24 06 22 04 03 02 01");
    feed_hex(&p, "FD FC FB FA 04 00 80 01 00 00 04 03 02 01");               /* single: OK */
    CHECK(nack == 4 && nrep == 0, "4 ACKs: got %d", nack);
    CHECK(acks[0].cmd == LD2450_CMD_ENABLE_CONFIG && acks[0].status == 0 && acks[0].len == 4, "enable ACK");
    CHECK(ld2450_decode_tracking(&acks[1]) == 2, "tracking mode multi");
    char v[24] = "";
    CHECK(ld2450_decode_version(&acks[2], v, sizeof v) && !strcmp(v, "V1.02.22062416"), "version %s", v);
    CHECK(acks[3].cmd == LD2450_CMD_SINGLE_TARGET && acks[3].status == 0, "single-target ACK");
    CHECK(ld2450_decode_tracking(&acks[2]) == 0 && !ld2450_decode_version(&acks[1], v, sizeof v),
          "decoders refuse the wrong ACK");
}

static void test_resync(void)
{
    ld2450_parser_t p;
    char hex[1024];
    reset(&p);   /* garbage around and between frames, then the same stream byte by byte */
    snprintf(hex, sizeof hex, "00 AA FF 03 AA 55 CC %s FD FC FB %s 01 AA FF", MANUAL, MANUAL);
    feed_hex(&p, hex);
    CHECK(nrep == 2, "garbage between frames: %d reports", nrep);
    reset(&p);
    uint8_t b[512];
    size_t n = unhex(hex, b);
    for (size_t i = 0; i < n; i++) ld2450_feed(&p, b + i, 1);
    CHECK(nrep == 2 && p.n == 2, "byte by byte: %d reports, %u bytes waiting", nrep, p.n);

    reset(&p);   /* a truncated frame, then a whole one that starts inside it */
    n = unhex(MANUAL, b);
    ld2450_feed(&p, b, 17);
    feed_hex(&p, MANUAL);
    feed_hex(&p, MANUAL);
    CHECK(nrep == 2, "after a truncated frame: %d reports", nrep);

    reset(&p);   /* corrupted frames are dropped, the next good one is kept */
    const char *bad[] = {
        "AA FF 03 00 0E 03 B1 86 10 00 40 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 55 CD",  /* tail */
        "AA FF 03 00 0E 03 B1 06 10 00 40 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 55 CC",  /* y < 0 */
        "AA FF 03 00 0E 7F B1 86 10 00 40 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 55 CC",  /* |x| huge */
        "AA FF 03 00 0E 03 B1 86 10 7F 40 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 55 CC",  /* speed */
        "FD FC FB FA 02 00 FF 00 04 03 02 01",                                                     /* own command */
    };
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) feed_hex(&p, bad[i]);
    feed_hex(&p, MANUAL);
    CHECK(nrep == 1 && nack == 0 && p.bad_frames >= 5 && p.n == 0, "corrupt frames rejected: %d reports, %u bad",
          nrep, (unsigned)p.bad_frames);
}

static uint32_t rng = 777;
static uint32_t rnd(void)
{
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return rng;
}

static void test_fuzz(void)
{
    static uint8_t stream[3000 * 48];
    static ld2450_report_t sent[3000];
    static const uint8_t frags[][4] = {{0xAA, 0xFF, 0x03, 0x00}, {0xAA, 0xFF, 0x03, 0}, {0x55, 0xCC, 0, 0},
                                       {0xFD, 0xFC, 0xFB, 0xFA}, {0x04, 0x03, 0x02, 0x01}};
    size_t len = 0;
    const int N = 3000;
    for (int i = 0; i < N; i++) {
        ld2450_report_t *r = &sent[i];
        memset(r, 0, sizeof *r);
        for (int s = 0; s < 3; s++) {
            if (rnd() % 3 == 0) continue;
            r->t[s].present = true;
            r->t[s].x_mm = (int16_t)((int)(rnd() % 12001) - 6000);
            r->t[s].y_mm = (int16_t)(1 + rnd() % 7000);
            r->t[s].speed_cms = (int16_t)((int)(rnd() % 601) - 300);
            r->t[s].resolution_mm = 320;
        }
        for (int k = rnd() % 3; k > 0; k--) {   /* garbage: random bytes and header / tail fragments */
            if (rnd() % 2) {
                size_t m = 1 + rnd() % 4;
                memcpy(stream + len, frags[rnd() % 5], m);
                len += m;
            } else {
                for (int j = rnd() % 6; j > 0; j--) stream[len++] = (uint8_t)rnd();
            }
        }
        len += ld2450_encode_report(r, stream + len);
    }
    ld2450_parser_t p;
    reset(&p);
    for (size_t i = 0; i < len;) {
        size_t k = 1 + rnd() % 48;
        if (k > len - i) k = len - i;
        ld2450_feed(&p, stream + i, k);
        i += k;
    }
    int match = 0;
    for (int i = 0; i < N && i < nrep; i++) {
        bool same = true;
        for (int s = 0; s < 3; s++) {
            const ld2450_target_t *a = &reps[i].t[s], *b = &sent[i].t[s];
            same &= a->present == b->present && (!a->present || (a->x_mm == b->x_mm && a->y_mm == b->y_mm &&
                                                                  a->speed_cms == b->speed_cms));
        }
        match += same;
    }
    printf("fuzz: %d frames in %zu bytes with garbage, %d received, %d identical, %u rejected, %u bytes skipped\n", N,
           len, nrep, match, (unsigned)p.bad_frames, (unsigned)p.skipped);
    CHECK(nrep == N && match == N, "fuzz: %d of %d frames recovered intact", match, N);
}

int main(void)
{
    test_manual_example();
    test_builders();
    test_acks();
    test_resync();
    test_fuzz();
    printf("%s: %d checks, %d failures\n", fails ? "FAILED" : "ALL OK", checks, fails);
    return fails != 0;
}
#endif
