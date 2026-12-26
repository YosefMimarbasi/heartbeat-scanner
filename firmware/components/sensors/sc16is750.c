#include "sc16is750.h"
#include <string.h>
#include <stdbool.h>
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

/* Register map (datasheet table "Register map"). The I2C sub-address byte is
 * [7]=0 (unused on I2C), [6:3]=register, [2:1]=channel (00 = UART A), [0]=0  =>  reg << 3. */
#define REG_RHR       0x00   /* read  */
#define REG_THR       0x00   /* write */
#define REG_IER       0x01
#define REG_FCR       0x02   /* write */
#define REG_LCR       0x03
#define REG_MCR       0x04
#define REG_LSR       0x05
#define REG_SPR       0x07   /* scratchpad */
#define REG_TXLVL     0x08
#define REG_RXLVL     0x09
#define REG_IOCONTROL 0x0E
#define REG_EFCR      0x0F
/* Only while LCR[7] = 1 (divisor latch access): */
#define REG_DLL       0x00
#define REG_DLH       0x01

#define LCR_8N1       0x03
#define LCR_DLAB      0x80
#define FCR_FIFO_EN   0x01
#define FCR_RX_RST    0x02
#define FCR_TX_RST    0x04
#define IOCONTROL_SRESET 0x08

#define I2C_TO_MS     50
#define I2C_SPEED_HZ  400000

static esp_err_t wr(sc16is750_t *s, uint8_t reg, uint8_t val)
{
    uint8_t b[2] = { (uint8_t)(reg << 3), val };
    return i2c_master_transmit(s->dev, b, 2, I2C_TO_MS);
}

static esp_err_t rd(sc16is750_t *s, uint8_t reg, uint8_t *val)
{
    uint8_t a = (uint8_t)(reg << 3);
    return i2c_master_transmit_receive(s->dev, &a, 1, val, 1, I2C_TO_MS);
}

uint8_t sc16is750_scan(i2c_master_bus_handle_t bus)
{
    static bool warned;
    for (uint8_t a = SC16IS750_ADDR_FIRST; a <= SC16IS750_ADDR_LAST; a++) {
        esp_err_t e = i2c_master_probe(bus, a, I2C_TO_MS);
        if (e == ESP_OK) return a;
        if (e == ESP_ERR_TIMEOUT) {          /* bus stuck, not just "no device": log once, stop this scan */
            if (!warned) { ESP_LOGW("sc16is750", "I2C probe timeout at 0x%02X (bus problem?)", a); warned = true; }
            return 0;
        }                                    /* ESP_ERR_NOT_FOUND = no ACK = absent: try next address */
    }
    return 0;
}

void sc16is750_deinit(sc16is750_t *s)
{
    if (s->dev) i2c_master_bus_rm_device(s->dev);
    s->dev = NULL;
    s->ready = false;
}

esp_err_t sc16is750_init(sc16is750_t *s, i2c_master_bus_handle_t bus, uint8_t addr, uint32_t baud)
{
    memset(s, 0, sizeof(*s));
    s->bus = bus;
    s->addr = addr;
    i2c_device_config_t cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address  = addr,
        .scl_speed_hz    = I2C_SPEED_HZ,
    };
    esp_err_t e = i2c_master_bus_add_device(bus, &cfg, &s->dev);
    if (e != ESP_OK) { s->dev = NULL; return e; }

    /* Scratchpad round trip: proves a real SC16IS7xx (not just any device ACKing the address). */
    uint8_t v = 0;
    for (int i = 0; i < 2; i++) {
        uint8_t pat = i ? 0xA5 : 0x5A;
        if ((e = wr(s, REG_SPR, pat)) != ESP_OK) goto fail;
        if ((e = rd(s, REG_SPR, &v)) != ESP_OK) goto fail;
        if (v != pat) { e = ESP_ERR_NOT_FOUND; goto fail; }
    }

    /* Software reset (IOCONTROL[3]); the reset bit self-clears. The chip NACKs this write by design
     * (datasheet Table 10 note [8]), so its error is ignored; the scratch test above already proved the chip is there. */
    (void)wr(s, REG_IOCONTROL, IOCONTROL_SRESET);
    vTaskDelay(pdMS_TO_TICKS(5));

    /* Baud: divisor = f_xtal / (prescaler * 16 * baud); MCR[7]=0 gives prescaler 1 (reset default).
     * 14.7456 MHz / (16 * 115200) = 8 exactly. Rounded so other rates still work. */
    uint32_t div = (SC16IS750_XTAL_HZ + (8UL * baud)) / (16UL * baud);
    if (div < 1) div = 1;
    if (div > 0xFFFF) div = 0xFFFF;
    if ((e = wr(s, REG_MCR, 0x00)) != ESP_OK) goto fail;
    if ((e = wr(s, REG_LCR, LCR_DLAB)) != ESP_OK) goto fail;
    if ((e = wr(s, REG_DLL, (uint8_t)(div & 0xFF))) != ESP_OK) goto fail;
    if ((e = wr(s, REG_DLH, (uint8_t)(div >> 8))) != ESP_OK) goto fail;
    if ((e = wr(s, REG_LCR, LCR_8N1)) != ESP_OK) goto fail;       /* clears DLAB, 8 data, no parity, 1 stop */
    if ((e = wr(s, REG_EFCR, 0x00)) != ESP_OK) goto fail;         /* RS-485 off, TX and RX enabled */
    if ((e = wr(s, REG_FCR, FCR_FIFO_EN | FCR_RX_RST | FCR_TX_RST)) != ESP_OK) goto fail;
    if ((e = wr(s, REG_IER, 0x00)) != ESP_OK) goto fail;          /* polled, no interrupts */
    s->ready = true;
    return ESP_OK;

fail:
    sc16is750_deinit(s);
    return e;
}

esp_err_t sc16is750_check(sc16is750_t *s, uint8_t pattern)
{
    if (!s->ready) return ESP_ERR_INVALID_STATE;
    uint8_t v = 0;
    esp_err_t e = wr(s, REG_SPR, pattern);
    if (e == ESP_OK) e = rd(s, REG_SPR, &v);
    if (e == ESP_OK && v != pattern) e = ESP_ERR_NOT_FOUND;
    return e;
}

esp_err_t sc16is750_rx_level(sc16is750_t *s, uint8_t *level)
{
    if (!s->ready) return ESP_ERR_INVALID_STATE;
    return rd(s, REG_RXLVL, level);
}

esp_err_t sc16is750_read(sc16is750_t *s, uint8_t *buf, size_t max, size_t *got)
{
    *got = 0;
    if (!s->ready) return ESP_ERR_INVALID_STATE;
    if (max > SC16IS750_FIFO_SIZE) max = SC16IS750_FIFO_SIZE;
    if (max == 0) return ESP_OK;
    /* Repeated reads of RHR in one I2C read transaction pop successive FIFO bytes. */
    uint8_t a = (uint8_t)(REG_RHR << 3);
    esp_err_t e = i2c_master_transmit_receive(s->dev, &a, 1, buf, max, I2C_TO_MS);
    if (e == ESP_OK) *got = max;
    return e;
}

esp_err_t sc16is750_write(sc16is750_t *s, const uint8_t *data, size_t len, uint32_t timeout_ms)
{
    if (!s->ready) return ESP_ERR_INVALID_STATE;
    TickType_t t0 = xTaskGetTickCount();
    while (len) {
        uint8_t room = 0;
        esp_err_t e = rd(s, REG_TXLVL, &room);     /* free space in the TX FIFO */
        if (e != ESP_OK) return e;
        if (room == 0) {
            if ((xTaskGetTickCount() - t0) > pdMS_TO_TICKS(timeout_ms)) return ESP_ERR_TIMEOUT;
            vTaskDelay(1);
            continue;
        }
        size_t n = len < room ? len : room;
        uint8_t buf[1 + SC16IS750_FIFO_SIZE];
        buf[0] = (uint8_t)(REG_THR << 3);
        memcpy(&buf[1], data, n);
        e = i2c_master_transmit(s->dev, buf, 1 + n, I2C_TO_MS);
        if (e != ESP_OK) return e;
        data += n;
        len -= n;
    }
    return ESP_OK;
}
