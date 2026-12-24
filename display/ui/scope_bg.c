/* Scope background and target glows. The baked assets are used when ui_assets.h has them;
 * otherwise equivalents are rendered once here (same geometry, simpler shading), so the scope
 * never depends on the asset pipeline. */
#include "scope.h"

/* ---------- background ---------- */

#if UI_HAVE_ASSETS && defined(IMG_SCOPE_BG_W)

const uint16_t *sc_bg_create(void) { return (const uint16_t *)img_scope_bg.data; }

#else

typedef struct { float r, g, b; } rgbf_t;

static rgbf_t rgbf(lv_color_t c) { return (rgbf_t){c.red, c.green, c.blue}; }

static void mix(rgbf_t *o, rgbf_t c, float a)
{
    if (a <= 0) return;
    if (a > 1) a = 1;
    o->r += (c.r - o->r) * a;
    o->g += (c.g - o->g) * a;
    o->b += (c.b - o->b) * a;
}

static float line_cov(float d, float w) { float a = w * 0.5f + 0.5f - d; return a < 0 ? 0 : a > 1 ? 1 : a; }

/* a straight line through the apex at a bearing, in px space: unit direction */
static sc_pt_t ray(float bearing)
{
    float vx = SCOPE_R_X * sinf(bearing * SC_DEG), vy = SCOPE_R_Y * cosf(bearing * SC_DEG);
    float n = sqrtf(vx * vx + vy * vy);
    return (sc_pt_t){vx / n, vy / n};
}

const uint16_t *sc_bg_create(void)
{
    uint16_t *bg = SCOPE_MALLOC((size_t)UI_W * UI_H * 2);
    if (!bg) return NULL;
    rgbf_t c_bg = rgbf(C_BG), c_sc = rgbf(C_SCOPE), c_dim = rgbf(C_GRID_DIM), c_grid = rgbf(C_GRID);
    rgbf_t c_hi = c_grid, c_ph = rgbf(C_PHOSPHOR);
    mix(&c_hi, c_ph, 0.25f);
    static const float spoke_a[] = {-45, -30, -15, 0, 15, 30, 45};
    sc_pt_t sp[7], edge = ray(SCOPE_FOV_HALF_DEG);
    for (int i = 0; i < 7; i++) sp[i] = ray(spoke_a[i]);
    for (int y = 0; y < UI_H; y++) {
        for (int x = 0; x < UI_W; x++) {
            float dx = (float)(x - SCOPE_APEX_X), dy = (float)(SCOPE_APEX_Y - y);
            rgbf_t o = c_bg;
            float X = dx / SCOPE_R_X, Y = dy / SCOPE_R_Y, rho = sqrtf(X * X + Y * Y) + 1e-4f;
            float grad = sqrtf(X * X / (SCOPE_R_X * SCOPE_R_X) + Y * Y / (SCOPE_R_Y * SCOPE_R_Y)) / rho;
            float d_ell = (rho - 1) / grad, d_edge = fabsf(dx) * edge.y - dy * edge.x;
            float cov = 0.5f - LV_MAX(d_ell, d_edge);
            if (dy > -2 && cov > 0) {                       /* inside the fan */
                rgbf_t in = c_sc;
                mix(&in, c_dim, 0.18f * (1 - rho) * (1 - rho));          /* faint glow at the apex */
                for (int i = 0; i < 7; i++) {
                    float along = dx * sp[i].x + dy * sp[i].y, perp = fabsf(dx * sp[i].y - dy * sp[i].x);
                    bool major = (i & 1) || i == 3;
                    if (along > (major ? 22.0f : 75.0f)) mix(&in, c_dim, line_cov(perp, 1.0f) * (major ? 1.0f : 0.6f));
                }
                for (int k = 1; k < SCOPE_RANGE_M; k++)
                    mix(&in, k % 2 ? c_dim : c_grid, line_cov(fabsf(rho - (float)k / SCOPE_RANGE_M) / grad, k % 2 ? 1.0f : 1.2f));
                mix(&o, in, cov > 1 ? 1 : cov);
            }
            if (dy > 0) {                                   /* the brightest lines straddle the boundary */
                if (d_edge < 1.5f) mix(&o, c_hi, line_cov(fabsf(d_ell), 1.6f));
                if (d_ell < 1.5f) mix(&o, c_hi, line_cov(fabsf(d_edge), 1.6f));
            }
            bg[y * UI_W + x] = sc_dither565((int)o.r, (int)o.g, (int)o.b, x, y);
        }
    }
    return bg;
}

#endif

/* ---------- target glows ---------- */

#if UI_HAVE_ASSETS && defined(IMG_BLIP_SIZE)

void sc_blips_create(void) {}
const lv_image_dsc_t *sc_blip(bool moving) { return moving ? &img_blip_moving : &img_blip_still; }
int sc_blip_size(void) { return IMG_BLIP_SIZE; }

#else

#define GS 43                                               /* sprite side, centred on (21, 21) */
static uint8_t glow_px[2][GS * GS * 3];
static lv_image_dsc_t glow[2];

void sc_blips_create(void)
{
    static const uint8_t M[16] = {0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5};
    for (int k = 0; k < 2; k++) {                           /* 0 still (ring), 1 moving (centre) */
        lv_color_t c = k ? C_MOVING : C_PHOSPHOR;
        uint16_t c565 = (uint16_t)((c.red >> 3) << 11 | (c.green >> 2) << 5 | c.blue >> 3);
        uint16_t *rgb = (uint16_t *)glow_px[k];
        uint8_t *a8 = glow_px[k] + GS * GS * 2;
        for (int y = 0; y < GS; y++) {
            for (int x = 0; x < GS; x++) {
                float dx = (x - GS / 2) * 1.0545f, dy = (float)(y - GS / 2);  /* round on the glass */
                float r = sqrtf(dx * dx + dy * dy), d = k ? r / 7.0f : (r - 7.0f) / 4.5f;
                float a = 255.0f * expf(-d * d) * (r < 20.0f ? 1.0f : LV_MAX(0.0f, (21.5f - r) / 1.5f));
                a += (M[(y & 3) * 4 + (x & 3)] - 7.5f) * 0.5f;
                rgb[y * GS + x] = c565;
                a8[y * GS + x] = (uint8_t)LV_CLAMP(0, (int)a, 255);
            }
        }
        glow[k].header.magic = LV_IMAGE_HEADER_MAGIC;
        glow[k].header.cf = LV_COLOR_FORMAT_RGB565A8;
        glow[k].header.w = GS;
        glow[k].header.h = GS;
        glow[k].header.stride = GS * 2;
        glow[k].data_size = sizeof glow_px[k];
        glow[k].data = glow_px[k];
    }
}

const lv_image_dsc_t *sc_blip(bool moving) { return &glow[moving ? 1 : 0]; }
int sc_blip_size(void) { return GS; }

#endif
