/* Native tests for the LD2410B protocol module: builders against the byte sequences in the
 * HLK-LD2410B serial protocol manual, the report and ACK decoders, resynchronisation, and a fuzz
 * run of 2000 frames buried in hostile garbage and fed in random chunks.
 * Build + run (from display/):
 *   zig cc -target x86_64-windows-gnu -O2 -Imodel model/tests/test_ld2410.c model/ld2410.c -o build/test_ld2410.exe
 * The whole file is skipped in the wasm build (build.py defines UI_SIM). */
#ifndef UI_SIM
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../ld2410.h"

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

/* ---------------------------------------------------------------- frame collection */
#define MAXF 2100
static ld2410_report_t reps[MAXF];
static ld2410_ack_t acks[16];
static int nrep, nack;

static void on_rep(void *u, const ld2410_report_t *r)
{
    (void)u;
    if (nrep < MAXF) reps[nrep] = *r;
    nrep++;
}

static void on_ack(void *u, const ld2410_ack_t *a)
{
    (void)u;
    if (nack < 16) acks[nack] = *a;
    nack++;
}

static void reset(ld2410_parser_t *p)
{
    ld2410_parser_init(p, on_rep, on_ack, NULL);
    nrep = nack = 0;
}

static void feed_hex(ld2410_parser_t *p, const char *hex)
{
    uint8_t b[256];
    ld2410_feed(p, b, unhex(hex, b));
}

static bool same_report(const ld2410_report_t *a, const ld2410_report_t *b)
{
    if (a->type != b->type || a->target != b->target || a->move_cm != b->move_cm || a->still_cm != b->still_cm ||
        a->detect_cm != b->detect_cm || a->move_energy != b->move_energy || a->still_energy != b->still_energy)
        return false;
    if (a->type == LD2410_TYPE_BASIC) return true;
    return a->move_gates == b->move_gates && a->still_gates == b->still_gates &&
           !memcmp(a->move_gate, b->move_gate, a->move_gates) && !memcmp(a->still_gate, b->still_gate, a->still_gates) &&
           a->has_aux == b->has_aux && (!a->has_aux || (a->light == b->light && a->out_pin == b->out_pin));
}

/* frames used below (hand-assembled, independent of the encoder) */
static const char *BASIC = "F4 F3 F2 F1 0D 00 02 AA 02 00 00 00 48 00 64 48 00 55 00 F8 F7 F6 F5";
static const char *ENG =
    "F4 F3 F2 F1 23 00 01 AA 03 50 00 3C 4B 00 5A 4B 00 08 08"
    " 0A 3C 14 05 03 02 01 01 00  00 00 5A 28 0F 0A 08 06 05  64 01 55 00 F8 F7 F6 F5";
static const char *ACK_ENABLE = "FD FC FB FA 08 00 FF 01 00 00 01 00 40 00 04 03 02 01";
static const char *ACK_PARAMS =
    "FD FC FB FA 1C 00 61 01 00 00 AA 08 08 08 32 32 28 1E 14 0F 0F 0F 0F"
    " 00 00 28 28 1E 1E 14 14 14 05 00 04 03 02 01";
static const char *ACK_VERSION = "FD FC FB FA 0C 00 A0 01 00 00 00 00 07 01 16 15 09 22 04 03 02 01";

static void test_builders(void)
{
    uint8_t b[LD2410_CMD_MAX];
    bytes_eq("enable config", b, ld2410_cmd_enable_config(b), "FD FC FB FA 04 00 FF 00 01 00 04 03 02 01");
    bytes_eq("end config", b, ld2410_cmd_end_config(b), "FD FC FB FA 02 00 FE 00 04 03 02 01");
    bytes_eq("engineering on", b, ld2410_cmd_engineering(b, true), "FD FC FB FA 02 00 62 00 04 03 02 01");
    bytes_eq("engineering off", b, ld2410_cmd_engineering(b, false), "FD FC FB FA 02 00 63 00 04 03 02 01");
    bytes_eq("max gate 8/8 5 s", b, ld2410_cmd_max_gate(b, 8, 8, 5),
             "FD FC FB FA 14 00 60 00 00 00 08 00 00 00 01 00 08 00 00 00 02 00 05 00 00 00 04 03 02 01");
    bytes_eq("max gate clamped", b, ld2410_cmd_max_gate(b, 1, 12, 300),
             "FD FC FB FA 14 00 60 00 00 00 02 00 00 00 01 00 08 00 00 00 02 00 2C 01 00 00 04 03 02 01");
    bytes_eq("gate 3 sensitivity 40/40", b, ld2410_cmd_gate_sensitivity(b, 3, 40, 40),
             "FD FC FB FA 14 00 64 00 00 00 03 00 00 00 01 00 28 00 00 00 02 00 28 00 00 00 04 03 02 01");
    bytes_eq("all gates 40/40", b, ld2410_cmd_gate_sensitivity(b, LD2410_ALL_GATES, 40, 40),
             "FD FC FB FA 14 00 64 00 00 00 FF FF 00 00 01 00 28 00 00 00 02 00 28 00 00 00 04 03 02 01");
    bytes_eq("sensitivity clamped", b, ld2410_cmd_gate_sensitivity(b, 9, 150, 101),
             "FD FC FB FA 14 00 64 00 00 00 08 00 00 00 01 00 64 00 00 00 02 00 64 00 00 00 04 03 02 01");
    bytes_eq("read params", b, ld2410_cmd_read_params(b), "FD FC FB FA 02 00 61 00 04 03 02 01");
    bytes_eq("read version", b, ld2410_cmd_read_version(b), "FD FC FB FA 02 00 A0 00 04 03 02 01");
    bytes_eq("restart", b, ld2410_cmd_restart(b), "FD FC FB FA 02 00 A3 00 04 03 02 01");
    uint8_t big[64] = {0};
    CHECK(ld2410_cmd(b, 0x0001, big, 21) == 0, "an over-long value must be refused");
}

static void test_decode(void)
{
    ld2410_parser_t p;
    reset(&p);
    feed_hex(&p, BASIC);
    CHECK(nrep == 1 && p.bad_frames == 0 && p.skipped == 0, "basic frame: %d reports", nrep);
    const ld2410_report_t *r = &reps[0];
    CHECK(r->type == LD2410_TYPE_BASIC && r->target == 2 && r->still_cm == 72 && r->still_energy == 100 &&
              r->detect_cm == 72 && r->move_cm == 0 && r->move_gates == 0, "basic frame fields");

    reset(&p);
    feed_hex(&p, ENG);
    r = &reps[0];
    CHECK(nrep == 1, "engineering frame: %d reports", nrep);
    CHECK(r->type == LD2410_TYPE_ENGINEERING && r->target == 3 && r->move_cm == 80 && r->move_energy == 60 &&
              r->still_cm == 75 && r->still_energy == 90 && r->detect_cm == 75, "engineering target fields");
    static const uint8_t mg[9] = {10, 60, 20, 5, 3, 2, 1, 1, 0}, sg[9] = {0, 0, 90, 40, 15, 10, 8, 6, 5};
    CHECK(r->move_gates == 9 && r->still_gates == 9 && !memcmp(r->move_gate, mg, 9) && !memcmp(r->still_gate, sg, 9),
          "engineering gate energies");
    CHECK(r->has_aux && r->light == 100 && r->out_pin == 1, "light / OUT pin");

    uint8_t b[64];   /* the encoder must reproduce the hand-assembled frames byte for byte */
    bytes_eq("encode engineering", b, ld2410_encode_report(r, b), ENG);
    ld2410_report_t basic = {.type = LD2410_TYPE_BASIC, .target = 2, .still_cm = 72, .still_energy = 100, .detect_cm = 72};
    bytes_eq("encode basic", b, ld2410_encode_report(&basic, b), BASIC);

    reset(&p);
    feed_hex(&p, ACK_ENABLE);
    feed_hex(&p, ACK_PARAMS);
    feed_hex(&p, ACK_VERSION);
    CHECK(nack == 3 && nrep == 0, "3 ACKs: got %d", nack);
    CHECK(acks[0].cmd == LD2410_CMD_ENABLE_CONFIG && acks[0].status == 0 && acks[0].len == 4 && acks[0].data[2] == 0x40,
          "enable-config ACK: protocol 1, buffer 0x40");
    ld2410_params_t pr;
    CHECK(ld2410_decode_params(&acks[1], &pr), "decode params");
    static const uint8_t dm[9] = {50, 50, 40, 30, 20, 15, 15, 15, 15}, ds[9] = {0, 0, 40, 40, 30, 30, 20, 20, 20};
    CHECK(pr.max_gate == 8 && pr.max_move_gate == 8 && pr.max_still_gate == 8 && !memcmp(pr.move_sens, dm, 9) &&
              !memcmp(pr.still_sens, ds, 9) && pr.idle_s == 5, "factory parameters");
    char ver[24];
    CHECK(ld2410_decode_version(&acks[2], ver, sizeof ver) && !strcmp(ver, "V1.07.22091516"), "version %s", ver);
    CHECK(!ld2410_decode_params(&acks[2], &pr) && !ld2410_decode_version(&acks[1], ver, sizeof ver),
          "decoders refuse the wrong ACK");
}

static void test_resync(void)
{
    ld2410_parser_t p;
    char hex[1024];

    reset(&p);   /* garbage around and between frames, whole stream in one call */
    snprintf(hex, sizeof hex, "00 13 F4 F3 FF %s 55 AA F8 F7 F6 F5 FD FC %s %s 01 02", BASIC, ENG, ACK_ENABLE);
    feed_hex(&p, hex);
    CHECK(nrep == 2 && nack == 1, "garbage between frames: %d reports, %d acks", nrep, nack);

    reset(&p);   /* the same stream, one byte at a time */
    uint8_t b[512];
    size_t n = unhex(hex, b);
    for (size_t i = 0; i < n; i++) ld2410_feed(&p, b + i, 1);
    CHECK(nrep == 2 && nack == 1 && reps[1].target == 3, "byte by byte: %d reports, %d acks", nrep, nack);

    reset(&p);   /* a truncated frame, then a whole one that starts inside its claimed length */
    n = unhex(ENG, b);
    ld2410_feed(&p, b, 20);
    feed_hex(&p, BASIC);
    feed_hex(&p, BASIC);
    CHECK(nrep == 2 && reps[0].type == LD2410_TYPE_BASIC, "after a truncated frame: %d reports", nrep);

    reset(&p);   /* a corrupted tail: that frame is dropped, the next one is kept */
    n = unhex(ENG, b);
    b[n - 1] ^= 0xFF;
    ld2410_feed(&p, b, n);
    feed_hex(&p, ENG);
    CHECK(nrep == 1 && p.bad_frames >= 1, "bad tail: %d reports, %u bad", nrep, (unsigned)p.bad_frames);

    reset(&p);   /* corrupted contents behind a good header and tail */
    const char *bad[] = {
        "F4 F3 F2 F1 0D 00 03 AA 02 00 00 00 48 00 64 48 00 55 00 F8 F7 F6 F5",   /* unknown type */
        "F4 F3 F2 F1 0D 00 02 AB 02 00 00 00 48 00 64 48 00 55 00 F8 F7 F6 F5",   /* no AA head */
        "F4 F3 F2 F1 0D 00 02 AA 02 00 00 00 48 00 64 48 00 54 00 F8 F7 F6 F5",   /* no 55 tail */
        "F4 F3 F2 F1 0D 00 02 AA 07 00 00 00 48 00 64 48 00 55 00 F8 F7 F6 F5",   /* target state 7 */
        "F4 F3 F2 F1 0E 00 02 AA 02 00 00 00 48 00 64 48 00 00 55 00 F8 F7 F6 F5", /* basic, wrong length */
        "F4 F3 F2 F1 FF 00 01 AA",                                                 /* impossible length */
        "FD FC FB FA 02 00 FF 00 04 03 02 01",                                     /* our own command, echoed */
    };
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) feed_hex(&p, bad[i]);
    feed_hex(&p, BASIC);
    CHECK(nrep == 1 && nack == 0 && p.bad_frames >= 7, "corrupt contents rejected: %d reports, %d acks, %u bad", nrep,
          nack, (unsigned)p.bad_frames);
    CHECK(p.n == 0, "buffer empty after a whole frame: %u", p.n);
}

/* ---------------------------------------------------------------- fuzz */
static uint32_t rng = 12345;
static uint32_t rnd(void)
{
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return rng;
}

static size_t garbage(uint8_t *g)
{
    static const uint8_t frags[][6] = {{0xF4, 0xF3, 0xF2, 0xF1, 0x23, 0x00}, {0xF4, 0xF3, 0xF2, 0, 0, 0},
                                       {0xFD, 0xFC, 0xFB, 0xFA, 0x08, 0x00}, {0xF8, 0xF7, 0xF6, 0xF5, 0, 0},
                                       {0x04, 0x03, 0x02, 0x01, 0, 0},       {0xAA, 0x55, 0x00, 0xF4, 0xF3, 0}};
    size_t n = 0, parts = rnd() % 4;
    for (size_t i = 0; i < parts; i++) {
        if (rnd() % 2) {
            const uint8_t *f = frags[rnd() % 6];
            size_t k = 2 + rnd() % 5;
            memcpy(g + n, f, k);
            n += k;
        } else {
            for (size_t k = rnd() % 8; k > 0; k--) g[n++] = (uint8_t)rnd();
        }
    }
    return n;
}

static void test_fuzz(void)
{
    static uint8_t stream[2000 * 80];
    static ld2410_report_t sent[2000];
    size_t len = 0;
    const int N = 2000;
    for (int i = 0; i < N; i++) {
        ld2410_report_t *r = &sent[i];
        memset(r, 0, sizeof *r);
        r->type = rnd() % 3 ? LD2410_TYPE_ENGINEERING : LD2410_TYPE_BASIC;
        r->target = rnd() % 4;
        r->move_cm = rnd() % 901, r->still_cm = rnd() % 901, r->detect_cm = rnd() % 901;
        r->move_energy = rnd() % 101, r->still_energy = rnd() % 101;
        if (r->type == LD2410_TYPE_ENGINEERING) {
            r->move_gates = rnd() % 5 ? 9 : 1 + rnd() % 9;
            r->still_gates = rnd() % 5 ? 9 : 1 + rnd() % 9;
            for (int g = 0; g < 9; g++) r->move_gate[g] = rnd() % 101, r->still_gate[g] = rnd() % 101;
            r->has_aux = rnd() % 4 != 0;
            if (r->has_aux) r->light = (uint8_t)rnd(), r->out_pin = rnd() % 2;
        }
        len += garbage(stream + len);
        len += ld2410_encode_report(r, stream + len);
    }
    len += garbage(stream + len);
    ld2410_parser_t p;
    reset(&p);
    for (size_t i = 0; i < len;) {
        size_t k = 1 + rnd() % 64;
        if (k > len - i) k = len - i;
        ld2410_feed(&p, stream + i, k);
        i += k;
    }
    int match = 0;
    for (int i = 0; i < N && i < nrep; i++) match += same_report(&reps[i], &sent[i]);
    printf("fuzz: %d frames in %zu bytes with garbage, %d received, %d identical, %u candidates rejected, "
           "%u bytes skipped\n", N, len, nrep, match, (unsigned)p.bad_frames, (unsigned)p.skipped);
    CHECK(nrep == N && match == N, "fuzz: %d of %d frames recovered intact", match, N);
}

int main(void)
{
    test_builders();
    test_decode();
    test_resync();
    test_fuzz();
    printf("%s: %d checks, %d failures\n", fails ? "FAILED" : "ALL OK", checks, fails);
    return fails != 0;
}
#endif
