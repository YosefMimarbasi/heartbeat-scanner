/* QEMU simulator glue (never part of the hardware build).
 *  - qemu_panel_new(): the virtual RGB565 panel of Espressif's QEMU (replaces esp_lcd_new_rgb_panel)
 *  - qemu_i2c_tunnel.c: link-time wrappers (-Wl,--wrap=i2c_master_*) that carry every I2C transaction over
 *    UART2 to firmware/sim/parts_server.py, because QEMU's ESP32-S3 has no I2C controller.
 *
 * Tunnel frame, firmware -> host:  0xA5, op, addr7, wlen (u16 LE), rlen (u16 LE), wdata[wlen]
 *   op 1 = write, 2 = write then read, 3 = read, 4 = probe (address only)
 * host -> firmware:                0x5A, status (0 = ACK, 1 = NACK), rdata[rlen]  (rdata only on ACK) */
#pragma once
#include "esp_err.h"
#include "esp_lcd_types.h"

esp_err_t qemu_panel_new(int h_res, int v_res, esp_lcd_panel_handle_t *out);
/* The virtual panel's own framebuffer (RGB565, h_res*v_res*2 bytes); draw_bitmap(fb) pushes it to the window. */
esp_err_t qemu_panel_get_fb(esp_lcd_panel_handle_t panel, void **fb);
