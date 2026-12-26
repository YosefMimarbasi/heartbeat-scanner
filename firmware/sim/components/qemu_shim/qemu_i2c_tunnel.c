/* I2C master driver replacement for QEMU: see qemu_shim.h for the wire format. Every function here is
 * reached through the linker (--wrap), so the real firmware code (board, ch422g, sc16is750, esp_lcd
 * panel io, GT911) runs unchanged. */
#include <stdlib.h>
#include <string.h>
#include "driver/i2c_master.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

static const char *TAG = "i2c_tunnel";

#define TUN_UART        UART_NUM_2
#define TUN_BAUD        921600
#define TUN_MAX_DATA    256
#define TUN_DEFAULT_MS  100          /* used when the caller passes -1 (wait forever on real hardware) */
#define OP_WRITE 1
#define OP_WRITE_READ 2
#define OP_READ 3
#define OP_PROBE 4

struct i2c_master_bus_t { int unused; };
struct i2c_master_dev_t { uint8_t addr; };

static struct i2c_master_bus_t s_bus;
static SemaphoreHandle_t s_lock;
static bool s_uart_ready;

static esp_err_t tunnel_up(void)
{
    if (s_uart_ready) return ESP_OK;
    s_lock = xSemaphoreCreateMutex();
    if (!s_lock) return ESP_ERR_NO_MEM;
    const uart_config_t cfg = {
        .baud_rate = TUN_BAUD, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1, .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT,
    };
    esp_err_t e = uart_driver_install(TUN_UART, 2048, 2048, 0, NULL, 0);
    if (e == ESP_OK) e = uart_param_config(TUN_UART, &cfg);
    if (e != ESP_OK) { ESP_LOGE(TAG, "UART2 setup failed: %s", esp_err_to_name(e)); return e; }
    s_uart_ready = true;
    ESP_LOGI(TAG, "I2C tunnel on UART2 ready");
    return ESP_OK;
}

/* One transaction. Returns ESP_OK on ACK; ESP_FAIL on NACK (callers translate); ESP_ERR_TIMEOUT if the
 * host does not answer. */
static esp_err_t transact(uint8_t op, uint8_t addr, const uint8_t *w, size_t wlen, uint8_t *r, size_t rlen, int timeout_ms)
{
    if (wlen > TUN_MAX_DATA || rlen > TUN_MAX_DATA) return ESP_ERR_INVALID_SIZE;
    esp_err_t e = tunnel_up();
    if (e != ESP_OK) return e;
    if (timeout_ms <= 0) timeout_ms = TUN_DEFAULT_MS;
    TickType_t deadline = pdMS_TO_TICKS(timeout_ms + 200);   /* host round trip is wall-clock time */

    uint8_t frame[7 + TUN_MAX_DATA];
    frame[0] = 0xA5; frame[1] = op; frame[2] = addr;
    frame[3] = wlen & 0xFF; frame[4] = wlen >> 8; frame[5] = rlen & 0xFF; frame[6] = rlen >> 8;
    if (wlen) memcpy(&frame[7], w, wlen);

    xSemaphoreTake(s_lock, portMAX_DELAY);
    uart_flush_input(TUN_UART);
    uart_write_bytes(TUN_UART, frame, 7 + wlen);
    TickType_t t0 = xTaskGetTickCount();
    uint8_t b = 0, status = 0xFF;
    e = ESP_ERR_TIMEOUT;
    for (;;) {                                  /* skip anything before the 0x5A marker */
        TickType_t used = xTaskGetTickCount() - t0;
        if (used >= deadline) break;
        if (uart_read_bytes(TUN_UART, &b, 1, deadline - used) == 1 && b == 0x5A) {
            if (uart_read_bytes(TUN_UART, &status, 1, deadline) == 1) e = ESP_OK;
            break;
        }
    }
    if (e == ESP_OK && status == 0) {
        size_t got = 0;
        while (got < rlen) {
            int n = uart_read_bytes(TUN_UART, r + got, rlen - got, deadline);
            if (n <= 0) { e = ESP_ERR_TIMEOUT; break; }
            got += (size_t)n;
        }
    } else if (e == ESP_OK) {
        e = ESP_FAIL;                           /* NACK */
    }
    xSemaphoreGive(s_lock);
    return e;
}

/* The real driver reports a NACK on a data transfer as ESP_ERR_INVALID_STATE and on a probe as ESP_ERR_NOT_FOUND. */
static esp_err_t nack_to_idf(esp_err_t e, bool probe)
{
    return e == ESP_FAIL ? (probe ? ESP_ERR_NOT_FOUND : ESP_ERR_INVALID_STATE) : e;
}

esp_err_t __wrap_i2c_new_master_bus(const i2c_master_bus_config_t *cfg, i2c_master_bus_handle_t *ret)
{
    (void)cfg;
    if (!ret) return ESP_ERR_INVALID_ARG;
    esp_err_t e = tunnel_up();
    if (e != ESP_OK) return e;
    *ret = &s_bus;
    return ESP_OK;
}

esp_err_t __wrap_i2c_del_master_bus(i2c_master_bus_handle_t bus) { (void)bus; return ESP_OK; }

esp_err_t __wrap_i2c_master_bus_add_device(i2c_master_bus_handle_t bus, const i2c_device_config_t *cfg,
                                           i2c_master_dev_handle_t *ret)
{
    (void)bus;
    if (!cfg || !ret) return ESP_ERR_INVALID_ARG;
    struct i2c_master_dev_t *d = calloc(1, sizeof *d);
    if (!d) return ESP_ERR_NO_MEM;
    d->addr = (uint8_t)cfg->device_address;
    *ret = d;
    ESP_LOGI(TAG, "add device 0x%02X", d->addr);
    return ESP_OK;
}

esp_err_t __wrap_i2c_master_bus_rm_device(i2c_master_dev_handle_t dev)
{
    if (!dev) return ESP_ERR_INVALID_ARG;
    ESP_LOGI(TAG, "remove device 0x%02X", dev->addr);
    free(dev);
    return ESP_OK;
}

esp_err_t __wrap_i2c_master_transmit(i2c_master_dev_handle_t dev, const uint8_t *w, size_t wlen, int timeout_ms)
{
    return nack_to_idf(transact(OP_WRITE, dev->addr, w, wlen, NULL, 0, timeout_ms), false);
}

esp_err_t __wrap_i2c_master_receive(i2c_master_dev_handle_t dev, uint8_t *r, size_t rlen, int timeout_ms)
{
    return nack_to_idf(transact(OP_READ, dev->addr, NULL, 0, r, rlen, timeout_ms), false);
}

esp_err_t __wrap_i2c_master_transmit_receive(i2c_master_dev_handle_t dev, const uint8_t *w, size_t wlen,
                                             uint8_t *r, size_t rlen, int timeout_ms)
{
    return nack_to_idf(transact(OP_WRITE_READ, dev->addr, w, wlen, r, rlen, timeout_ms), false);
}

esp_err_t __wrap_i2c_master_probe(i2c_master_bus_handle_t bus, uint16_t address, int timeout_ms)
{
    (void)bus;
    return nack_to_idf(transact(OP_PROBE, (uint8_t)address, NULL, 0, NULL, 0, timeout_ms), true);
}
