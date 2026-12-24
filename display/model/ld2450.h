/* HLK-LD2450 24 GHz multi-target tracking radar, UART protocol (256000 baud 8N1): a streaming frame
 * parser and command builders. Pure C, no I/O, no allocation: feed it the UART bytes in any chunking;
 * it resynchronises on garbage and on truncated or corrupted frames.
 *
 * Report frame, from the Hi-Link "HLK-LD2450 Instruction manual" V1.00, chapter 6 (10 frames/s):
 *   AA FF 03 00 | target 1 (8) | target 2 (8) | target 3 (8) | 55 CC                         30 bytes
 *   target: X (mm), Y (mm), speed (cm/s), distance resolution (mm, unsigned), each 2 bytes LE.
 *   X, Y and speed are sign-magnitude with the top bit SET for positive values (manual example:
 *   0E 03 -> -782 mm, B1 86 -> +1713 mm, 10 00 -> -16 cm/s). A missing target is 8 zero bytes.
 *   The frame has no checksum, so values are range-checked instead.
 * Commands use Hi-Link's framing (shared with the LD2410); the command words match ESPHome's
 * LD2450 driver (the separate V1.03 protocol document was not available to check against):
 *   FD FC FB FA | len (2, LE) | command word (2, LE) | value | 04 03 02 01
 *   ACK: same framing, word = command | 0x0100, then a 2-byte status (0 = OK), then data.
 * Send "enable config" first and "end config" last, and wait for each ACK before the next command.
 * Sending anything needs ESP TX -> radar RX; receiving reports needs only radar TX -> ESP RX. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define LD2450_TARGETS    3
#define LD2450_REPORT_LEN 30
#define LD2450_MAX_FRAME  64       /* longest frame accepted (ACKs are shorter than this) */
#define LD2450_CMD_MAX    32       /* buffer size for a command builder */
#define LD2450_LIMIT_MM   9000     /* |X|, Y beyond this means a corrupted frame */
#define LD2450_LIMIT_CMS  1000     /* |speed| beyond 10 m/s means a corrupted frame */

/* The module's axes relative to radar.h (+x = right of the facing direction seen from behind the
 * sensor, + speed = moving away). The instruction manual states neither: confirm both on the real
 * module (step to its right: the dot must move right; walk away: speed > 0) and flip here. The
 * simulator encodes with the same constants, so it stays consistent either way. */
#define LD2450_X_SIGN     (+1)
#define LD2450_SPEED_SIGN (+1)

enum {  /* command words */
    LD2450_CMD_SINGLE_TARGET = 0x0080,
    LD2450_CMD_MULTI_TARGET = 0x0090,
    LD2450_CMD_QUERY_TRACKING = 0x0091,   /* ACK data: mode (2): 1 = single, 2 = multi */
    LD2450_CMD_READ_VERSION = 0x00A0,
    LD2450_CMD_FACTORY_RESET = 0x00A2,
    LD2450_CMD_RESTART = 0x00A3,
    LD2450_CMD_END_CONFIG = 0x00FE,
    LD2450_CMD_ENABLE_CONFIG = 0x00FF,
};

typedef struct {
    bool present;            /* the slot holds a target */
    int16_t x_mm, y_mm;      /* in the module's own axes (see LD2450_X_SIGN) */
    int16_t speed_cms;       /* as the module signs it */
    uint16_t resolution_mm;
} ld2450_target_t;

typedef struct {
    ld2450_target_t t[LD2450_TARGETS];
} ld2450_report_t;

typedef struct {
    uint16_t cmd;            /* the command word this answers */
    uint16_t status;         /* 0 = success */
    uint8_t len;             /* bytes in data[] */
    uint8_t data[LD2450_MAX_FRAME];
} ld2450_ack_t;

typedef void (*ld2450_report_cb)(void *user, const ld2450_report_t *r);
typedef void (*ld2450_ack_cb)(void *user, const ld2450_ack_t *a);

typedef struct {
    ld2450_report_cb on_report;   /* either may be NULL */
    ld2450_ack_cb on_ack;
    void *user;
    uint32_t reports, acks;       /* frames delivered */
    uint32_t bad_frames;          /* candidates rejected: tail, length or values */
    uint32_t skipped;             /* bytes thrown away while resynchronising */
    uint8_t n;
    uint8_t buf[LD2450_MAX_FRAME];
} ld2450_parser_t;

void ld2450_parser_init(ld2450_parser_t *p, ld2450_report_cb on_report, ld2450_ack_cb on_ack, void *user);
void ld2450_feed(ld2450_parser_t *p, const uint8_t *data, size_t len);

int16_t ld2450_decode_value(uint8_t lo, uint8_t hi);   /* sign-magnitude, top bit set = positive */

/* command builders: write one whole frame to out (>= LD2450_CMD_MAX bytes), return its length */
size_t ld2450_cmd(uint8_t *out, uint16_t cmd, const uint8_t *value, size_t value_len);   /* 0 if too long */
size_t ld2450_cmd_enable_config(uint8_t *out);
size_t ld2450_cmd_end_config(uint8_t *out);
size_t ld2450_cmd_tracking(uint8_t *out, bool multi);
size_t ld2450_cmd_query_tracking(uint8_t *out);
size_t ld2450_cmd_read_version(uint8_t *out);
size_t ld2450_cmd_factory_reset(uint8_t *out);
size_t ld2450_cmd_restart(uint8_t *out);

int ld2450_decode_tracking(const ld2450_ack_t *a);                      /* 1 single, 2 multi, 0 = not that ACK */
bool ld2450_decode_version(const ld2450_ack_t *a, char *out, size_t n);   /* e.g. "V1.02.22062416" */

/* report encoder (tests and the simulator); writes LD2450_REPORT_LEN bytes */
size_t ld2450_encode_report(const ld2450_report_t *r, uint8_t *out);
