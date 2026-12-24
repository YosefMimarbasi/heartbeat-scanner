/* Tactical specimen: the baked scope background, the target glows and every HUD font, to judge glyph
 * and image quality on the RGB565 panel. Built only by tools/specimen.py; it brings its own ui_init and
 * radar stubs, so it needs nothing from ui/*.c or model/*.c. */
#include <stdio.h>
#include "lvgl.h"
#include "ui_theme.h"
#include "radar.h"

static radar_frame_t frame;
void radar_init(void) {}
void radar_tick(uint32_t now_ms) { (void)now_ms; }
void radar_feed(const uint8_t *b, size_t n, uint32_t now_ms) { (void)b; (void)n; (void)now_ms; }
const radar_frame_t *radar_get(void) { return &frame; }
int radar_scenario_count(void) { return 1; }
const char *radar_scenario_name(int s) { (void)s; return "Specimen"; }
void radar_set_scenario(int s) { (void)s; }
int radar_get_scenario(void) { return 0; }
void radar_set_sim_sensor(radar_sensor_t s) { (void)s; }
radar_sensor_t radar_get_sim_sensor(void) { return RADAR_SENSOR_LD2450; }

static lv_obj_t *txt(lv_obj_t *p, const lv_font_t *f, lv_color_t c, const char *s, int x, int y)
{
    lv_obj_t *l = lv_label_create(p);
    lv_obj_set_style_text_font(l, f, 0);
    lv_obj_set_style_text_color(l, c, 0);
    lv_label_set_text(l, s);
    lv_obj_set_pos(l, x, y);
    return l;
}

static lv_obj_t *rtxt(lv_obj_t *p, const lv_font_t *f, lv_color_t c, const char *s, int right, int y)
{
    lv_obj_t *l = txt(p, f, c, s, 0, y);
    lv_obj_set_width(l, right);
    lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_RIGHT, 0);
    return l;
}

static void target(lv_obj_t *p, float xm, float ym, bool moving, const char *tag)
{
    int x = (int)(SCOPE_PX_X(xm) + 0.5f), y = (int)(SCOPE_PX_Y(ym) + 0.5f), s = moving ? 13 : 15;
#if UI_HAVE_ASSETS
    lv_obj_t *g = lv_image_create(p);
    lv_image_set_src(g, moving ? &img_blip_moving : &img_blip_still);
    lv_obj_set_pos(g, x - (IMG_BLIP_SIZE - 1) / 2, y - (IMG_BLIP_SIZE - 1) / 2);
    lv_obj_set_style_image_opa(g, 140, 0);
#endif
    lv_obj_t *d = lv_obj_create(p);
    lv_obj_remove_style_all(d);
    lv_obj_set_size(d, s, s);
    lv_obj_set_pos(d, x - s / 2, y - s / 2);
    lv_obj_set_style_radius(d, LV_RADIUS_CIRCLE, 0);
    if (moving) {
        lv_obj_set_style_bg_color(d, C_MOVING, 0);
        lv_obj_set_style_bg_opa(d, LV_OPA_COVER, 0);
    } else {
        lv_obj_set_style_border_color(d, C_PHOSPHOR, 0);
        lv_obj_set_style_border_width(d, 2, 0);
    }
    txt(p, F_HUD_S, moving ? C_MOVING : C_PHOSPHOR, tag, x + 13, y - 9);
}

void ui_init(void)
{
    lv_obj_t *s = lv_screen_active();
    lv_obj_set_style_bg_color(s, C_BG, 0);
    lv_obj_remove_flag(s, LV_OBJ_FLAG_SCROLLABLE);
#if UI_HAVE_ASSETS
    lv_obj_t *bg = lv_image_create(s);
    lv_image_set_src(bg, &img_scope_bg);
    lv_obj_set_pos(bg, 0, 0);
#endif
    char b[16];
    for (int k = 1; k <= SCOPE_RANGE_M; k++) {                                   /* ring labels */
        snprintf(b, sizeof b, "%d m", k);
        txt(s, F_HUD_XS, C_TEXT_3, b, SCOPE_APEX_X + 6, (int)SCOPE_PX_Y((float)k) - 15);
    }
    txt(s, F_HUD_XS, C_TEXT_2, "0", SCOPE_APEX_X - 3, 0);                          /* bearing labels */
    txt(s, F_HUD_XS, C_TEXT_2, "30L", 160, 62);
    rtxt(s, F_HUD_XS, C_TEXT_2, "30R", 640, 62);
    txt(s, F_HUD_XS, C_TEXT_2, "60L", 6, 222);
    rtxt(s, F_HUD_XS, C_TEXT_2, "60R", 794, 222);

    target(s, 1.2f, 2.3f, true, "2.6 m");
    target(s, -1.6f, 3.4f, false, "3.7 m");
    target(s, 2.9f, 4.6f, true, "5.4 m");

    txt(s, F_HUD_XL, C_PHOSPHOR, "3", 14, 6);                                    /* top-left: count */
    txt(s, F_HUD_S, C_TEXT_2, ICON_USERS "TRACKED", 40, 18);
    rtxt(s, F_HUD_S, C_TEXT_2, ICON_TOWER "LD2450 · SIM", 788, 10);               /* top-right: link */
    rtxt(s, F_HUD_L, C_WARN, ICON_WIFI_OFF "NO SENSOR DATA", 788, 32);

    txt(s, F_HUD_M, C_TEXT_2, "1.1 m\n8.8 m\n10.4 m\n4.7 m", 300, 300);              /* tabular digits */
    txt(s, F_HUD_S, C_TEXT_2, ICON_TARGET "|0.59 m", 14, 362);
    txt(s, F_HUD_M, C_MOVING, "T1 ● MOVING  2.6 m  27°R", 14, 398);              /* bottom-left: list */
    txt(s, F_HUD_M, C_PHOSPHOR, "T2 ○ STILL   3.7 m  25°L", 14, 420);
    txt(s, F_HUD_M, C_MOVING, "T3 ● MOVING  5.4 m  32°R", 14, 442);

    rtxt(s, F_HUD_M, C_TEXT_2, "▲△▴▵▶▷▸▼▽▾◀◁◂", 788, 378);                      /* bottom-right */
    rtxt(s, F_HUD_M, C_TEXT_2, "↖↗↘↙↔↕ ✕✓≈∆ ■□◉◎•±×…", 788, 398);
    rtxt(s, F_HUD_S, C_TEXT, "● MOVING   ○ STILL", 788, 422);
    rtxt(s, F_HUD_XS, C_WARN, "RANGE ONLY - NO DIRECTION", 788, 446);
}
