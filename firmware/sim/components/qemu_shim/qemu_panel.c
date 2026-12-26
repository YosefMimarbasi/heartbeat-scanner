#include "qemu_shim.h"
#include "esp_lcd_qemu_rgb.h"

esp_err_t qemu_panel_new(int h_res, int v_res, esp_lcd_panel_handle_t *out)
{
    const esp_lcd_rgb_qemu_config_t cfg = {
        .width = (uint32_t)h_res,
        .height = (uint32_t)v_res,
        .bpp = RGB_QEMU_BPP_16,
    };
    return esp_lcd_new_rgb_qemu(&cfg, out);
}

esp_err_t qemu_panel_get_fb(esp_lcd_panel_handle_t panel, void **fb)
{
    return esp_lcd_rgb_qemu_get_frame_buffer(panel, fb);
}
