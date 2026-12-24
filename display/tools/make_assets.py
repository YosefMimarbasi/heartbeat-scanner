"""Bake the tactical radar's static graphics into LVGL 9 images for the 800x480 RGB565 panel.

LVGL 9 cannot dither, and dark greens quantise hard in RGB565 (green in steps of 4, red/blue of 8),
so everything soft is rendered here at float precision and Floyd-Steinberg dithered to RGB565.

  img_scope_bg     800x480 RGB565, opaque, no text: the scope's static layers. Fan, range rings (true
                   ellipses: the panel's pixels are 1.0545:1), spokes, bearing ticks, range ticks,
                   phosphor bloom, apex glow and vignette. Geometry is read from ui/radar_geom.h and
                   colours from ui/ui_theme.h, so re-run this after changing either.
  img_blip_moving  RGB565A8 glow under a moving target's filled dot (C_MOVING, centre-peaked).
  img_blip_still   RGB565A8 glow for a still target's hollow ring (C_PHOSPHOR, peaks on the ring, dark
                   centre so the ring still reads as hollow). Square images; the glow is round on the glass.

LVGL blends RGB565A8 with only 5 bits of alpha ((a + 4) >> 3), so the glows' alpha planes carry
threshold noise of ~2 blender steps (enough to survive being drawn at partial opa).

Run:  C:/Users/ymima/tools/cadvenv/Scripts/python.exe display/tools/make_assets.py [--install]
Stages into display/build/assets_tmp (C files + PNGs of exactly what the panel shows); --install
copies the images into ui/assets, then writes ui/assets/ui_assets.h last.
"""

import argparse
import math
import pathlib
import re
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent          # display/
UI = ROOT / "ui"
STAGE = ROOT / "build" / "assets_tmp"
DEST = UI / "assets"

BLIP_SIZE = 43                  # square and odd: a dot at a pixel centre sits exactly in the middle
BLIP_RING_PX = 7.0              # still target's hollow ring radius (spec: ~14 px ring)
BLIP_PEAK = 0.85                # baked at flare strength: draw at opa ~120 normally, 255 on the beam flare
SS = 3                          # supersamples per axis for the vector layers


# ---------------------------------------------------------------- shared headers -> numbers / colours
def read_defines(path):
    txt = path.read_text(encoding="utf-8")
    nums = {m.group(1): float(m.group(2)) for m in re.finditer(r"#define\s+(\w+)\s+(-?\d+(?:\.\d+)?)\b", txt)}
    cols = {m.group(1): np.array([int(m.group(2)[i:i + 2], 16) for i in (0, 2, 4)], np.float64)
            for m in re.finditer(r"#define\s+(\w+)\s+lv_color_hex\(0x([0-9A-Fa-f]{6})\)", txt)}
    return nums, cols


def trunc565(c):
    """What LVGL shows for lv_color_hex(c) on RGB565 (it truncates)."""
    return np.array([int(c[0]) & 0xF8, int(c[1]) & 0xFC, int(c[2]) & 0xF8], np.float64)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- dithering
def fs565(rgb):
    """Serpentine Floyd-Steinberg to RGB565. Exact theme colours stay flat; gradients get fine dither."""
    h, w, _ = rgb.shape
    lim, stp = (248.0, 252.0, 248.0), (8.0, 4.0, 8.0)
    q = np.zeros((3, h, w), np.uint16)
    carry = [[0.0] * (w + 2) for _ in range(3)]
    for y in range(h):
        nxt = [[0.0] * (w + 2) for _ in range(3)]
        d = -1 if y & 1 else 1
        xs = range(w - 1, -1, -1) if d < 0 else range(w)
        for c in range(3):
            s, top = stp[c], lim[c]
            kmax = int(top / s)
            row = [min(max(v, 0.0), top) for v in rgb[y, :, c].tolist()]
            cc, nb, qc = carry[c], nxt[c], [0] * w
            for x in range(w):
                row[x] += cc[x + 1]
            for x in xs:
                v = row[x]
                k = int(v / s + 0.5) if v > 0 else 0
                if k > kmax:
                    k = kmax
                e = v - k * s
                qc[x] = k
                if 0 <= x + d < w:
                    row[x + d] += e * 0.4375
                nb[x + 1 - d] += e * 0.1875
                nb[x + 1] += e * 0.3125
                nb[x + 1 + d] += e * 0.0625
            q[c, y] = qc
        carry = nxt
    return (q[0] << 11) | (q[1] << 5) | q[2]


def dither_alpha(a, steps):
    """8-bit alpha + interleaved-gradient threshold noise of `steps` LVGL blender steps (8/255)."""
    h, w = a.shape
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    n = np.mod(52.9829189 * np.mod(0.06711056 * x + 0.00583715 * y, 1.0), 1.0)
    out = np.clip(np.round((a + (n - 0.5) * (8 / 255) * steps) * 255), 0, 255)
    out[a < 1 / 1024] = 0
    return out.astype(np.uint8)


def gblur(img, sigma):
    r = int(3 * sigma + 0.5)
    k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * sigma * sigma))
    k /= k.sum()
    out = img
    for axis in (0, 1):
        pad = [(0, 0)] * img.ndim
        pad[axis] = (r, r)
        p = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        for i, kv in enumerate(k):
            sl = [slice(None)] * img.ndim
            sl[axis] = slice(i, i + out.shape[axis])
            acc += kv * p[tuple(sl)]
        out = acc
    return out


# ---------------------------------------------------------------- the scope background
def scope_bg(g, col, W, H):
    AX, AY, RNG = g["SCOPE_APEX_X"], g["SCOPE_APEX_Y"], g["SCOPE_RANGE_M"]
    kx, ky = g["SCOPE_R_X"] / RNG, g["SCOPE_R_Y"] / RNG               # px per metre, x and y
    fov = math.radians(g["SCOPE_FOV_HALF_DEG"])
    step = g["SCOPE_RING_STEP_M"]
    Y, X = np.mgrid[0:H, 0:W].astype(np.float64)                     # pixel centres at integers (LVGL)
    offs = [(i + 0.5) / SS - 0.5 for i in range(SS)]

    def vdir(th):                                                      # px per metre along bearing th
        return kx * math.sin(th), -ky * math.cos(th)

    def edge_sd(x, y, th):                                             # px to the edge line, + inside
        vx, vy = vdir(th)
        n = math.hypot(vx, vy)
        s = (vx * (y - AY) - vy * (x - AX)) / n
        return s if vx < 0 else -s

    def ell_sd(x, y, r_m):                                             # px to the range ellipse, + outside
        a, b = kx * r_m, ky * r_m
        dx, dy = x - AX, y - AY
        rho = np.sqrt((dx / a) ** 2 + (dy / b) ** 2)
        grad = np.sqrt((dx / (a * a)) ** 2 + (dy / (b * b)) ** 2) / np.maximum(rho, 1e-9)
        return (rho - 1) / np.maximum(grad, 1e-9)

    def seg_d(x, y, p0, p1):
        vx, vy = p1[0] - p0[0], p1[1] - p0[1]
        t = np.clip(((x - p0[0]) * vx + (y - p0[1]) * vy) / (vx * vx + vy * vy), 0, 1)
        return np.hypot(x - (p0[0] + t * vx), y - (p0[1] + t * vy))

    def at(th, r_m):
        vx, vy = vdir(th)
        return AX + vx * r_m, AY + vy * r_m

    def line(d, w):                                                    # coverage of a w px line
        return np.clip((w / 2 - np.abs(d)) * SS + 0.5, 0, 1)

    def inside(sd):                                                    # coverage of sd > 0
        return np.clip(sd * SS + 0.5, 0, 1)

    def cover(fn):
        acc = np.zeros((H, W))
        for oy in offs:
            for ox in offs:
                acc += fn(X + ox, Y + oy)
        return acc / (SS * SS)

    wedge = lambda x, y: np.minimum(edge_sd(x, y, -fov), edge_sd(x, y, fov))  # noqa: E731
    fan = cover(lambda x, y: inside(np.minimum(wedge(x, y), -ell_sd(x, y, RNG))))

    edge_col = col["C_GRID"] * 0.75 + col["C_PHOSPHOR"] * 0.25
    layers = []                                                        # (coverage, colour, intensity)
    rings = [k * step for k in range(1, int(round(RNG / step)) + 1)]
    for r in rings:
        major = abs(r - RNG) < 1e-6 or round(r) % 2 == 0
        outer = abs(r - RNG) < 1e-6
        w = 1.6 if outer else 1.0
        c = edge_col if outer else (col["C_GRID"] if major else col["C_GRID_DIM"])
        layers.append((cover(lambda x, y, r=r, w=w: line(ell_sd(x, y, r), w) * inside(wedge(x, y))),
                       c, 1.0 if outer or not major else 0.85))
    for deg, r0, inten in ((0, 0.3, 1.0), (30, 0.3, 1.0), (-30, 0.3, 1.0),
                           (15, 1.0, 0.55), (-15, 1.0, 0.55), (45, 1.0, 0.55), (-45, 1.0, 0.55)):
        th = math.radians(deg)
        layers.append((cover(lambda x, y, p0=at(th, r0), p1=at(th, RNG): line(seg_d(x, y, p0, p1), 1.0)),
                       col["C_GRID_DIM"], inten))
    for deg in range(-int(g["SCOPE_FOV_HALF_DEG"]) + 5, int(g["SCOPE_FOV_HALF_DEG"]), 5):   # bearing ticks
        th = math.radians(deg)
        big = deg % 15 == 0
        n = math.hypot(*vdir(th))
        ln = (9.0 if big else 5.0) / n
        layers.append((cover(lambda x, y, p0=at(th, RNG - ln), p1=at(th, RNG): line(seg_d(x, y, p0, p1), 1.0)),
                       col["C_GRID"] if big else col["C_GRID_DIM"], 1.0))
    for k in range(len(rings)):                                                       # half-metre ticks
        yh = AY - ky * (k + 0.5) * step
        layers.append((cover(lambda x, y, yh=yh: line(seg_d(x, y, (AX - 3, yh), (AX + 3, yh)), 1.0)),
                       col["C_GRID_DIM"], 1.0))
    for s in (-1, 1):                                                                  # fan edges
        th = s * fov
        layers.append((cover(lambda x, y, p1=at(th, RNG): line(seg_d(x, y, (AX, AY), p1), 1.6)),
                       edge_col, 1.0))
    # no sensor marker: the apex sits below the screen

    r_m = np.hypot((X - AX) / kx, (AY - Y) / ky)
    img = np.broadcast_to(col["C_BG"], (H, W, 3)).copy()
    interior = (col["C_SCOPE"] * (1.12 - 0.22 * np.clip(r_m / RNG, 0, 1))[..., None]
                + col["C_PHOSPHOR"] * (0.07 * np.exp(-(r_m / 0.9) ** 2))[..., None])
    img = img * (1 - fan[..., None]) + interior * fan[..., None]
    prem, acov = np.zeros((H, W, 3)), np.zeros((H, W))
    for cov, c, inten in layers:
        a = cov * inten
        prem = prem * (1 - a[..., None]) + c * a[..., None]
        acov = acov * (1 - a) + a
    img = img * (1 - acov[..., None]) + prem
    img += gblur(prem, 1.2) * 0.45 + gblur(prem, 5.0) * 0.22                     # phosphor bloom
    vig = 1 - 0.25 * smoothstep(0.6, 1.4, np.hypot((X - W / 2) / (W / 2), (Y - H / 2) / (H / 2)))
    return img * vig[..., None]


# ---------------------------------------------------------------- target glows
def blip(still):
    c = (BLIP_SIZE - 1) / 2
    r_end = c / 1.0545                                                    # the glow ends inside the square
    sub = [(i + 0.5) / 4 - 0.5 for i in range(4)]
    acc = np.zeros((BLIP_SIZE, BLIP_SIZE))
    for oy in sub:
        for ox in sub:
            y, x = np.mgrid[0:BLIP_SIZE, 0:BLIP_SIZE].astype(np.float64)
            r = np.hypot(x + ox - c, (y + oy - c) / 1.0545)                 # glass-round radius, px
            if still:
                a = 0.7 * np.exp(-((r - BLIP_RING_PX) / 2.6) ** 2) + 0.3 * np.exp(-(r / 10.0) ** 2) * smoothstep(2, BLIP_RING_PX, r)
            else:
                a = 0.6 * np.exp(-(r / 5.0) ** 2) + 0.4 * np.exp(-(r / 10.5) ** 2)
            acc += a * (1 - smoothstep(r_end - 4, r_end, r))
    return BLIP_PEAK * acc / 16


def lv_mix(c1, c2, a8):
    """numpy port of LVGL 9.2 lv_color_16_16_mix (how an RGB565A8 image lands on an RGB565 screen)."""
    c1 = c1.astype(np.uint32)
    c2 = np.full_like(c1, c2)
    mix = (a8.astype(np.uint32) + 4) >> 3
    bg = (c2 | (c2 << 16)) & 0x7E0F81F
    fg = (c1 | (c1 << 16)) & 0x7E0F81F
    out = (((((fg - bg) * mix) >> 5) + bg) & 0x7E0F81F)
    out = ((out >> 16) | out) & 0xFFFF
    return np.where(a8 == 255, c1, np.where((a8 == 0) | (c1 == c2), c2, out)).astype(np.uint16)


def png565(v, path, scale=1):
    img = np.stack([(v >> 11) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3], -1).astype(np.uint8)
    im = Image.fromarray(img)
    if scale > 1:
        im = im.resize((v.shape[1] * scale, v.shape[0] * scale), Image.NEAREST)
    im.save(path)


def pack565(c):
    return (int(c[0]) >> 3 << 11) | (int(c[1]) >> 2 << 5) | (int(c[2]) >> 3)


# ---------------------------------------------------------------- C output
HEAD = """/* Generated by display/tools/make_assets.py: do not edit by hand.
 * {comment} */
#include "lvgl.h"

#if defined(__GNUC__)
#define ASSET_ALIGN __attribute__((aligned(4)))   /* LV_DRAW_BUF_ALIGN 4; RGB565 is read as uint16_t */
#else
#define ASSET_ALIGN
#endif
"""


def c_rgb565(name, v, comment):
    h, w = v.shape
    vals = v.ravel().tolist()
    body = ",\n    ".join(",".join(f"0x{x:04x}" for x in vals[i:i + 16]) for i in range(0, len(vals), 16))
    return HEAD.format(comment=comment) + f"""
static const LV_ATTRIBUTE_LARGE_CONST uint16_t {name}_map[] ASSET_ALIGN = {{
    {body}
}};

const lv_image_dsc_t {name} = {{
    .header.magic = LV_IMAGE_HEADER_MAGIC,
    .header.cf = LV_COLOR_FORMAT_RGB565,
    .header.flags = 0,
    .header.w = {w},
    .header.h = {h},
    .header.stride = {w * 2},
    .data_size = sizeof({name}_map),
    .data = (const uint8_t *){name}_map,
}};
"""


def c_rgb565a8(name, v, a8, comment):
    h, w = a8.shape
    data = v.astype("<u2").tobytes() + a8.tobytes()
    body = ",\n    ".join(", ".join(f"0x{b:02x}" for b in data[i:i + 24]) for i in range(0, len(data), 24))
    return HEAD.format(comment=comment) + f"""
static const LV_ATTRIBUTE_LARGE_CONST uint8_t {name}_map[] ASSET_ALIGN = {{
    {body}
}};

const lv_image_dsc_t {name} = {{
    .header.magic = LV_IMAGE_HEADER_MAGIC,
    .header.cf = LV_COLOR_FORMAT_RGB565A8,
    .header.flags = 0,
    .header.w = {w},
    .header.h = {h},
    .header.stride = {w * 2},
    .data_size = sizeof({name}_map),
    .data = {name}_map,
}};
"""


HEADER = """/* Generated by display/tools/make_assets.py: do not edit by hand.
 * Pre-dithered images for the tactical radar (LVGL 9 cannot dither on RGB565). */
#pragma once
#include "lvgl.h"

/* Full-screen scope background, {W} x {H} RGB565, opaque, no text. Bakes the fan, range rings
 * (ellipses), spokes, 5 deg bearing ticks inside the outer ring, half-metre ticks on the 0 deg spoke,
 * phosphor bloom, apex glow and vignette, all from radar_geom.h.
 * Show it once as an lv_image at (0, 0) under everything; redraws of small areas copy from it. */
LV_IMAGE_DECLARE(img_scope_bg);
#define IMG_SCOPE_BG_W {W}
#define IMG_SCOPE_BG_H {H}

/* Target glows, IMG_BLIP_SIZE square, RGB565A8 (colour plane, then A8), glow round on the glass and
 * centred on pixel ((SIZE - 1) / 2, (SIZE - 1) / 2): draw at (dot_x - (IMG_BLIP_SIZE - 1) / 2,
 * dot_y - (IMG_BLIP_SIZE - 1) / 2), under the dot. Baked at flare strength:
 * use opa ~120 normally and up to 255 for the beam flare.
 *   img_blip_moving: C_MOVING, centre-peaked (under the filled dot).
 *   img_blip_still:  C_PHOSPHOR, peaks on a ring of radius IMG_BLIP_RING px with a dark centre, so the
 *                    ~14 px hollow ring stays hollow. */
LV_IMAGE_DECLARE(img_blip_moving);
LV_IMAGE_DECLARE(img_blip_still);
#define IMG_BLIP_SIZE  {BS}
#define IMG_BLIP_RING  {RING}
"""


def compile_check(files):
    sys.path.insert(0, str(ROOT / "sim"))
    import build  # noqa: E402  (the simulator's compiler + flags)
    for c in files:
        r = subprocess.run([str(build.ZIG), "cc", *build.CFLAGS, "-c", str(c), "-o", str(STAGE / "check.o")],
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"{c.name} does not compile:\n{r.stdout}{r.stderr}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--only", choices=["bg", "blips"], help="stage/install just one group")
    args = ap.parse_args()
    if args.install and args.only:
        raise SystemExit("--install needs every image (ui_assets.h declares them all); drop --only")
    STAGE.mkdir(parents=True, exist_ok=True)
    g, _ = read_defines(UI / "radar_geom.h")
    t, col = read_defines(UI / "ui_theme.h")
    W, H = int(t["UI_W"]), int(t["UI_H"])
    files = {}

    if args.only in (None, "bg"):
        bg = fs565(scope_bg(g, col, W, H))
        png565(bg, STAGE / "preview_scope_bg.png")
        files["img_scope_bg"] = c_rgb565("img_scope_bg", bg, f"Scope background {W} x {H} RGB565 (see ui_assets.h).")

    if args.only in (None, "blips"):
        scope = pack565(col["C_SCOPE"])
        for name, key, still in (("img_blip_moving", "C_MOVING", False), ("img_blip_still", "C_PHOSPHOR", True)):
            a8 = dither_alpha(blip(still), steps=2.0)
            v = np.full(a8.shape, pack565(trunc565(col[key])), np.uint16)
            files[name] = c_rgb565a8(name, v, a8, f"{'Still' if still else 'Moving'} target glow, {key}.")
            png565(np.concatenate([lv_mix(v, scope, a8), lv_mix(v, scope, (a8.astype(np.uint32) * 120 // 255)
                                                                         .astype(np.uint8))], 1),
                   STAGE / f"preview_{name}.png", 6)

    for name, src in files.items():
        (STAGE / f"{name}.c").write_text(src, encoding="utf-8")
    header = HEADER.format(W=W, H=H, BS=BLIP_SIZE, RING=int(BLIP_RING_PX))
    (STAGE / "ui_assets.h").write_text(header, encoding="utf-8")
    compile_check([STAGE / f"{n}.c" for n in files])
    print(f"staged + compiled: {', '.join(files)} in {STAGE}")

    if args.install:
        DEST.mkdir(parents=True, exist_ok=True)
        for name in files:
            shutil.copy(STAGE / f"{name}.c", DEST / f"{name}.c")
        for old in DEST.glob("img_*.c"):                              # images this script no longer makes
            if old.stem not in files:
                old.unlink()
                print(f"removed {old.name}")
        shutil.copy(STAGE / "ui_assets.h", DEST / "ui_assets.h")     # last
        print(f"installed into {DEST}")


if __name__ == "__main__":
    main()
