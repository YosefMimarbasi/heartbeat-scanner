/* Heartbeat scanner: LD2450 (+ optional LD2410B) radar on a Waveshare ESP32-S3-Touch-LCD-4.3.
 * Threading rule: every radar_* and lv_* call happens in the LVGL task (loop_hook below).
 * The sensor tasks only fill stream buffers. */
#include "esp_log.h"
#include "board.h"
#include "radar.h"
#include "sensors.h"
#include "ui.h"

static const char *TAG = "main";

#define DRAIN_CHUNK 256

/* Runs in the LVGL task, every 5-10 ms, before lv_timer_handler(). */
static void loop_hook(uint32_t now_ms)
{
    static bool ui_ready;
    if (!ui_ready) {          /* build the UI inside the LVGL context, once */
        ui_init();
        ui_ready = true;
    }

    uint8_t buf[DRAIN_CHUNK];
    size_t n;
    int guard = 16;           /* bounded work per loop so a flood cannot starve rendering */
    while (guard-- > 0 && (n = sensors_read_main(buf, sizeof buf)) > 0) radar_feed(buf, n, now_ms);
    guard = 16;
    while (guard-- > 0 && (n = sensors_read_aux(buf, sizeof buf)) > 0) radar_feed_aux(buf, n, now_ms);
    radar_tick(now_ms);

    static uint32_t last_log;
    if (now_ms - last_log >= 2000) {      /* heartbeat: proves the parsers are fed */
        last_log = now_ms;
        const radar_frame_t *f = radar_get();
        ESP_LOGI(TAG, "radar: sensor=%d link=%d seq=%u targets=%u", (int)f->sensor, (int)f->link,
                 (unsigned)f->seq, (unsigned)f->count);
    }
}

void app_main(void)
{
    ESP_ERROR_CHECK(board_init());
    radar_init();
    ESP_ERROR_CHECK(sensors_start(board_i2c_bus()));
    ESP_ERROR_CHECK(board_lvgl_start(loop_hook));
    ESP_LOGI(TAG, "running (LD2410B bridge %s)", sensors_aux_present() ? "found" : "not found");
}
