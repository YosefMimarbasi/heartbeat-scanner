/* Minimal WCH CH422G driver: only what the Waveshare ESP32-S3-Touch-LCD-4.3 needs.
 * The chip answers on several I2C addresses (0x20-0x27 and 0x30-0x3F), one per register:
 *   0x24 = system config byte (bit0 IO_OE: 1 = IO0..IO7 are outputs)
 *   0x38 = IO0..IO7 output byte
 * (register map as used by Waveshare's own demo code). */
#pragma once
#include "driver/i2c_master.h"
#include "esp_err.h"

/* Output byte bits on this board (EXIOn = bit n). */
#define CH422G_EXIO_TP_RST   (1u << 1)   /* GT911 reset, low = reset */
#define CH422G_EXIO_LCD_BL   (1u << 2)   /* backlight enable, high = on */
#define CH422G_EXIO_LCD_RST  (1u << 3)   /* LCD reset, low = reset */
#define CH422G_EXIO_SD_CS    (1u << 4)   /* TF card chip select, low = selected */
#define CH422G_EXIO_USB_SEL  (1u << 5)   /* low = USB, high = CAN */

esp_err_t ch422g_init(i2c_master_bus_handle_t bus);   /* adds both I2C devices, sets IO0..7 as outputs */
esp_err_t ch422g_write(uint8_t out);                  /* set all eight output pins */
