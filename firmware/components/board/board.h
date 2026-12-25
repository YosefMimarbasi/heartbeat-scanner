/* Waveshare ESP32-S3-Touch-LCD-4.3: I2C bus, CH422G, 800x480 RGB565 panel, GT911 touch, LVGL port. */
#pragma once
#include <stdint.h>
#include "driver/i2c_master.h"
#include "esp_err.h"

#define BOARD_LCD_H_RES 800
#define BOARD_LCD_V_RES 480

/* I2C master bus (GPIO8 SDA / GPIO9 SCL), CH422G, RGB panel (backlight stays off until the first
 * frame is drawn by board_lvgl_start), GT911 touch. Call once, first. */
esp_err_t board_init(void);

/* Shared I2C bus (new driver/i2c_master.h API); the sensor bridge adds its device to it. */
i2c_master_bus_handle_t board_i2c_bus(void);

/* Creates the LVGL display + touch input and ONE LVGL task. The task calls loop_hook(now_ms)
 * (may be NULL), then lv_timer_handler(), every 5-10 ms. Everything that touches LVGL (and the
 * radar model) must run in that task: call ui_init() from the hook (its first call). */
esp_err_t board_lvgl_start(void (*loop_hook)(uint32_t now_ms));
