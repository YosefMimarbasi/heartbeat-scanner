/* Weak fallbacks so the UI links while the scope or HUD is unfinished. */
#include "ui_internal.h"

#define WEAK __attribute__((weak))

WEAK lv_obj_t *scope_create(lv_obj_t *parent)
{
    lv_obj_t *l = lv_label_create(parent);
    lv_label_set_text(l, "scope (not built)");
    lv_obj_set_style_text_color(l, C_TEXT_3, 0);
    lv_obj_center(l);
    return l;
}
WEAK void scope_update(const radar_frame_t *f, uint32_t now_ms) { (void)f; (void)now_ms; }
WEAK lv_obj_t *hud_create(lv_obj_t *parent) { (void)parent; return NULL; }
WEAK void hud_update(const radar_frame_t *f, uint32_t now_ms) { (void)f; (void)now_ms; }
