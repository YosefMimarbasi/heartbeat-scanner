"""Generate the HUD fonts (LVGL 9 C files) for the 800x480 RGB565 tactical radar.

Fonts (display/tools/fonts/, licences alongside):
  Liberation Serif Regular + Bold (OFL 1.1)   all HUD text: metric-compatible with Times New Roman
  JetBrains Mono Medium + Bold (OFL 1.1)      only the symbols Liberation lacks (some arrows, shapes)
  Lucide icons 1.94 (ISC)                     ICON_* glyphs, merged into every HUD font

Liberation's digits share one advance (tabular). Its GPOS is dropped and its legacy kern table kept minus
every pair touching a digit or number punctuation, so letters stay kerned and numbers never jiggle. The
Lucide icons move down 0.15 em (centred on the cap height) with 1.1 em of advance, so ICON_* work inline.
4 bpp anti-aliasing, uncompressed (fastest to draw), Montserrat fallback for LV_SYMBOL_*.
The older F_* names (F_BODY, F_ICON_L, ...) stay defined as aliases of the nearest HUD font.

Run (fontTools is in this venv; needs node + lv_font_conv 1.5.3 installed in display/build/fonts_tmp,
`npm install lv_font_conv@1.5.3` there):
  C:/Users/ymima/tools/zigvenv/Scripts/python.exe display/tools/make_fonts.py            # stage + check
  C:/Users/ymima/tools/zigvenv/Scripts/python.exe display/tools/make_fonts.py --install  # into ui/fonts
Staging goes to display/build/fonts_tmp/out. --install copies the fonts, removes font files it no
longer generates, and writes ui/fonts/ui_fonts.h last.
"""

import pathlib
import re
import shutil
import subprocess
import sys

from fontTools.ttLib import TTFont

ROOT = pathlib.Path(__file__).resolve().parent.parent           # display/
SRC = ROOT / "tools" / "fonts"
TMP = ROOT / "build" / "fonts_tmp"
LV_FONT_CONV = TMP / "node_modules" / "lv_font_conv" / "lv_font_conv.js"
DERIVED = TMP / "derived"
OUT = TMP / "out"
DEST = ROOT / "ui" / "fonts"

TEXT_RANGE = "0x20-0x7E"
HUD_SYMBOLS = "°·–—…±µ≥≤×↑↓→←" + "".join(chr(c) for c in (      # from Liberation, else JetBrains Mono
    0x2022, 0x2194, 0x2195, 0x2196, 0x2197, 0x2198, 0x2199,          # bullet, more arrows
    0x25CF, 0x25CB, 0x25C9, 0x25CE, 0x25A0, 0x25A1,                  # filled/hollow circle, fisheye, bullseye, squares
    0x25B2, 0x25B3, 0x25B4, 0x25B5, 0x25B6, 0x25B7, 0x25B8,          # triangles up / right
    0x25BC, 0x25BD, 0x25BE, 0x25C0, 0x25C1, 0x25C2,                  # triangles down / left
    0x2715, 0x2713, 0x2248, 0x2206))                                 # x mark, check, approx, increment

# name, text ttf, symbol-fill ttf, size, montserrat fallback, macro. 2 px above the old mono sizes:
# Times' x-height is smaller, so this keeps the reading size.
FONTS = [
    ("font_hud_14",  "LiberationSerif-Regular.ttf", "JetBrainsMono-Medium.ttf", 14, "lv_font_montserrat_14", "F_HUD_XS"),
    ("font_hud_16",  "LiberationSerif-Regular.ttf", "JetBrainsMono-Medium.ttf", 16, "lv_font_montserrat_16", "F_HUD_S"),
    ("font_hud_18",  "LiberationSerif-Regular.ttf", "JetBrainsMono-Medium.ttf", 18, "lv_font_montserrat_16", "F_HUD_M"),
    ("font_hud_22b", "LiberationSerif-Bold.ttf",    "JetBrainsMono-Bold.ttf",   22, "lv_font_montserrat_20", "F_HUD_L"),
    ("font_hud_34b", "LiberationSerif-Bold.ttf",    "JetBrainsMono-Bold.ttf",   34, "lv_font_montserrat_32", "F_HUD_XL"),
]
NUM_CHARS = "0123456789.,:;-+%/ \u2013\u2212\u00B0\u00B7"    # no kerning pair may touch these
# names ui_theme.h's fallback block defines; kept so any code using them still builds
ALIASES = [("F_MONO", "F_HUD_S"), ("F_CAPTION", "F_HUD_XS"), ("F_LABEL", "F_HUD_S"), ("F_BODY", "F_HUD_M"),
           ("F_TITLE", "F_HUD_L"), ("F_H2", "F_HUD_L"), ("F_H1", "F_HUD_XL"),
           ("F_ICON_M", "F_HUD_L"), ("F_ICON_L", "F_HUD_XL")]

# Lucide 1.94 codepoints, from lucide-static font/codepoints.json (checked, not guessed)
ICONS = [
    ("ICON_HEART", "heart", 0xE0F2), ("ICON_PULSE", "heart-pulse", 0xE36E), ("ICON_BREATH", "wind", 0xE1B0),
    ("ICON_RADAR", "radar", 0xE497), ("ICON_SETTINGS", "settings", 0xE154),
    ("ICON_PERSON", "person-standing", 0xE21E), ("ICON_MOVE", "footprints", 0xE3B9),
    ("ICON_RULER", "ruler", 0xE14B), ("ICON_PAUSE", "pause", 0xE12E), ("ICON_PLAY", "play", 0xE13C),
    ("ICON_TIMER", "timer", 0xE1E0), ("ICON_USB", "usb", 0xE356), ("ICON_LINK_OFF", "unplug", 0xE45D),
    ("ICON_CHECK", "check", 0xE06C), ("ICON_CLOSE", "x", 0xE1B2), ("ICON_INFO", "info", 0xE0F9),
    ("ICON_SIGNAL", "signal", 0xE25F), ("ICON_TARGET", "crosshair", 0xE0AC),
    ("ICON_CHEVRON", "chevron-right", 0xE06F), ("ICON_RESET", "rotate-ccw", 0xE148),
    ("ICON_ACTIVITY", "activity", 0xE038), ("ICON_MEASURE", "scan-heart", 0xE63A),
    ("ICON_SLIDERS", "sliders-horizontal", 0xE29A), ("ICON_GAUGE", "gauge", 0xE1BF),
    ("ICON_WAVES", "waves", 0xE283), ("ICON_NOBODY", "user-x", 0xE1A3), ("ICON_WARN", "triangle-alert", 0xE193),
    ("ICON_CHECK_CIRCLE", "circle-check", 0xE226), ("ICON_SIGNAL_0", "signal-zero", 0xE263),
    ("ICON_SIGNAL_1", "signal-low", 0xE261), ("ICON_SIGNAL_2", "signal-medium", 0xE262),
    ("ICON_SIGNAL_3", "signal-high", 0xE260), ("ICON_TREND_UP", "trending-up", 0xE191),
    ("ICON_TREND_DOWN", "trending-down", 0xE190), ("ICON_MINUS", "minus", 0xE11C),
    ("ICON_POWER", "power", 0xE140), ("ICON_STOP", "circle-stop", 0xE083), ("ICON_HAND", "hand", 0xE1D7),
    ("ICON_SCAN", "scan-line", 0xE258), ("ICON_REFRESH", "refresh-cw", 0xE145),
    ("ICON_USERS", "users", 0xE1A4), ("ICON_USER", "user", 0xE19F), ("ICON_LOCATE", "locate-fixed", 0xE1DB),
    ("ICON_EYE_OFF", "eye-off", 0xE0BB), ("ICON_WIFI_OFF", "wifi-off", 0xE1AF), ("ICON_TOWER", "radio-tower", 0xE404),
]
ICON_DROP = 150        # font units (of 1000) the icons move down: centred on the cap height
ICON_ADV = 1100        # icon advance (of 1000): a little air either side


def text_ttf(src):
    """Liberation minus GPOS/GSUB, its kern table minus every pair touching a digit. Returns path, cmap."""
    f = TTFont(SRC / src)
    cmap = f.getBestCmap()
    adv = {f["hmtx"][cmap[ord(d)]][0] for d in "0123456789"}
    assert len(adv) == 1, f"{src}: digits are not tabular {adv}"
    for tag in ("GPOS", "GSUB", "GDEF"):           # lv_font_conv then reads kerning from 'kern'
        if tag in f:
            del f[tag]
    num = {cmap[ord(c)] for c in NUM_CHARS if ord(c) in cmap}
    kt = f["kern"].kernTables[0].kernTable
    for pair in [k for k in kt if k[0] in num or k[1] in num]:
        del kt[pair]
    out = DERIVED / src.replace(".ttf", "-hud.ttf")
    f.save(out)
    return out, cmap


def hud_icons_ttf():
    """Lucide without its ligature tables (they trip lv_font_conv), re-spaced to sit inline in text."""
    f = TTFont(SRC / "lucide.ttf")
    for tag in ("GSUB", "GPOS", "GDEF"):
        if tag in f:
            del f[tag]
    glyf = f["glyf"]
    shift = (ICON_ADV - 1000) // 2
    for name in f.getGlyphOrder():
        g = glyf[name]
        simple = g.numberOfContours > 0                 # composites follow their (moved) parts
        if simple:
            g.coordinates.translate((shift, -ICON_DROP))
        f["hmtx"][name] = (ICON_ADV, f["hmtx"][name][1] + (shift if simple else 0))
    out = DERIVED / "lucide-hud.ttf"
    f.save(out)
    return out


def conv(name, text, cmap, fill, size, fallback, icons_ttf):
    """One lv_font_conv run (through node directly, so nothing mangles the arguments). Symbols the
    text font lacks come from `fill`."""
    have = sorted({ord(c) for c in HUD_SYMBOLS if ord(c) in cmap})
    lack = sorted({ord(c) for c in HUD_SYMBOLS if ord(c) not in cmap})
    syms = ",".join(f"0x{c:X}" for c in have)
    icons = ",".join(f"0x{cp:X}" for _m, _i, cp in ICONS)
    out = OUT / f"{name}.c"
    fill_block = ["--font", str(SRC / fill), "-r", ",".join(f"0x{c:X}" for c in lack)] if lack else []
    cmd = ["node", str(LV_FONT_CONV), "--font", str(text), "-r", f"{TEXT_RANGE},{syms}", *fill_block,
           "--font", str(icons_ttf), "-r", icons, "--autohint-off",
           "--size", str(size), "--bpp", "4", "--format", "lvgl", "--no-compress", "--lv-include", "lvgl.h",
           "--lv-font-name", name, "--lv-fallback", fallback, "-o", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"lv_font_conv failed for {name}:\n{r.stdout}{r.stderr}")
    return out


def utf8_escape(cp):
    return "".join(f"\\x{b:02X}" for b in chr(cp).encode("utf-8"))


def write_header(path):
    lines = ["/* Generated by display/tools/make_fonts.py: do not edit by hand. */", "#pragma once",
             '#include "lvgl.h"', ""]
    lines += [f"LV_FONT_DECLARE({name})" for name, *_ in FONTS]
    lines += ["",
              "/* HUD: Liberation Serif, Times New Roman metrics (Regular 14/16/18, Bold 22/34), tabular digits.",
              " * ASCII, ° · – — … ± µ ≥ ≤ ×, arrows",
              " * ← ↑ → ↓ ↔ ↕ ↖ ↗ ↘ ↙, • ● ○ ◉ ◎ ■ □, triangles ▲ △ ▴ ▵ ▶ ▷ ▸ ▼ ▽ ▾ ◀ ◁ ◂, ✕ ✓ ≈ ∆.",
              " * Every ICON_* renders inline. LV_SYMBOL_* come from the Montserrat fallback. */"]
    for name, ttf, _fill, size, _fb, macro in FONTS:
        lines.append(f"#define {macro:<9} (&{name})   /* {ttf[:-4]} {size} px */")
    lines += ["", "/* older names (ui_theme.h fallback block) mapped to the nearest HUD font */"]
    lines += [f"#define {alias:<9} {target}" for alias, target in ALIASES]
    lines += ["", "/* Lucide icon glyphs (UTF-8), usable in any F_HUD_* font */"]
    lines += [f'#define {macro:<17} "{utf8_escape(cp)}"   /* {icon} U+{cp:04X} */' for macro, icon, cp in ICONS]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def compile_check(files, header_dir):
    sys.path.insert(0, str(ROOT / "sim"))
    import build  # noqa: E402  (the simulator's compiler + flags)
    for c in files:
        r = subprocess.run([str(build.ZIG), "cc", *build.CFLAGS, "-DUI_CUSTOM_FONTS=1", f"-I{header_dir}",
                            "-c", str(c), "-o", str(TMP / "check.o")], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"{c.name} does not compile; nothing installed:\n{r.stdout}{r.stderr}")


def main():
    DERIVED.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    icons_ttf = hud_icons_ttf()
    made = []
    texts = {}
    for name, ttf, fill, size, fallback, _macro in FONTS:
        if ttf not in texts:
            texts[ttf] = text_ttf(ttf)
        made.append(conv(name, *texts[ttf], fill, size, fallback, icons_ttf))
        txt = made[-1].read_text(encoding="utf-8")
        lh, bl = re.search(r"\.line_height = (\d+)", txt).group(1), re.search(r"\.base_line = (\d+)", txt).group(1)
        print(f"{name}: line_height {lh}, base_line {bl}, digits {size / 2:.1f} px")
    stage = TMP / "stage"
    (stage / "fonts").mkdir(parents=True, exist_ok=True)
    write_header(stage / "fonts" / "ui_fonts.h")
    print(f"generated {len(made)} fonts, {sum(p.stat().st_size for p in made) / 1024:.0f} KB of C")
    compile_check(made, stage)
    print("all font files compile")

    if "--install" in sys.argv:
        DEST.mkdir(parents=True, exist_ok=True)
        for p in made:
            shutil.copy(p, DEST / p.name)
        keep = {p.name for p in made}
        for old in DEST.glob("font_*.c"):                # fonts this script no longer makes
            if old.name not in keep:
                old.unlink()
                print(f"removed {old.name}")
        write_header(DEST / "ui_fonts.h")                # last: the build keys custom fonts on this file
        print(f"installed into {DEST}")


if __name__ == "__main__":
    main()
