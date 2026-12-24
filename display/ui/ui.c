/* Full-screen tactical radar: the scope fills the panel, the HUD sits in the corners.
 * One 33 ms timer pulls the latest radar frame and updates both layers. */
#include "ui.h"
#include "ui_internal.h"

static void tick_cb(lv_timer_t *t)
{
    (void)t;
    const radar_frame_t *f = radar_get();
    uint32_t now = lv_tick_get();
    scope_update(f, now);
    hud_update(f, now);
}

void ui_init(void)
{
    lv_obj_t *scr = lv_screen_active();
    lv_obj_remove_style_all(scr);
    lv_obj_set_style_bg_color(scr, C_BG, 0);
    lv_obj_set_style_bg_opa(scr, LV_OPA_COVER, 0);
    lv_obj_remove_flag(scr, LV_OBJ_FLAG_SCROLLABLE);

    scope_create(scr);
    hud_create(scr);
    lv_timer_create(tick_cb, 33, NULL);
}
