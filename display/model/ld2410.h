/* HLK-LD2410B 24 GHz radar, UART protocol (256000 baud 8N1 by default): a streaming frame parser
 * and command builders. Pure C, no I/O and no allocation. Feed it the bytes the UART delivers,
 * in any chunking; it resynchronises on garbage, truncated and corrupted frames, and it hands
 * every good frame to a callback. Send a builder's bytes to the UART and wait for the matching
 * ACK (on_ack) before sending the next command: the module handles one command at a time, and
 * only between "enable config" and "end config".
 *
 *  report   F4 F3 F2 F1 | len (2, LE) | type (01 engineering, 02 basic) AA | target data | 55 00 | F8 F7 F6 F5
 *  command  FD FC FB FA | len (2, LE) | command word (2, LE) | value ...                  | 04 03 02 01
 *  ACK      same framing; the word is the command's | 0x0100, then a 2-byte status (0 = OK), then data */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define LD2410_GATES     9       /* gates 0..8, 0.75 m each at the default resolution */
#define LD2410_MAX_FRAME 64      /* longest frame accepted (engineering report 45, read-params ACK 38) */
#define LD2410_CMD_MAX   32      /* buffer size for a builder (the longest command is 30 bytes) */
#define LD2410_ALL_GATES 0xFFFF  /* gate for ld2410_cmd_gate_sensitivity(): every gate at once */

enum { LD2410_TYPE_ENGINEERING = 0x01, LD2410_TYPE_BASIC = 0x02 };

enum {  /* command words */
    LD2410_CMD_SET_MAX_GATE = 0x0060,     /* max moving gate, max still gate, "no one" hold time */
    LD2410_CMD_READ_PARAMS = 0x0061,
    LD2410_CMD_ENGINEERING_ON = 0x0062,   /* reports then carry per-gate energies */
    LD2410_CMD_ENGINEERING_OFF = 0x0063,
    LD2410_CMD_SET_SENSITIVITY = 0x0064,  /* per-gate moving / still thresholds */
    LD2410_CMD_READ_VERSION = 0x00A0,
    LD2410_CMD_FACTORY_RESET = 0x00A2,
    LD2410_CMD_RESTART = 0x00A3,
    LD2410_CMD_END_CONFIG = 0x00FE,
    LD2410_CMD_ENABLE_CONFIG = 0x00FF,
};

typedef struct {
    uint8_t type;                          /* LD2410_TYPE_* */
    uint8_t target;                        /* bits: 1 moving, 2 still (0 none, 3 both) */
    uint16_t move_cm, still_cm, detect_cm;
    uint8_t move_energy, still_energy;     /* 0..100 */
    /* engineering mode only: */
    uint8_t move_gates, still_gates;       /* gates reported (N + 1, M + 1), normally 9 */
    uint8_t move_gate[LD2410_GATES], still_gate[LD2410_GATES];
    bool has_aux;                          /* LD2410B/C extra bytes present: */
    uint8_t light;                         /*   light sensor value 0..255 */
    uint8_t out_pin;                       /*   OUT pin state 0 / 1 */
} ld2410_report_t;

typedef struct {
    uint16_t cmd;                          /* the command word this answers */
    uint16_t status;                       /* 0 = success */
    uint8_t len;                           /* bytes in data[] */
    uint8_t data[LD2410_MAX_FRAME];        /* what follows the status */
} ld2410_ack_t;

typedef struct {
    uint8_t max_gate;                      /* the module's last gate N (8) */
    uint8_t max_move_gate, max_still_gate; /* configured range */
    uint8_t move_sens[LD2410_GATES];       /* "sensitivity" = energy threshold, higher = less sensitive */
    uint8_t still_sens[LD2410_GATES];
    uint16_t idle_s;                       /* "no one" hold time after the target leaves, s */
} ld2410_params_t;

typedef void (*ld2410_report_cb)(void *user, const ld2410_report_t *r);
typedef void (*ld2410_ack_cb)(void *user, const ld2410_ack_t *a);

typedef struct {
    ld2410_report_cb on_report;            /* either may be NULL */
    ld2410_ack_cb on_ack;
    void *user;
    uint32_t reports, acks;                /* frames delivered */
    uint32_t bad_frames;                   /* candidates rejected: length, tail or content */
    uint32_t skipped;                      /* bytes thrown away while resynchronising */
    uint8_t n;                             /* bytes buffered */
    uint8_t buf[LD2410_MAX_FRAME];
} ld2410_parser_t;

void ld2410_parser_init(ld2410_parser_t *p, ld2410_report_cb on_report, ld2410_ack_cb on_ack, void *user);
void ld2410_feed(ld2410_parser_t *p, const uint8_t *data, size_t len);

/* command builders: write one whole frame into out (at least LD2410_CMD_MAX bytes), return its
 * length; out-of-range arguments are clamped to what the module accepts */
size_t ld2410_cmd(uint8_t *out, uint16_t cmd, const uint8_t *value, size_t value_len);  /* 0 if too long */
size_t ld2410_cmd_enable_config(uint8_t *out);
size_t ld2410_cmd_end_config(uint8_t *out);
size_t ld2410_cmd_engineering(uint8_t *out, bool on);
size_t ld2410_cmd_max_gate(uint8_t *out, uint8_t move_gate, uint8_t still_gate, uint16_t idle_s);  /* gates 2..8 */
size_t ld2410_cmd_gate_sensitivity(uint8_t *out, uint16_t gate, uint8_t move, uint8_t still);     /* 0..100 */
size_t ld2410_cmd_read_params(uint8_t *out);
size_t ld2410_cmd_read_version(uint8_t *out);
size_t ld2410_cmd_restart(uint8_t *out);

/* decoders for ACK payloads */
bool ld2410_decode_params(const ld2410_ack_t *a, ld2410_params_t *out);
bool ld2410_decode_version(const ld2410_ack_t *a, char *out, size_t n);  /* e.g. "V1.07.22091516" */

/* report encoder (tests and the simulator's loop-back through the parser); returns the frame length */
size_t ld2410_encode_report(const ld2410_report_t *r, uint8_t *out);
