/* Waveshare ESP32-S3-Touch-LCD-4.3 (non-B, CH422G version) board support.
 * Pins/timings follow Waveshare's wiki pinout and their ESP-IDF demo (see board_pins.h). */
#include "board.h"
#include "board_pins.h"
#include "ch422g.h"

#include <string.h>
#include "driver/gpio.h"
#include "esp_check.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lcd_panel_rgb.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_touch_gt911.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "lvgl.h"
#ifdef BOARD_QEMU
#include "qemu_shim.h"   /* simulator only: virtual RGB panel + I2C tunnel */
#endif

static const char *TAG = "board";

static i2c_master_bus_handle_t s_bus;
static esp_lcd_panel_handle_t s_panel;
static esp_lcd_touch_handle_t s_touch;
static SemaphoreHandle_t s_frame_sem;       /* given by the RGB driver after each frame */
static bool s_touch_down;                   /* edge detection for the log line */
static void (*s_hook)(uint32_t now_ms);
static uint8_t s_exio = CH422G_EXIO_LCD_RST | CH422G_EXIO_SD_CS;   /* shadow of the CH422G outputs */

i2c_master_bus_handle_t board_i2c_bus(void) { return s_bus; }

static esp_err_t exio_set(uint8_t mask, bool on)
{
    if (on) s_exio |= mask; else s_exio &= (uint8_t)~mask;
    return ch422g_write(s_exio);
}

/* Reset the GT911 with INT held low so that it picks I2C address 0x5D, then release INT. */
static esp_err_t touch_reset(void)
{
    const gpio_config_t io = { .pin_bit_mask = 1ULL << BOARD_PIN_TP_INT, .mode = GPIO_MODE_OUTPUT };
    ESP_RETURN_ON_ERROR(gpio_config(&io), TAG, "gpio");
    gpio_set_level(BOARD_PIN_TP_INT, 0);
    ESP_RETURN_ON_ERROR(exio_set(CH422G_EXIO_TP_RST, false), TAG, "tp rst low");
    vTaskDelay(pdMS_TO_TICKS(20));
    ESP_RETURN_ON_ERROR(exio_set(CH422G_EXIO_TP_RST, true), TAG, "tp rst high");
    vTaskDelay(pdMS_TO_TICKS(60));
    gpio_set_direction(BOARD_PIN_TP_INT, GPIO_MODE_INPUT);   /* INT is polled, never used as interrupt */
    vTaskDelay(pdMS_TO_TICKS(60));
    return ESP_OK;
}

static esp_err_t touch_init(void)
{
    esp_lcd_panel_io_handle_t io = NULL;
    esp_lcd_panel_io_i2c_config_t io_cfg = ESP_LCD_TOUCH_IO_I2C_GT911_CONFIG();
    io_cfg.scl_speed_hz = 400000;
    ESP_RETURN_ON_ERROR(esp_lcd_new_panel_io_i2c(s_bus, &io_cfg, &io), TAG, "touch io");
    const esp_lcd_touch_config_t cfg = {
        .x_max = BOARD_LCD_H_RES,
        .y_max = BOARD_LCD_V_RES,
        .rst_gpio_num = GPIO_NUM_NC,   /* reset is on the CH422G, done above */
        .int_gpio_num = GPIO_NUM_NC,   /* polled */
    };
    return esp_lcd_touch_new_i2c_gt911(io, &cfg, &s_touch);
}

#ifdef BOARD_QEMU
static esp_err_t panel_init(void)
{
    /* QEMU: virtual 800x480 RGB565 panel; no RGB peripheral, so no bounce buffer / frame-end event. */
    ESP_RETURN_ON_ERROR(qemu_panel_new(BOARD_LCD_H_RES, BOARD_LCD_V_RES, &s_panel), TAG, "qemu panel");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_reset(s_panel), TAG, "reset");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_init(s_panel), TAG, "init");
    return ESP_OK;
}
#else
static bool IRAM_ATTR on_frame_done(esp_lcd_panel_handle_t p, const esp_lcd_rgb_panel_event_data_t *e, void *ctx)
{
    (void)p; (void)e; (void)ctx;
    BaseType_t woken = pdFALSE;
    xSemaphoreGiveFromISR(s_frame_sem, &woken);
    return woken == pdTRUE;
}

static esp_err_t panel_init(void)
{
    esp_lcd_rgb_panel_config_t cfg = {
        .clk_src = LCD_CLK_SRC_DEFAULT,
        .timings = {
            .pclk_hz = BOARD_LCD_PCLK_HZ,
            .h_res = BOARD_LCD_H_RES,
            .v_res = BOARD_LCD_V_RES,
            .hsync_pulse_width = 4, .hsync_back_porch = 8, .hsync_front_porch = 8,
            .vsync_pulse_width = 4, .vsync_back_porch = 8, .vsync_front_porch = 8,
            .flags = { .pclk_active_neg = 1 },
        },
        .data_width = 16,
        .bits_per_pixel = 16,
        .num_fbs = 2,                                           /* double buffer in PSRAM */
        .bounce_buffer_size_px = BOARD_LCD_H_RES * BOARD_LCD_BOUNCE_LINES,   /* internal SRAM, keeps the PCLK steady */
        .dma_burst_size = 64,
        .hsync_gpio_num = BOARD_PIN_HSYNC,
        .vsync_gpio_num = BOARD_PIN_VSYNC,
        .de_gpio_num = BOARD_PIN_DE,
        .pclk_gpio_num = BOARD_PIN_PCLK,
        .disp_gpio_num = GPIO_NUM_NC,
        .data_gpio_nums = BOARD_PIN_DATA_LIST,
        .flags = { .fb_in_psram = 1 },
    };
    ESP_RETURN_ON_ERROR(esp_lcd_new_rgb_panel(&cfg, &s_panel), TAG, "rgb panel");
    const esp_lcd_rgb_panel_event_callbacks_t cbs = { .on_bounce_frame_finish = on_frame_done };
    ESP_RETURN_ON_ERROR(esp_lcd_rgb_panel_register_event_callbacks(s_panel, &cbs, NULL), TAG, "cbs");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_reset(s_panel), TAG, "reset");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_init(s_panel), TAG, "init");
    return ESP_OK;
}
#endif

esp_err_t board_init(void)
{
    const i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = BOARD_PIN_I2C_SDA,
        .scl_io_num = BOARD_PIN_I2C_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    ESP_RETURN_ON_ERROR(i2c_new_master_bus(&bus_cfg, &s_bus), TAG, "i2c bus");
    ESP_RETURN_ON_ERROR(ch422g_init(s_bus), TAG, "ch422g");

    /* LCD_RST and SD_CS high, backlight off, USB mode; then the touch reset. */
    ESP_RETURN_ON_ERROR(ch422g_write(s_exio), TAG, "exio");
    vTaskDelay(pdMS_TO_TICKS(20));
    s_frame_sem = xSemaphoreCreateBinary();
    ESP_RETURN_ON_FALSE(s_frame_sem, ESP_ERR_NO_MEM, TAG, "sem");
    ESP_RETURN_ON_ERROR(panel_init(), TAG, "panel");

    esp_err_t e = touch_reset();
    if (e == ESP_OK) e = touch_init();
    if (e != ESP_OK) ESP_LOGW(TAG, "touch unavailable (%s); display runs without it", esp_err_to_name(e));
    ESP_LOGI(TAG, "board ready: %dx%d RGB565, pclk %d MHz, touch %s", BOARD_LCD_H_RES, BOARD_LCD_V_RES,
             BOARD_LCD_PCLK_HZ / 1000000, s_touch ? "GT911" : "none");
    return ESP_OK;
}

/* ---- LVGL port: DIRECT render mode into the two PSRAM frame buffers; the buffer swap on the last
 * flush of a frame is synchronised to the panel's frame end, so there is no tearing. ---- */

static uint32_t tick_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

static void flush_cb(lv_display_t *d, const lv_area_t *a, uint8_t *px_map)
{
#ifdef BOARD_QEMU     /* partial render: push each dirty strip into the virtual panel (it only reads internal RAM) */
    esp_lcd_panel_draw_bitmap(s_panel, a->x1, a->y1, a->x2 + 1, a->y2 + 1, px_map);
    lv_display_flush_ready(d);
    return;
#endif
    (void)a;
    if (lv_display_flush_is_last(d)) {
        xSemaphoreTake(s_frame_sem, 0);   /* drop a stale frame-end event */
        esp_lcd_panel_draw_bitmap(s_panel, 0, 0, BOARD_LCD_H_RES, BOARD_LCD_V_RES, px_map);   /* switches the scan-out buffer */
#ifndef BOARD_QEMU    /* the virtual panel copies synchronously: nothing to wait for */
        xSemaphoreTake(s_frame_sem, pdMS_TO_TICKS(60));   /* old buffer is free once a frame has finished */
#endif
    }
    lv_display_flush_ready(d);
}

static void touch_read_cb(lv_indev_t *indev, lv_indev_data_t *data)
{
    (void)indev;
    esp_lcd_touch_point_data_t p;
    uint8_t n = 0;
    if (esp_lcd_touch_read_data(s_touch) == ESP_OK &&
        esp_lcd_touch_get_data(s_touch, &p, &n, 1) == ESP_OK && n > 0) {
        data->point.x = p.x;
        data->point.y = p.y;
        data->state = LV_INDEV_STATE_PRESSED;
        if (!s_touch_down) ESP_LOGI(TAG, "touch down at %d,%d", (int)p.x, (int)p.y);
        s_touch_down = true;
    } else {
        data->state = LV_INDEV_STATE_RELEASED;
        s_touch_down = false;
    }
}

static void lvgl_task(void *arg)
{
    (void)arg;
    int frames = 0;
    for (;;) {
        uint32_t now = tick_ms();
        if (s_hook) s_hook(now);
        uint32_t wait = lv_timer_handler();
        if (frames < 4 && ++frames == 4) exio_set(CH422G_EXIO_LCD_BL, true);   /* first frames are drawn: lights on */
        if (wait < 5) wait = 5;
        if (wait > 10) wait = 10;
        vTaskDelay(pdMS_TO_TICKS(wait));
    }
}

esp_err_t board_lvgl_start(void (*loop_hook)(uint32_t now_ms))
{
    void *fb1 = NULL, *fb2 = NULL;
#ifdef BOARD_QEMU    /* two internal-RAM strip buffers; the virtual panel cannot read PSRAM, and its own framebuffer is slow MMIO */
    const size_t strip_bytes = (size_t)BOARD_LCD_H_RES * 32 * 2;
    fb1 = heap_caps_malloc(strip_bytes, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    fb2 = heap_caps_malloc(strip_bytes, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    ESP_RETURN_ON_FALSE(fb1 && fb2, ESP_ERR_NO_MEM, TAG, "strip buffers");
#else
    const size_t fb_bytes = (size_t)BOARD_LCD_H_RES * BOARD_LCD_V_RES * 2;
    ESP_RETURN_ON_ERROR(esp_lcd_rgb_panel_get_frame_buffer(s_panel, 2, &fb1, &fb2), TAG, "fbs");
    memset(fb1, 0, fb_bytes);
    memset(fb2, 0, fb_bytes);
#endif
    s_hook = loop_hook;

    lv_init();
    lv_tick_set_cb(tick_ms);
    lv_display_t *disp = lv_display_create(BOARD_LCD_H_RES, BOARD_LCD_V_RES);
    lv_display_set_color_format(disp, LV_COLOR_FORMAT_RGB565);
#ifdef BOARD_QEMU
    lv_display_set_buffers(disp, fb1, fb2, (uint32_t)strip_bytes, LV_DISPLAY_RENDER_MODE_PARTIAL);
#else
    lv_display_set_buffers(disp, fb1, fb2, fb_bytes, LV_DISPLAY_RENDER_MODE_DIRECT);
#endif
    lv_display_set_flush_cb(disp, flush_cb);
    if (s_touch) {
        lv_indev_t *in = lv_indev_create();
        lv_indev_set_type(in, LV_INDEV_TYPE_POINTER);
        lv_indev_set_read_cb(in, touch_read_cb);
        lv_indev_set_display(in, disp);
    }
    BaseType_t ok = xTaskCreatePinnedToCore(lvgl_task, "lvgl", 12 * 1024, NULL, 4, NULL, 1);
    ESP_LOGI(TAG, "LVGL started (%dx%d, %s render)", BOARD_LCD_H_RES, BOARD_LCD_V_RES,
#ifdef BOARD_QEMU
             "partial"
#else
             "direct"
#endif
    );
    return ok == pdPASS ? ESP_OK : ESP_ERR_NO_MEM;
}
