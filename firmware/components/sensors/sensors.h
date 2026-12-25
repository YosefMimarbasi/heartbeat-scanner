/* Raw radar byte sources. Tasks here only fill stream buffers; all parsing happens in the
 * LVGL task via radar_feed() / radar_feed_aux(). */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "driver/i2c_master.h"

/* LD2450 UART1 RX task (GPIO6, 256000 8N1, listen only) + SC16IS750 poll task (LD2410B at 115200).
 * Never fails hard because a radar is absent; only a resource-allocation failure returns an error. */
esp_err_t sensors_start(i2c_master_bus_handle_t bus);
size_t    sensors_read_main(uint8_t *buf, size_t max);   /* non-blocking: LD2450 bytes */
size_t    sensors_read_aux(uint8_t *buf, size_t max);    /* non-blocking: LD2410B bytes via the bridge */
bool      sensors_aux_present(void);                     /* bridge answered on I2C */

/* Send raw bytes to the LD2410B through the bridge (not used at startup). */
esp_err_t sensors_aux_write(const uint8_t *data, size_t len);
