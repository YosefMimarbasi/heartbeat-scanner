/* HUD: the only text on the screen besides the scope's own labels.
 *   bottom-left  one row per person, nearest first: glyph (dot = moving, ring = still), distance, bearing.
 *                Both sensors at once (RADAR_SENSOR_BOTH): a row per dot (a held dot is a dimmer
 *                ring), then a row per unmatched LD2410B arc (arc glyph, distance, no bearing), all
 *                nearest first, up to 5 rows growing upward from the bottom row.
 *                It sits in the triangle below the left fan edge (radar_geom.h); the scope keeps
 *                its ring-end distance labels out of that corner (x 12-150, y 360-472).
 *   banner       amber NO SENSOR DATA box in the middle of the fan, only while the sensor is silent.
 * Text refreshes at 4 Hz and is only touched where it changed, so the HUD redraws a few hundred px
 * per frame. Glyphs are drawn shapes in the scope's colours: moving = filled dot, still = ring;
 * on the range-only LD2410B a solid arc (moving) or dashed arc (still), as the scope draws them. */
#include "ui_internal.h"
#include <stdio.h>
#include <string.h>

#define TEXT_MS     250                /* 4 Hz text refresh */
#define LIST_X      16                 /* list box: left edge ... */
#define ROW_Y(i)    (416 + 22 * (i))   /* ... and rows, given as the y of the capitals' middle */
#define ROW_BOTTOM  ROW_Y(2)           /* BOTH mode: the list grows upward from here */
#define ROW_PITCH   22
#define MAX_ROWS    (RADAR_MAX_TARGETS + 2)   /* BOTH: 3 dots + 2 arcs */
#define GAP         12                 /* between list columns */
#define BANNER_Y    190                /* banner centre: inside the fan, around the 4 m ring */
#define BANNER_H    68
#define BANNER_PAD  32

enum { G_HIDDEN = -1, G_DOT, G_RING, G_RING_HELD, G_ARC_MOVE, G_ARC_STILL };
typedef struct { lv_obj_t *dot, *arc; int8_t kind; } glyph_t;
typedef struct { glyph_t g; lv_obj_t *dist, *side, *brg; int16_t cy; } row_t;

/* one list entry: a dot (LD2450 target) or an arc (range-only return) */
typedef struct { bool angle, moving, held; uint16_t range; int16_t cdeg; uint8_t order; } item_t;
/* what a row shows, compared between updates so an unchanged list costs nothing */
typedef struct { int8_t kind; uint8_t side; int16_t cy, deg; uint16_t dm; } look_t;

static struct {
    row_t     row[MAX_ROWS];
    int32_t   r_dist, x_side, r_brg;   /* list columns */
    lv_obj_t *ban;
    int8_t    nodata;                  /* last shown, -1 = not yet */
    bool      built;
    uint32_t  t_text;
    lv_obj_t *hud;
    look_t    look[MAX_ROWS];          /* rows as last shown */
    int8_t    n_shown;
} H = { .nodata = -1 };

static const char *DEG = "", *NONE = "--";   /* degree sign and em dash when the font has them */

/* ---------------- helpers ---------------- */
static uint32_t utf8_cp(const char *s)
{
    const unsigned char *u = (const unsigned char *)s;
    if (u[0] < 0x80) return u[0];
    if ((u[0] & 0xE0) == 0xC0) return ((u[0] & 0x1Fu) << 6) | (u[1] & 0x3Fu);
    if ((u[0] & 0xF0) == 0xE0) return ((u[0] & 0x0Fu) << 12) | ((u[1] & 0x3Fu) << 6) | (u[2] & 0x3Fu);
    return ((u[0] & 0x07u) << 18) | ((u[1] & 0x3Fu) << 12) | ((u[2] & 0x3Fu) << 6) | (u[3] & 0x3Fu);
}

static bool has_glyph(const lv_font_t *f, const char *utf8)
{
    lv_font_glyph_dsc_t g;
    return lv_font_get_glyph_dsc(f, &g, utf8_cp(utf8), 0) && !g.is_placeholder && g.adv_w > 0;
}

static int32_t str_w(const lv_font_t *f, int32_t letter_space, const char *s)
{
    lv_point_t p;
    lv_text_get_size(&p, s, f, letter_space, 0, LV_COORD_MAX, LV_TEXT_FLAG_NONE);
    return p.x;
}

static lv_obj_t *box(lv_obj_t *p)
{
    lv_obj_t *o = lv_obj_create(p);
    lv_obj_remove_style_all(o);
    lv_obj_remove_flag(o, LV_OBJ_FLAG_CLICKABLE | LV_OBJ_FLAG_SCROLLABLE);
    return o;
}

static lv_obj_t *text(lv_obj_t *p, const lv_font_t *f, lv_color_t c, int32_t letter_space, const char *s)
{
    lv_obj_t *l = lv_label_create(p);
    lv_obj_remove_style_all(l);
    lv_obj_set_style_text_font(l, f, 0);
    lv_obj_set_style_text_color(l, c, 0);
    lv_obj_set_style_text_letter_space(l, letter_space, 0);
    lv_label_set_text(l, s);
    return l;
}

static void set_text(lv_obj_t *l, const char *s)
{
    if (strcmp(lv_label_get_text(l), s) != 0) lv_label_set_text(l, s);
}

static void set_color(lv_obj_t *l, lv_color_t c)
{
    if (!lv_color_eq(lv_obj_get_style_text_color(l, LV_PART_MAIN), c)) lv_obj_set_style_text_color(l, c, 0);
}

static void show(lv_obj_t *o, bool on)
{
    if (on == !lv_obj_has_flag(o, LV_OBJ_FLAG_HIDDEN)) return;
    if (on) lv_obj_remove_flag(o, LV_OBJ_FLAG_HIDDEN);
    else lv_obj_add_flag(o, LV_OBJ_FLAG_HIDDEN);
}

/* label y that puts the middle of its capital letters on cy */
static int32_t top_for(lv_obj_t *l, int32_t cy)
{
    const lv_font_t *f = lv_obj_get_style_text_font(l, LV_PART_MAIN);
    lv_font_glyph_dsc_t g;
    int32_t asc = lv_font_get_line_height(f) - f->base_line;
    int32_t cap = lv_font_get_glyph_dsc(f, &g, 'H', 0) && g.box_h > 0 ? (int32_t)g.box_h + g.ofs_y : asc;
    return cy + cap / 2 - asc;
}

static void put(lv_obj_t *l, int32_t x, int32_t cy) { lv_obj_set_pos(l, x, top_for(l, cy)); }

/* right edge at x; LVGL keeps it there when the text changes width */
static void put_r(lv_obj_t *l, int32_t right, int32_t cy)
{
    lv_obj_align(l, LV_ALIGN_TOP_RIGHT, right - UI_W, top_for(l, cy));
}

static void glyph_init(glyph_t *g, lv_obj_t *p, int32_t cx, int32_t cy)
{
    g->dot = box(p);
    lv_obj_set_size(g->dot, 10, 10);
    lv_obj_set_pos(g->dot, cx - 5, cy - 5);
    lv_obj_set_style_radius(g->dot, LV_RADIUS_CIRCLE, 0);
    g->arc = lv_arc_create(p);                    /* top 90 deg of a 20 px circle: 16 x 5 px */
    lv_obj_remove_style_all(g->arc);
    lv_obj_remove_flag(g->arc, LV_OBJ_FLAG_CLICKABLE | LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(g->arc, 20, 20);
    lv_obj_set_pos(g->arc, cx - 10, cy - 2);
    lv_obj_set_style_arc_width(g->arc, 2, LV_PART_MAIN);
    lv_obj_set_style_arc_width(g->arc, 2, LV_PART_INDICATOR);
    lv_obj_add_flag(g->dot, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(g->arc, LV_OBJ_FLAG_HIDDEN);
    g->kind = G_HIDDEN;
}

static void glyph_move(glyph_t *g, int32_t cx, int32_t cy)
{
    lv_obj_set_pos(g->dot, cx - 5, cy - 5);
    lv_obj_set_pos(g->arc, cx - 10, cy - 2);
}

static void glyph_set(glyph_t *g, int kind)
{
    if (kind == g->kind) return;
    g->kind = (int8_t)kind;
    bool arc = kind == G_ARC_MOVE || kind == G_ARC_STILL;
    bool dot = kind == G_DOT || kind == G_RING || kind == G_RING_HELD;
    if (kind == G_RING_HELD) kind = G_RING;
    lv_color_t c = (kind == G_DOT || kind == G_ARC_MOVE) ? C_MOVING : C_PHOSPHOR;
    if (arc) {                       /* still is dashed like the scope's still arcs: the background */
        bool dashed = kind == G_ARC_STILL;   /* arc and the indicator arc are the two dashes */
        lv_obj_set_style_arc_color(g->arc, c, LV_PART_MAIN);
        lv_obj_set_style_arc_color(g->arc, c, LV_PART_INDICATOR);
        lv_obj_set_style_arc_rounded(g->arc, !dashed, LV_PART_MAIN);
        lv_obj_set_style_arc_rounded(g->arc, !dashed, LV_PART_INDICATOR);
        lv_arc_set_bg_angles(g->arc, 225, dashed ? 258 : 315);
        lv_arc_set_angles(g->arc, dashed ? 282 : 225, 315);
    }
    if (dot) {
        lv_obj_set_style_bg_color(g->dot, c, 0);
        lv_obj_set_style_bg_opa(g->dot, kind == G_RING ? LV_OPA_TRANSP : LV_OPA_COVER, 0);
        lv_obj_set_style_border_color(g->dot, c, 0);
        lv_obj_set_style_border_width(g->dot, kind == G_RING ? 2 : 0, 0);
        lv_obj_set_style_opa(g->dot, g->kind == G_RING_HELD ? LV_OPA_60 : LV_OPA_COVER, 0);   /* held: dimmer */
    }
    show(g->dot, dot);
    show(g->arc, arc);
}

/* ---------------- build ---------------- */
lv_obj_t *hud_create(lv_obj_t *parent)
{
    lv_obj_t *hud = box(parent);
    lv_obj_set_size(hud, UI_W, UI_H);
    H.hud = hud;
    if (has_glyph(F_HUD_M, "\xC2\xB0")) DEG = "\xC2\xB0";
    if (has_glyph(F_HUD_M, "\xE2\x80\x94")) NONE = "\xE2\x80\x94";

    /* columns sized from the font, so any HUD font lines up: glyph (16 px column), distance
     * (right-aligned), side letter, bearing (right-aligned). No MOVING/STILL word: the glyph says it */
    char probe[16];
    snprintf(probe, sizeof probe, "60%s", DEG);
    H.r_dist = LIST_X + 16 + 8 + str_w(F_HUD_M, 0, "8.8 m");
    H.x_side = H.r_dist + GAP;
    H.r_brg = H.x_side + LV_MAX(str_w(F_HUD_M, 0, "L"), str_w(F_HUD_M, 0, "R")) + 4 + str_w(F_HUD_M, 0, probe);
    for (int i = 0; i < MAX_ROWS; i++) {
        row_t *r = &H.row[i];
        glyph_init(&r->g, hud, LIST_X + 8, ROW_Y(0));
        r->dist = text(hud, F_HUD_M, C_TEXT, 0, "");
        r->side = text(hud, F_HUD_M, C_TEXT_2, 0, "");
        r->brg = text(hud, F_HUD_M, C_TEXT_2, 0, "");
        r->cy = -1;
    }

    /* NO SENSOR DATA banner, sized to its text (children sit inside its 1 px border) */
    char title_txt[40] = "NO SENSOR DATA";
#ifdef ICON_WARN
    if (has_glyph(F_HUD_L, ICON_WARN)) strcpy(title_txt, ICON_WARN " NO SENSOR DATA");
#endif
    static const char sub_txt[] = "CHECK THE SENSOR CABLE";
    H.ban = box(hud);
    int32_t w = LV_MAX(str_w(F_HUD_L, 1, title_txt), str_w(F_HUD_S, 1, sub_txt)) + 2 * BANNER_PAD;
    lv_obj_set_size(H.ban, w, BANNER_H);
    lv_obj_set_pos(H.ban, (UI_W - w) / 2, BANNER_Y - BANNER_H / 2);
    lv_obj_set_style_radius(H.ban, R_PANEL, 0);
    lv_obj_set_style_bg_color(H.ban, C_PANEL, 0);
    lv_obj_set_style_bg_opa(H.ban, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(H.ban, C_WARN, 0);
    lv_obj_set_style_border_width(H.ban, 1, 0);
    lv_obj_t *title = text(H.ban, F_HUD_L, C_WARN, 1, title_txt);
    lv_obj_align(title, LV_ALIGN_TOP_MID, 0, top_for(title, 25) - 1);
    lv_obj_t *sub = text(H.ban, F_HUD_S, C_TEXT_2, 1, sub_txt);
    lv_obj_align(sub, LV_ALIGN_TOP_MID, 0, top_for(sub, 47) - 1);
    lv_obj_add_flag(H.ban, LV_OBJ_FLAG_HIDDEN);
    H.built = true;
    return hud;
}

/* ---------------- update ---------------- */
static void row_place(row_t *r, int32_t cy)
{
    if (r->cy == cy) return;
    r->cy = (int16_t)cy;
    glyph_move(&r->g, LIST_X + 8, cy);
    put_r(r->dist, H.r_dist, cy);
    put(r->side, H.x_side, cy);
    put_r(r->brg, H.r_brg, cy);
}

static int item_kind(const item_t *it)
{
    return it->angle ? (it->held ? G_RING_HELD : it->moving ? G_DOT : G_RING)
                     : (it->moving ? G_ARC_MOVE : G_ARC_STILL);
}

static void update_row(row_t *r, const item_t *it)
{
    char b[24];
    glyph_set(&r->g, !it ? G_HIDDEN : item_kind(it));
    show(r->dist, it != NULL);
    show(r->side, it != NULL);
    show(r->brg, it != NULL);
    if (!it) return;
    unsigned d = (it->range + 50u) / 100u;        /* tenths of a metre */
    snprintf(b, sizeof b, "%u.%u m", d / 10u, d % 10u);
    set_text(r->dist, b);
    if (it->angle) {                              /* "L 24°", "R 5°", "0°": digits right-aligned */
        int a = it->cdeg < 0 ? -it->cdeg : it->cdeg, deg = (a + 50) / 100;
        set_text(r->side, deg == 0 ? "" : it->cdeg < 0 ? "L" : "R");
        snprintf(b, sizeof b, "%d%s", deg, DEG);
        set_text(r->brg, b);
        set_color(r->brg, C_TEXT_2);
    } else {                                      /* range only: no bearing to show */
        set_text(r->side, "");
        set_text(r->brg, NONE);
        set_color(r->brg, C_TEXT_3);
    }
}

void hud_update(const radar_frame_t *f, uint32_t now_ms)
{
    if (!H.built || (H.t_text && now_ms - H.t_text < TEXT_MS)) return;
    H.t_text = now_ms ? now_ms : 1;
    bool nodata = f->link == RADAR_LINK_NO_DATA;
    if (H.nodata != (int8_t)nodata) {
        H.nodata = (int8_t)nodata;
        show(H.ban, nodata);
    }

    bool both = f->sensor == RADAR_SENSOR_BOTH;
    item_t it[MAX_ROWS];
    int n = 0;
    for (int i = 0; i < RADAR_MAX_TARGETS && !nodata; i++) {
        const radar_target_t *t = &f->target[i];
        if (t->valid)
            it[n++] = (item_t){ .angle = t->has_angle, .moving = t->moving, .held = both && t->held,
                                .range = t->range_mm, .cdeg = t->angle_cdeg, .order = t->id };
    }
    for (int i = 0; both && !nodata && i < f->arc_count && i < 2; i++)
        it[n++] = (item_t){ .moving = f->arc[i].moving, .range = f->arc[i].range_mm, .order = (uint8_t)(100 + i) };
    for (int i = 1; i < n; i++)                   /* nearest first; ties: dots by id, then arcs */
        for (int j = i; j > 0 && (it[j].range < it[j - 1].range ||
                                  (it[j].range == it[j - 1].range && it[j].order < it[j - 1].order)); j--) {
            item_t x = it[j];
            it[j] = it[j - 1];
            it[j - 1] = x;
        }
    /* single-sensor modes keep their fixed rows; BOTH grows upward from the bottom row */
    look_t lk[MAX_ROWS];
    memset(lk, 0, sizeof lk);
    for (int i = 0; i < n; i++) {
        int a = it[i].cdeg < 0 ? -it[i].cdeg : it[i].cdeg;
        lk[i] = (look_t){ .kind = (int8_t)item_kind(&it[i]),
                          .side = (uint8_t)(!it[i].angle || a < 50 ? 0 : it[i].cdeg < 0 ? 'L' : 'R'),
                          .cy = (int16_t)(both ? ROW_BOTTOM - ROW_PITCH * (n - 1 - i) : ROW_Y(i)),
                          .deg = (int16_t)(it[i].angle ? (a + 50) / 100 : -1),
                          .dm = (uint16_t)((it[i].range + 50u) / 100u) };
    }
    if (n == H.n_shown && memcmp(lk, H.look, sizeof lk) == 0) return;   /* nothing changed */

    /* Invalidate the rows' whole span once, first: every label, glyph, move and show/hide below
     * then falls inside it and LVGL drops it, instead of queuing ~20 small areas that can
     * overflow its 32-area buffer (a full-screen redraw) when BOTH rows reorder. */
    int32_t top = UI_H;
    if (n) top = lk[0].cy;
    if (H.n_shown) top = LV_MIN(top, H.look[0].cy);
    lv_area_t span = { LIST_X - 4, top - 14, H.r_brg + 6, UI_H - 1 };
    lv_obj_invalidate_area(H.hud, &span);
    for (int i = 0; i < MAX_ROWS; i++) {
        if (i < n) row_place(&H.row[i], lk[i].cy);
        update_row(&H.row[i], i < n ? &it[i] : NULL);
    }
    memcpy(H.look, lk, sizeof lk);
    H.n_shown = (int8_t)n;
}
