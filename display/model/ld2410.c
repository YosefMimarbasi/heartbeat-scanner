/* HLK-LD2410B UART protocol: streaming parser and command builders. See ld2410.h. */
#include "ld2410.h"

#include <stdio.h>
#include <string.h>

static const uint8_t HDR_REPORT[4] = {0xF4, 0xF3, 0xF2, 0xF1}, TAIL_REPORT[4] = {0xF8, 0xF7, 0xF6, 0xF5};
static const uint8_t HDR_ACK[4] = {0xFD, 0xFC, 0xFB, 0xFA}, TAIL_ACK[4] = {0x04, 0x03, 0x02, 0x01};

#define REPORT_HEAD 0xAA
#define REPORT_TAIL 0x55
#define BASIC_LEN   13   /* type, AA, 9 bytes of target data, 55, check */
#define MAX_DATA    (LD2410_MAX_FRAME - 10)

static uint16_t rd16(const uint8_t *b) { return (uint16_t)(b[0] | b[1] << 8); }

static void wr16(uint8_t *b, uint16_t v)
{
    b[0] = (uint8_t)v;
    b[1] = (uint8_t)(v >> 8);
}

static void wr32(uint8_t *b, uint32_t v)
{
    for (int i = 0; i < 4; i++) b[i] = (uint8_t)(v >> (8 * i));
}

/* ---------------------------------------------------------------- frame contents */

static bool decode_report(const uint8_t *d, uint16_t len, ld2410_report_t *r)
{
    memset(r, 0, sizeof(*r));
    if (len < BASIC_LEN || d[1] != REPORT_HEAD || d[len - 2] != REPORT_TAIL || d[2] > 3) return false;
    r->type = d[0];
    r->target = d[2];
    r->move_cm = rd16(d + 3);
    r->move_energy = d[5];
    r->still_cm = rd16(d + 6);
    r->still_energy = d[8];
    r->detect_cm = rd16(d + 9);
    if (r->type == LD2410_TYPE_BASIC) return len == BASIC_LEN;
    if (r->type != LD2410_TYPE_ENGINEERING || len < BASIC_LEN + 4) return false;
    uint8_t nm = d[11], ns = d[12];   /* last moving / still gate */
    if (nm >= LD2410_GATES || ns >= LD2410_GATES) return false;
    int gates_end = 13 + (nm + 1) + (ns + 1), aux = (len - 2) - gates_end;
    if (aux < 0) return false;
    r->move_gates = (uint8_t)(nm + 1);
    r->still_gates = (uint8_t)(ns + 1);
    memcpy(r->move_gate, d + 13, r->move_gates);
    memcpy(r->still_gate, d + 13 + r->move_gates, r->still_gates);
    if (aux >= 2) {
        r->has_aux = true;
        r->light = d[gates_end];
        r->out_pin = d[gates_end + 1];
    }
    return true;
}

static bool decode_ack(const uint8_t *d, uint16_t len, ld2410_ack_t *a)
{
    uint16_t w = rd16(d);
    if ((w & 0xFF00) != 0x0100) return false;   /* not an ACK (e.g. our own command looped back) */
    a->cmd = w & 0x00FF;
    a->status = rd16(d + 2);
    a->len = (uint8_t)(len - 4);
    memcpy(a->data, d + 4, a->len);
    return true;
}

/* ---------------------------------------------------------------- streaming parser */

void ld2410_parser_init(ld2410_parser_t *p, ld2410_report_cb on_report, ld2410_ack_cb on_ack, void *user)
{
    memset(p, 0, sizeof(*p));
    p->on_report = on_report;
    p->on_ack = on_ack;
    p->user = user;
}

static void drop(ld2410_parser_t *p, uint8_t k)
{
    memmove(p->buf, p->buf + k, p->n - k);
    p->n = (uint8_t)(p->n - k);
}

/* the buffer starts with a whole or partial header of either kind */
static bool header_prefix(const uint8_t *b, uint8_t n)
{
    size_t m = n < 4 ? n : 4;
    return memcmp(b, HDR_REPORT, m) == 0 || memcmp(b, HDR_ACK, m) == 0;
}

/* Consume every complete frame at the front of the buffer. A rejected candidate gives up only its
 * first byte, so a real frame that starts inside a false or truncated one is still found. */
static void scan(ld2410_parser_t *p)
{
    while (p->n > 0) {
        if (!header_prefix(p->buf, p->n)) {
            p->skipped++;
            drop(p, 1);
            continue;
        }
        if (p->n < 6) return;
        bool rep = p->buf[0] == HDR_REPORT[0];
        uint16_t len = rd16(p->buf + 4);
        if (len < (rep ? BASIC_LEN : 4) || len > MAX_DATA) {
            p->bad_frames++;
            p->skipped++;
            drop(p, 1);
            continue;
        }
        uint8_t total = (uint8_t)(len + 10);
        if (p->n < total) return;   /* wait for the rest */
        ld2410_report_t r;
        ld2410_ack_t a;
        bool ok = memcmp(p->buf + 6 + len, rep ? TAIL_REPORT : TAIL_ACK, 4) == 0 &&
                  (rep ? decode_report(p->buf + 6, len, &r) : decode_ack(p->buf + 6, len, &a));
        if (!ok) {
            p->bad_frames++;
            p->skipped++;
            drop(p, 1);
            continue;
        }
        drop(p, total);   /* before the callback, so a callback may feed more bytes */
        if (rep) {
            p->reports++;
            if (p->on_report) p->on_report(p->user, &r);
        } else {
            p->acks++;
            if (p->on_ack) p->on_ack(p->user, &a);
        }
    }
}

void ld2410_feed(ld2410_parser_t *p, const uint8_t *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        p->buf[p->n++] = data[i];   /* scan() leaves fewer than LD2410_MAX_FRAME bytes */
        scan(p);
    }
}

/* ---------------------------------------------------------------- command builders */

size_t ld2410_cmd(uint8_t *out, uint16_t cmd, const uint8_t *value, size_t value_len)
{
    if (value_len > LD2410_CMD_MAX - 12) return 0;
    memcpy(out, HDR_ACK, 4);
    wr16(out + 4, (uint16_t)(2 + value_len));
    wr16(out + 6, cmd);
    if (value_len) memcpy(out + 8, value, value_len);
    memcpy(out + 8 + value_len, TAIL_ACK, 4);
    return 12 + value_len;
}

size_t ld2410_cmd_enable_config(uint8_t *out)
{
    static const uint8_t v[2] = {0x01, 0x00};
    return ld2410_cmd(out, LD2410_CMD_ENABLE_CONFIG, v, 2);
}

size_t ld2410_cmd_end_config(uint8_t *out) { return ld2410_cmd(out, LD2410_CMD_END_CONFIG, NULL, 0); }

size_t ld2410_cmd_engineering(uint8_t *out, bool on)
{
    return ld2410_cmd(out, on ? LD2410_CMD_ENGINEERING_ON : LD2410_CMD_ENGINEERING_OFF, NULL, 0);
}

static uint8_t clamp_u8(unsigned v, unsigned lo, unsigned hi) { return (uint8_t)(v < lo ? lo : (v > hi ? hi : v)); }

size_t ld2410_cmd_max_gate(uint8_t *out, uint8_t move_gate, uint8_t still_gate, uint16_t idle_s)
{
    uint8_t v[18];
    wr16(v, 0x0000);
    wr32(v + 2, clamp_u8(move_gate, 2, LD2410_GATES - 1));
    wr16(v + 6, 0x0001);
    wr32(v + 8, clamp_u8(still_gate, 2, LD2410_GATES - 1));
    wr16(v + 12, 0x0002);
    wr32(v + 14, idle_s);
    return ld2410_cmd(out, LD2410_CMD_SET_MAX_GATE, v, sizeof v);
}

size_t ld2410_cmd_gate_sensitivity(uint8_t *out, uint16_t gate, uint8_t move, uint8_t still)
{
    uint8_t v[18];
    wr16(v, 0x0000);
    wr32(v + 2, gate == LD2410_ALL_GATES ? 0xFFFFu : clamp_u8(gate, 0, LD2410_GATES - 1));
    wr16(v + 6, 0x0001);
    wr32(v + 8, clamp_u8(move, 0, 100));
    wr16(v + 12, 0x0002);
    wr32(v + 14, clamp_u8(still, 0, 100));
    return ld2410_cmd(out, LD2410_CMD_SET_SENSITIVITY, v, sizeof v);
}

size_t ld2410_cmd_read_params(uint8_t *out) { return ld2410_cmd(out, LD2410_CMD_READ_PARAMS, NULL, 0); }

size_t ld2410_cmd_read_version(uint8_t *out) { return ld2410_cmd(out, LD2410_CMD_READ_VERSION, NULL, 0); }

size_t ld2410_cmd_restart(uint8_t *out) { return ld2410_cmd(out, LD2410_CMD_RESTART, NULL, 0); }

/* ---------------------------------------------------------------- ACK payloads */

bool ld2410_decode_params(const ld2410_ack_t *a, ld2410_params_t *out)
{
    if (a->cmd != LD2410_CMD_READ_PARAMS || a->status != 0 || a->len < 4 || a->data[0] != REPORT_HEAD) return false;
    uint8_t n = a->data[1];
    if (n >= LD2410_GATES || a->len < 4 + 2 * (n + 1) + 2) return false;
    memset(out, 0, sizeof(*out));
    out->max_gate = n;
    out->max_move_gate = a->data[2];
    out->max_still_gate = a->data[3];
    memcpy(out->move_sens, a->data + 4, n + 1);
    memcpy(out->still_sens, a->data + 5 + n, n + 1);
    out->idle_s = rd16(a->data + 6 + 2 * n);
    return true;
}

bool ld2410_decode_version(const ld2410_ack_t *a, char *out, size_t n)
{
    if (a->cmd != LD2410_CMD_READ_VERSION || a->status != 0 || a->len < 8 || n == 0) return false;
    unsigned major = rd16(a->data + 2);
    unsigned long minor = (unsigned long)rd16(a->data + 4) | (unsigned long)rd16(a->data + 6) << 16;
    snprintf(out, n, "V%X.%02X.%08lX", major >> 8, major & 0xFF, minor);
    return true;
}

/* ---------------------------------------------------------------- report encoder */

size_t ld2410_encode_report(const ld2410_report_t *r, uint8_t *out)
{
    bool eng = r->type == LD2410_TYPE_ENGINEERING;
    uint8_t gm = eng ? clamp_u8(r->move_gates ? r->move_gates : LD2410_GATES, 1, LD2410_GATES) : 0;
    uint8_t gs = eng ? clamp_u8(r->still_gates ? r->still_gates : LD2410_GATES, 1, LD2410_GATES) : 0;
    uint16_t len = eng ? (uint16_t)(BASIC_LEN + 2 + gm + gs + (r->has_aux ? 2 : 0)) : BASIC_LEN;
    uint8_t *d = out + 6;
    memcpy(out, HDR_REPORT, 4);
    wr16(out + 4, len);
    d[0] = eng ? LD2410_TYPE_ENGINEERING : LD2410_TYPE_BASIC;
    d[1] = REPORT_HEAD;
    d[2] = r->target & 3;
    wr16(d + 3, r->move_cm);
    d[5] = r->move_energy;
    wr16(d + 6, r->still_cm);
    d[8] = r->still_energy;
    wr16(d + 9, r->detect_cm);
    int i = 11;
    if (eng) {
        d[i++] = (uint8_t)(gm - 1);
        d[i++] = (uint8_t)(gs - 1);
        memcpy(d + i, r->move_gate, gm);
        i += gm;
        memcpy(d + i, r->still_gate, gs);
        i += gs;
        if (r->has_aux) {
            d[i++] = r->light;
            d[i++] = r->out_pin;
        }
    }
    d[i++] = REPORT_TAIL;
    d[i++] = 0x00;
    memcpy(d + i, TAIL_REPORT, 4);
    return (size_t)(6 + len + 4);
}
