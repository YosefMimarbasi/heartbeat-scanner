#include "sensors.h"
#include "sc16is750.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "freertos/stream_buffer.h"

#define TAG "sensors"

#define LD2450_UART        UART_NUM_1
#define LD2450_RX_GPIO     6
#define LD2450_BAUD        256000
#define LD2450_DRV_RX_BUF  4096          /* driver ring buffer */
#define MAIN_SB_SIZE       8192          /* LD2450 stream: ~33 B / 30 ms, plenty of slack */
#define AUX_SB_SIZE        4096
#define AUX_BAUD           115200
#define AUX_POLL_MS        10
#define AUX_PROBE_MS       3000          /* retry period while the bridge is absent */
#define AUX_CHECK_MS       2000          /* scratchpad liveness check period */
#define AUX_MAX_ERRORS     3             /* consecutive I2C failures before declaring it lost */

static StreamBufferHandle_t s_main_sb;
static StreamBufferHandle_t s_aux_sb;
static SemaphoreHandle_t    s_aux_lock;     /* guards s_bridge between the poll task and tx */
static sc16is750_t          s_bridge;
static i2c_master_bus_handle_t s_bus;
static volatile bool        s_aux_present;

static void ld2450_task(void *arg)
{
    (void)arg;
    uint8_t buf[256];
    for (;;) {
        int n = uart_read_bytes(LD2450_UART, buf, sizeof(buf), pdMS_TO_TICKS(20));
        if (n > 0) {
            static bool first_logged;
            if (!first_logged) { first_logged = true; ESP_LOGI(TAG, "first %d bytes from the LD2450 UART", n); }
            xStreamBufferSend(s_main_sb, buf, (size_t)n, 0);   /* drop on overflow, never block */
        }
    }
}

static void aux_task(void *arg)
{
    (void)arg;
    int errors = 0;
    TickType_t last_probe = 0, last_check = 0;
    uint8_t check_n = 0;
    uint8_t buf[SC16IS750_FIFO_SIZE];

    vTaskDelay(pdMS_TO_TICKS(10));      /* first probe no earlier than 5 ms after sensors_start */

    for (;;) {
        if (!s_aux_present) {
            TickType_t now = xTaskGetTickCount();
            if (last_probe == 0 || (now - last_probe) >= pdMS_TO_TICKS(AUX_PROBE_MS)) {
                last_probe = now ? now : 1;
                uint8_t addr = sc16is750_scan(s_bus);
                if (addr) {
                    xSemaphoreTake(s_aux_lock, portMAX_DELAY);
                    esp_err_t e = sc16is750_init(&s_bridge, s_bus, addr, AUX_BAUD);
                    xSemaphoreGive(s_aux_lock);
                    if (e == ESP_OK) {
                        ESP_LOGI(TAG, "SC16IS750 at 0x%02X, %d baud", addr, AUX_BAUD);
                        s_aux_present = true;
                        errors = 0;
                        last_check = xTaskGetTickCount();
                    } else {
                        ESP_LOGW(TAG, "device at 0x%02X is not an SC16IS750 (%s)", addr, esp_err_to_name(e));
                    }
                }
            }
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }

        esp_err_t e = ESP_OK;
        xSemaphoreTake(s_aux_lock, portMAX_DELAY);
        uint8_t lvl = 0;
        e = sc16is750_rx_level(&s_bridge, &lvl);
        if (e == ESP_OK && (xTaskGetTickCount() - last_check) >= pdMS_TO_TICKS(AUX_CHECK_MS)) {
            last_check = xTaskGetTickCount();
            e = sc16is750_check(&s_bridge, (uint8_t)(0x31 + 0x47 * (check_n++)));   /* rotating pattern */
        }
        if (e == ESP_OK && lvl) {
            size_t got = 0;
            e = sc16is750_read(&s_bridge, buf, lvl, &got);
            if (e == ESP_OK && got) {
                static bool first_logged;
                if (!first_logged) { first_logged = true; ESP_LOGI(TAG, "first %u bytes from the bridge UART", (unsigned)got); }
                xStreamBufferSend(s_aux_sb, buf, got, 0);
            }
        }
        xSemaphoreGive(s_aux_lock);

        if (e == ESP_OK) {
            errors = 0;
        } else if (++errors >= AUX_MAX_ERRORS) {
            ESP_LOGW(TAG, "bridge lost (%s); will re-probe", esp_err_to_name(e));
            xSemaphoreTake(s_aux_lock, portMAX_DELAY);
            sc16is750_deinit(&s_bridge);
            xSemaphoreGive(s_aux_lock);
            s_aux_present = false;
            last_probe = xTaskGetTickCount() ? xTaskGetTickCount() : 1;   /* wait a full period */
            continue;
        } else {
            vTaskDelay(pdMS_TO_TICKS(50));   /* back off after a transient error */
            continue;
        }
        vTaskDelay(pdMS_TO_TICKS(AUX_POLL_MS));
    }
}

esp_err_t sensors_start(i2c_master_bus_handle_t bus)
{
    s_bus = bus;
    s_main_sb = xStreamBufferCreate(MAIN_SB_SIZE, 1);
    s_aux_sb  = xStreamBufferCreate(AUX_SB_SIZE, 1);
    s_aux_lock = xSemaphoreCreateMutex();
    if (!s_main_sb || !s_aux_sb || !s_aux_lock) return ESP_ERR_NO_MEM;

    /* LD2450: receive only. TX stays unassigned because the module's RX line is pulled up
     * and must not be driven by the ESP. */
    const uart_config_t cfg = {
        .baud_rate  = LD2450_BAUD,
        .data_bits  = UART_DATA_8_BITS,
        .parity     = UART_PARITY_DISABLE,
        .stop_bits  = UART_STOP_BITS_1,
        .flow_ctrl  = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    esp_err_t e = uart_driver_install(LD2450_UART, LD2450_DRV_RX_BUF, 0, 0, NULL, 0);
    if (e == ESP_OK) e = uart_param_config(LD2450_UART, &cfg);
    if (e == ESP_OK) e = uart_set_pin(LD2450_UART, UART_PIN_NO_CHANGE, LD2450_RX_GPIO,
                                      UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);
    if (e != ESP_OK) ESP_LOGE(TAG, "LD2450 UART setup failed: %s (continuing without it)", esp_err_to_name(e));
    else if (xTaskCreate(ld2450_task, "ld2450_rx", 3072, NULL, 6, NULL) != pdPASS) return ESP_ERR_NO_MEM;

    if (bus) {
        if (xTaskCreate(aux_task, "sc16is750", 4096, NULL, 5, NULL) != pdPASS) return ESP_ERR_NO_MEM;
    } else {
        ESP_LOGW(TAG, "no I2C bus given; LD2410B bridge disabled");
    }
    return ESP_OK;
}

size_t sensors_read_main(uint8_t *buf, size_t max)
{
    return s_main_sb ? xStreamBufferReceive(s_main_sb, buf, max, 0) : 0;
}

size_t sensors_read_aux(uint8_t *buf, size_t max)
{
    return s_aux_sb ? xStreamBufferReceive(s_aux_sb, buf, max, 0) : 0;
}

bool sensors_aux_present(void)
{
    return s_aux_present;
}

esp_err_t sensors_aux_write(const uint8_t *data, size_t len)
{
    if (!s_aux_present) return ESP_ERR_INVALID_STATE;
    xSemaphoreTake(s_aux_lock, portMAX_DELAY);
    esp_err_t e = sc16is750_write(&s_bridge, data, len, 100);
    xSemaphoreGive(s_aux_lock);
    return e;
}
