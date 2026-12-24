/* Design tokens: full-screen tactical radar on the 800x480 RGB565 IPS panel (4.3", ~213 px/inch).
 * One hue family (phosphor green on green-black). Moving vs still is shown by colour AND shape:
 * moving = lime, filled, with a trail; still = green, hollow ring. Amber only for warnings.
 * Dark colours quantise hard in RGB565 (red/blue in steps of 8, green in steps of 4): the comment
 * after each token is its exact RGB565 value, check new dark tokens the same way. */
#pragma once
#include "lvgl.h"
#include "radar_geom.h"

/* ---------- geometry ---------- */
#define UI_W  800
#define UI_H  480

/* spacing (4 px rhythm) and radii: tactical = nearly square corners */
#define SP_1 4
#define SP_2 8
#define SP_3 12
#define SP_4 16
#define SP_5 20
#define SP_6 24
#define SP_8 32
#define R_PANEL 3
#define R_CHIP  3

/* ---------- colours (sRGB; the panel shows them as RGB565) ---------- */
#define C_BG         lv_color_hex(0x000C00)   /* screen outside the scope    (0,12,0)    */
#define C_SCOPE      lv_color_hex(0x001808)   /* scope interior              (0,24,8)    */
#define C_PANEL      lv_color_hex(0x001408)   /* HUD panel fill              (0,20,8)    */
#define C_GRID_DIM   lv_color_hex(0x0A3C1E)   /* minor rings / spokes        (8,60,24)   */
#define C_GRID       lv_color_hex(0x107A3A)   /* major rings / fan edges     (16,120,56) */
#define C_PHOSPHOR   lv_color_hex(0x38FF7C)   /* beam, still targets, accents (56,252,120) */
#define C_MOVING     lv_color_hex(0xC8FF3C)   /* moving targets (lime)       (200,252,56) */
#define C_TEXT       lv_color_hex(0xC8FFD8)   /* primary text                (200,252,216) */
#define C_TEXT_2     lv_color_hex(0x6CC88C)   /* secondary text              (104,200,136) */
#define C_TEXT_3     lv_color_hex(0x3C7A50)   /* captions, large text only   (56,120,80)  */
#define C_WARN       lv_color_hex(0xFFB000)   /* no sensor data, warnings    (248,176,0)  */

/* ---------- motion (ms) ---------- */
#define T_FAST   150
#define T_MED    220
#define T_SLOW   320
#define SWEEP_MS 1200    /* one pass of the sweep across the fan (was 3000) */

/* ---------- fonts ----------
 * HUD text is JetBrains Mono (F_HUD_*), generated into ui/fonts/ by tools/make_fonts.py.
 * Until those land, the fallbacks below keep everything compiling. */
#if UI_CUSTOM_FONTS
#include "fonts/ui_fonts.h"
#else
#define F_CAPTION   (&lv_font_montserrat_12)
#define F_LABEL     (&lv_font_montserrat_14)
#define F_BODY      (&lv_font_montserrat_16)
#define F_TITLE     (&lv_font_montserrat_20)
#define F_H2        (&lv_font_montserrat_24)
#define F_H1        (&lv_font_montserrat_32)
#define F_MONO      (&lv_font_montserrat_14)
#define F_ICON_M    (&lv_font_montserrat_24)
#define F_ICON_L    (&lv_font_montserrat_32)
#define ICON_PERSON    LV_SYMBOL_HOME
#define ICON_MOVE      LV_SYMBOL_SHUFFLE
#define ICON_RADAR     LV_SYMBOL_WIFI
#define ICON_SIGNAL    LV_SYMBOL_WIFI
#define ICON_TARGET    LV_SYMBOL_GPS
#define ICON_LINK_OFF  LV_SYMBOL_CLOSE
#define ICON_INFO      LV_SYMBOL_WARNING
#define ICON_USB       LV_SYMBOL_USB
#endif
#ifndef F_HUD_XS
#define F_HUD_XS  F_CAPTION   /* 12 px mono: tick labels */
#define F_HUD_S   F_MONO      /* 14 px mono: tags next to targets */
#define F_HUD_M   F_BODY      /* 16 px mono: list rows */
#define F_HUD_L   F_TITLE     /* 20 px mono bold: headings */
#define F_HUD_XL  F_H1        /* 28-32 px mono bold: big count */
#endif

/* baked, dithered images (ui/assets/), optional */
#if UI_HAVE_ASSETS
#include "assets/ui_assets.h"
#endif
