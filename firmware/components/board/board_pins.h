/* Waveshare ESP32-S3-Touch-LCD-4.3 pin map.
 * Source: Waveshare wiki "ESP32-S3-Touch-LCD-4.3" pinout tables (LCD and touch interface) and the
 * Waveshare ESP-IDF demo as reproduced by espressif component bobscott45/waveshare_esp32_s3_touch_lcd_4_3. */
#pragma once
#include "driver/gpio.h"

/* I2C bus shared by CH422G (0x20-0x27, 0x30-0x3F), GT911 (0x5D) and the SC16IS750 bridge */
#define BOARD_PIN_I2C_SDA   GPIO_NUM_8
#define BOARD_PIN_I2C_SCL   GPIO_NUM_9
#define BOARD_PIN_TP_INT    GPIO_NUM_4      /* GT911 INT (held low during reset to pick address 0x5D) */

/* 16-bit RGB565 parallel bus */
#define BOARD_PIN_VSYNC     GPIO_NUM_3
#define BOARD_PIN_HSYNC     GPIO_NUM_46
#define BOARD_PIN_DE        GPIO_NUM_5
#define BOARD_PIN_PCLK      GPIO_NUM_7
/* D0..D15 = B3..B7, G2..G7, R3..R7 */
#define BOARD_PIN_DATA_LIST { \
    GPIO_NUM_14, GPIO_NUM_38, GPIO_NUM_18, GPIO_NUM_17, GPIO_NUM_10,                  /* B3..B7 */ \
    GPIO_NUM_39, GPIO_NUM_0, GPIO_NUM_45, GPIO_NUM_48, GPIO_NUM_47, GPIO_NUM_21,      /* G2..G7 */ \
    GPIO_NUM_1, GPIO_NUM_2, GPIO_NUM_42, GPIO_NUM_41, GPIO_NUM_40 }                   /* R3..R7 */

#define BOARD_LCD_PCLK_HZ        (16 * 1000 * 1000)   /* Waveshare demo value; 14 MHz is the safe fallback */
#define BOARD_LCD_BOUNCE_LINES   10                    /* bounce buffer height, lines */
