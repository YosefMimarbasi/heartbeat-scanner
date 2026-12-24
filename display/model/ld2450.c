/* HLK-LD2450 UART protocol: streaming parser and command builders. See ld2450.h. */
#include "ld2450.h"

#include <stdio.h>
#include <string.h>

static const uint8_t HDR_REPORT[4] = {0xAA, 0xFF, 0x03, 0x00}, TAIL_REPORT[2] = {0x55, 0xCC};
static const uint8_t HDR_ACK[4] = {0xFD, 0xFC, 0xFB, 0xFA}, TAIL_ACK[4] = {0x04, 0x03, 0x02, 0x01};

static uint16_t rd16(const uint8_t *b) { return (uint16_t)(b[0] | b[1] << 8); }

static void wr16(uint8_t *b, uint16_t v)
{
    b[0] = (uint8_t)v;
    b[1] = (uint8_t)(v >> 8);
}

int16_t ld2450_decode_value(uint8_t lo, uint8_t hi)
{
    int16_t mag = (int16_t)(((hi & 0x7F) << 8) | lo);
    return (hi & 0x80) ? mag : (int16_t)-mag;
}

static void encode_value(uint8_t *b, int v)
{
    if (v > 0x7FFF) v = 0x7FFF;
    if (v < -0x7FFF) v = -0x7FFF;
    wr16(b, v >= 0 ? (uint16_t)(0x8000 | v) : (uint16_t)-v);
}

/* ---------------------------------------------------------------- frame contents */

static bool decode_report(const uint8_t *b, ld2450_report_t *r)
{
    memset(r, 0, sizeof(*r));
    for (int i = 0; i < LD2450_TARGETS; i++) {
        const uint8_t *s = b + 4 + 8 * i;
        ld2450_target_t *t = &r->t[i];
        bool any = false;
        for (int k = 0; k < 8; k++) any |= s[k] != 0;
        if (!any) continue;
        t->present = true;
        t->x_mm = ld2450_decode_value(s[0], s[1]);
        t->y_mm = ld2450_decode_value(s[2], s[3]);
        t->speed_cms = ld2450_decode_value(s[4], s[5]);
        t->resolution_mm = rd16(s + 6);
        if (t->y_mm <= 0 || t->y_mm > LD2450_LIMIT_MM || t->x_mm < -LD2450_LIMIT_MM || t->x_mm > LD2450_LIMIT_MM ||
            t->speed_cms < -LD2450_LIMIT_CMS || t->speed_cms > LD2450_LIMIT_CMS)
            return false;   /* no checksum in this frame: impossible values mean corruption */
    }
    return true;
}

static bool decode_ack(const uint8_t *d, uint16_t len, ld2450_ack_t *a)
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

void ld2450_parser_init(ld2450_parser_t *p, ld2450_report_cb on_report, ld2450_ack_cb on_ack, void *user)
{
    memset(p, 0, sizeof(*p));
    p->on_report = on_report;
    p->on_ack = on_ack;
    p->user = user;
}

static void drop(ld2450_parser_t *p, uint8_t k)
{
    memmove(p->buf, p->buf + k, p->n - k);
    p->n = (uint8_t)(p->n - k);
}

static void reject(ld2450_parser_t *p)
{
    p->bad_frames++;
    p->skipped++;
    drop(p, 1);
}

static bool header_prefix(const uint8_t *b, uint8_t n)
{
    size_t m = n < 4 ? n : 4;
    return memcmp(b, HDR_REPORT, m) == 0 || memcmp(b, HDR_ACK, m) == 0;
}

/* Consume every complete frame at the front of the buffer. A rejected candidate gives up only its
 * first byte, so a real frame that starts inside a false or truncated one is still found. */
static void scan(ld2450_parser_t *p)
{
    while (p->n > 0) {
        if (!header_prefix(p->buf, p->n)) {
            p->skipped++;
            drop(p, 1);
            continue;
        }
        if (p->n < 4) return;
        if (p->buf[0] == HDR_REPORT[0]) {
            if (p->n < LD2450_REPORT_LEN) return;
            ld2450_report_t r;
            if (memcmp(p->buf + 28, TAIL_REPORT, 2) != 0 || !decode_report(p->buf, &r)) {
                reject(p);
                continue;
            }
            drop(p, LD2450_REPORT_LEN);   /* before the callback, so it may feed more bytes */
            p->reports++;
            if (p->on_report) p->on_report(p->user, &r);
            continue;
        }
        if (p->n < 6) return;
        uint16_t len = rd16(p->buf + 4);
        if (len < 4 || len > LD2450_MAX_FRAME - 10) {
            reject(p);
            continue;
        }
        uint8_t total = (uint8_t)(len + 10);
        if (p->n < total) return;
        ld2450_ack_t a;
        if (memcmp(p->buf + 6 + len, TAIL_ACK, 4) != 0 || !decode_ack(p->buf + 6, len, &a)) {
            reject(p);
            continue;
        }
        drop(p, total);
        p->acks++;
        if (p->on_ack) p->on_ack(p->user, &a);
    }
}

void ld2450_feed(ld2450_parser_t *p, const uint8_t *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        p->buf[p->n++] = data[i];   /* scan() always leaves fewer than LD2450_MAX_FRAME bytes */
        scan(p);
    }
}

/* ---------------------------------------------------------------- command builders */

size_t ld2450_cmd(uint8_t *out, uint16_t cmd, const uint8_t *value, size_t value_len)
{
    if (value_len > LD2450_CMD_MAX - 12) return 0;
    memcpy(out, HDR_ACK, 4);
    wr16(out + 4, (uint16_t)(2 + value_len));
    wr16(out + 6, cmd);
    if (value_len) memcpy(out + 8, value, value_len);
    memcpy(out + 8 + value_len, TAIL_ACK, 4);
    return 12 + value_len;
}

size_t ld2450_cmd_enable_config(uint8_t *out)
{
    static const uint8_t v[2] = {0x01, 0x00};
    return ld2450_cmd(out, LD2450_CMD_ENABLE_CONFIG, v, 2);
}

size_t ld2450_cmd_end_config(uint8_t *out) { return ld2450_cmd(out, LD2450_CMD_END_CONFIG, NULL, 0); }

size_t ld2450_cmd_tracking(uint8_t *out, bool multi)
{
    return ld2450_cmd(out, multi ? LD2450_CMD_MULTI_TARGET : LD2450_CMD_SINGLE_TARGET, NULL, 0);
}

size_t ld2450_cmd_query_tracking(uint8_t *out) { return ld2450_cmd(out, LD2450_CMD_QUERY_TRACKING, NULL, 0); }

size_t ld2450_cmd_read_version(uint8_t *out) { return ld2450_cmd(out, LD2450_CMD_READ_VERSION, NULL, 0); }

size_t ld2450_cmd_factory_reset(uint8_t *out) { return ld2450_cmd(out, LD2450_CMD_FACTORY_RESET, NULL, 0); }

size_t ld2450_cmd_restart(uint8_t *out) { return ld2450_cmd(out, LD2450_CMD_RESTART, NULL, 0); }

int ld2450_decode_tracking(const ld2450_ack_t *a)
{
    if (a->cmd != LD2450_CMD_QUERY_TRACKING || a->status != 0 || a->len < 2) return 0;
    uint16_t m = rd16(a->data);
    return m == 1 || m == 2 ? m : 0;
}

bool ld2450_decode_version(const ld2450_ack_t *a, char *out, size_t n)
{
    if (a->cmd != LD2450_CMD_READ_VERSION || a->status != 0 || a->len < 8 || n == 0) return false;
    unsigned major = rd16(a->data + 2);
    unsigned long minor = (unsigned long)rd16(a->data + 4) | (unsigned long)rd16(a->data + 6) << 16;
    snprintf(out, n, "V%X.%02X.%08lX", major >> 8, major & 0xFF, minor);
    return true;
}

/* ---------------------------------------------------------------- report encoder */

size_t ld2450_encode_report(const ld2450_report_t *r, uint8_t *out)
{
    memcpy(out, HDR_REPORT, 4);
    memset(out + 4, 0, 8 * LD2450_TARGETS);
    for (int i = 0; i < LD2450_TARGETS; i++) {
        const ld2450_target_t *t = &r->t[i];
        uint8_t *s = out + 4 + 8 * i;
        if (!t->present) continue;
        encode_value(s, t->x_mm);
        encode_value(s + 2, t->y_mm);
        encode_value(s + 4, t->speed_cms);
        wr16(s + 6, t->resolution_mm);
    }
    memcpy(out + 28, TAIL_REPORT, 2);
    return LD2450_REPORT_LEN;
}
