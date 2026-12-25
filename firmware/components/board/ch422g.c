#include "ch422g.h"

#define CH422G_ADDR_CONFIG  0x24
#define CH422G_ADDR_OUT     0x38
#define CH422G_CFG_IO_OE    0x01
#define CH422G_TIMEOUT_MS   100

static i2c_master_dev_handle_t s_cfg, s_out;

static esp_err_t add_dev(i2c_master_bus_handle_t bus, uint8_t addr, i2c_master_dev_handle_t *h)
{
    const i2c_device_config_t c = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = addr,
        .scl_speed_hz = 400000,
    };
    return i2c_master_bus_add_device(bus, &c, h);
}

esp_err_t ch422g_init(i2c_master_bus_handle_t bus)
{
    esp_err_t e = add_dev(bus, CH422G_ADDR_CONFIG, &s_cfg);
    if (e != ESP_OK) return e;
    e = add_dev(bus, CH422G_ADDR_OUT, &s_out);
    if (e != ESP_OK) return e;
    const uint8_t cfg = CH422G_CFG_IO_OE;
    return i2c_master_transmit(s_cfg, &cfg, 1, CH422G_TIMEOUT_MS);
}

esp_err_t ch422g_write(uint8_t out)
{
    return i2c_master_transmit(s_out, &out, 1, CH422G_TIMEOUT_MS);
}
