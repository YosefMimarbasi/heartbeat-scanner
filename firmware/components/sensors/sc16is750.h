/* SC16IS750 I2C-to-UART bridge driver (NXP SC16IS740/750/760 datasheet; SparkFun BOB-09981).
 * Uses the new ESP-IDF 5.x driver/i2c_master.h API on a bus shared with other devices.
 * Channel A only (the 750 has one UART). No IRQ pin: the caller polls rx_level(). */
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "driver/i2c_master.h"

#define SC16IS750_ADDR_FIRST   0x48     /* 7-bit; A1/A0 each = VDD/GND/SCL/SDA gives 16 addresses, datasheet
                                           Table 32: 0x90..0xAE (8-bit) = 0x48..0x57 (7-bit) */
#define SC16IS750_ADDR_LAST    0x57
#define SC16IS750_ADDR_DEFAULT 0x4D     /* SparkFun BOB-09981 factory jumpers (A0 = A1 = GND) */
#define SC16IS750_XTAL_HZ      14745600UL
#define SC16IS750_FIFO_SIZE    64

typedef struct {
    i2c_master_bus_handle_t bus;
    i2c_master_dev_handle_t dev;
    uint8_t                 addr;
    bool                    ready;
} sc16is750_t;

/* Scan 0x48..0x4F with an address-only probe; returns the first that ACKs, or 0 if none. */
uint8_t   sc16is750_scan(i2c_master_bus_handle_t bus);

/* Attach to addr, verify the chip with a scratch-register test, reset it, program baud + 8N1,
 * enable and flush both FIFOs. On failure the device handle is released. */
esp_err_t sc16is750_init(sc16is750_t *s, i2c_master_bus_handle_t bus, uint8_t addr, uint32_t baud);
void      sc16is750_deinit(sc16is750_t *s);

/* Liveness check: write pattern to the scratchpad and read it back; ESP_ERR_NOT_FOUND on mismatch. */
esp_err_t sc16is750_check(sc16is750_t *s, uint8_t pattern);
/* Bytes waiting in the RX FIFO (0..64). */
esp_err_t sc16is750_rx_level(sc16is750_t *s, uint8_t *level);
/* Burst-read up to max (<= 64) bytes from the RX FIFO in one transaction; *got = bytes read. */
esp_err_t sc16is750_read(sc16is750_t *s, uint8_t *buf, size_t max, size_t *got);
/* Send bytes (e.g. an LD2410B command frame); waits for TX FIFO space, up to timeout_ms. */
esp_err_t sc16is750_write(sc16is750_t *s, const uint8_t *data, size_t len, uint32_t timeout_ms);
