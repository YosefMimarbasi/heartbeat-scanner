/* Browser simulator glue: LVGL renders 800x480 RGB565 into a framebuffer that the page reads
 * (emu.js converts it to RGB888 exactly as the panel's 16-bit bus delivers it). Exports are called
 * from JS; the UI and model code are the same C files that run on the ESP32-S3. */
#include "lvgl.h"
#include "ui.h"
#include "radar.h"

#define W 800
#define H 480
#define BUF_LINES 48                       /* partial render buffer, like the ESP32-S3 port */
#define EXPORT(name) __attribute__((export_name(name)))

static uint16_t fb[W * H];
static uint16_t buf1[W * BUF_LINES], buf2[W * BUF_LINES];
static uint32_t now_ms;
static int32_t ptr_x, ptr_y;
static bool ptr_down;
static uint32_t frame_px;                  /* pixels flushed during the last sim_frame() */
static int32_t dirty_y0 = -1, dirty_y1 = -1;   /* rows touched during the last sim_frame() */
static uint32_t flush_count;
static lv_display_t *disp;

static uint32_t tick_cb(void) { return now_ms; }

static void flush_cb(lv_display_t *d, const lv_area_t *a, uint8_t *px_map)
{
    const uint16_t *src = (const uint16_t *)px_map;
    int32_t w = lv_area_get_width(a);
    for (int32_t y = a->y1; y <= a->y2; y++) {
        uint16_t *dst = &fb[y * W + a->x1];
        for (int32_t x = 0; x < w; x++) dst[x] = src[x];
        src += w;
    }
    frame_px += (uint32_t)(w * lv_area_get_height(a));
    if (dirty_y0 < 0 || a->y1 < dirty_y0) dirty_y0 = a->y1;
    if (a->y2 > dirty_y1) dirty_y1 = a->y2;
    flush_count++;
    lv_display_flush_ready(d);
}

static void read_cb(lv_indev_t *indev, lv_indev_data_t *data)
{
    (void)indev;
    data->point.x = ptr_x;
    data->point.y = ptr_y;
    data->state = ptr_down ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
}

EXPORT("sim_init") void sim_init(uint32_t start_ms)
{
    now_ms = start_ms;
    lv_init();
    lv_tick_set_cb(tick_cb);
    disp = lv_display_create(W, H);
    lv_display_set_color_format(disp, LV_COLOR_FORMAT_RGB565);
    lv_display_set_buffers(disp, buf1, buf2, sizeof(buf1), LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(disp, flush_cb);
    lv_indev_t *indev = lv_indev_create();
    lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(indev, read_cb);
    radar_init();
    ui_init();
}

/* advance to ms, run LVGL; returns the number of pixels redrawn this frame */
EXPORT("sim_frame") uint32_t sim_frame(uint32_t ms)
{
    now_ms = ms;
    frame_px = 0;
    dirty_y0 = dirty_y1 = -1;
    radar_tick(ms);
    lv_timer_handler();
    return frame_px;
}

/* rows redrawn by the last sim_frame(), inclusive; -1 when nothing changed */
EXPORT("sim_dirty_y0") int sim_dirty_y0(void) { return dirty_y0; }
EXPORT("sim_dirty_y1") int sim_dirty_y1(void) { return dirty_y1; }
EXPORT("sim_flush_count") uint32_t sim_flush_count(void) { return flush_count; }

/* repaint everything on the next frame (after power-on, or when the page needs a full frame) */
EXPORT("sim_invalidate") void sim_invalidate(void)
{
    lv_obj_invalidate(lv_screen_active());
    lv_obj_invalidate(lv_layer_top());
}

EXPORT("sim_fb") uint16_t *sim_fb(void) { return fb; }
EXPORT("sim_width") int sim_width(void) { return W; }
EXPORT("sim_height") int sim_height(void) { return H; }

EXPORT("sim_pointer") void sim_pointer(int x, int y, int down)
{
    ptr_x = x < 0 ? 0 : (x >= W ? W - 1 : x);
    ptr_y = y < 0 ? 0 : (y >= H ? H - 1 : y);
    ptr_down = down != 0;
}

EXPORT("sim_scenario") void sim_scenario(int s)
{
    if (s >= 0 && s < radar_scenario_count()) radar_set_scenario(s);
}

EXPORT("sim_get_scenario") int sim_get_scenario(void) { return radar_get_scenario(); }
EXPORT("sim_scenario_count") int sim_scenario_count(void) { return radar_scenario_count(); }
EXPORT("sim_scenario_name") const char *sim_scenario_name(int s) { return radar_scenario_name(s); }

/* which sensor the simulator emulates: 1 = HLK-LD2450 (X/Y per person), 2 = HLK-LD2410B (range only),
   3 = both at once (LD2450 positions + LD2410B ranges) */
EXPORT("sim_sensor") void sim_sensor(int k)
{
    if (k == 1) radar_set_sim_sensor(RADAR_SENSOR_LD2450);
    else if (k == 2) radar_set_sim_sensor(RADAR_SENSOR_LD2410B);
    else if (k == 3) radar_set_sim_sensor(RADAR_SENSOR_BOTH);
}
EXPORT("sim_get_sensor") int sim_get_sensor(void)
{
    switch (radar_get_sim_sensor()) {
    case RADAR_SENSOR_LD2450: return 1;
    case RADAR_SENSOR_LD2410B: return 2;
    case RADAR_SENSOR_BOTH: return 3;
    default: return 0;
    }
}
