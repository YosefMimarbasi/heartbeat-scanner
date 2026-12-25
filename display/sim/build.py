"""Build the browser simulator: LVGL + ui/ + model/ + sim/sim_main.c -> sim/web/sim.wasm.

The UI is the same C code that will run on the ESP32-S3; here it is compiled to WebAssembly
(wasm32-wasi reactor) with zig cc and rendered in RGB565, exactly as the 800x480 panel shows it.

Run:  python display/sim/build.py              (incremental)
      python display/sim/build.py --clean      (rebuild everything)
      python display/sim/build.py --skip ui/scr_radar.c   (leave a file out; weak stubs fill in)
      SIM_TAG=radar python display/sim/build.py  (private build -> sim/web/sim-radar.wasm, load it
                                                  with index.html?wasm=sim-radar.wasm)
LVGL objects are shared in build/wasm/lvgl (lv_conf.h is frozen); project objects are per tag.
"""

import concurrent.futures as cf
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent          # display/
LV = ROOT / "third_party" / "lvgl"
TAG = os.environ.get("SIM_TAG", "main")
OUT_LV = ROOT / "build" / "wasm" / "lvgl"
OUT = ROOT / "build" / "wasm" / TAG
WASM = ROOT / "sim" / "web" / ("sim.wasm" if TAG == "main" else f"sim-{TAG}.wasm")
sys.path.insert(0, str(ROOT / "tools"))
import fetch_lvgl      # noqa: E402
import toolchain      # noqa: E402

ZIG = toolchain.zig_cmd()      # env ZIG, zig on PATH, python -m ziglang, local venv

SRC_DIRS = [LV / "src", ROOT / "ui", ROOT / "model"]
EXTRA = [ROOT / "sim" / "sim_main.c"]
OWN_HDR_DIRS = [ROOT / "ui", ROOT / "model", ROOT / "sim"]

CFLAGS = [
    "-target", "wasm32-wasi", "-O2", "-g0",
    "-DLV_CONF_INCLUDE_SIMPLE", "-DUI_SIM=1", "-DUI_TICK_MS=1",
    f"-I{ROOT / 'sim'}", f"-I{LV}", f"-I{ROOT}", f"-I{ROOT / 'ui'}", f"-I{ROOT / 'model'}",
    "-ffunction-sections", "-fdata-sections",
    "-Wall", "-Wno-unused-function", "-Wno-unused-variable", "-Wno-unused-but-set-variable",
]
LDFLAGS = [
    "-target", "wasm32-wasi", "-mexec-model=reactor", "-O2",
    "-Wl,-z,stack-size=1048576", "-Wl,--gc-sections", "-Wl,--initial-memory=33554432",
]


def sources():
    """Every .c under SRC_DIRS, except anything in a tests/ folder (native test programs
    with their own main(), e.g. model/tests/*.c) which never belongs in the wasm."""
    out = []
    for d in SRC_DIRS:
        if d.exists():
            out += [p for p in d.rglob("*.c") if "tests" not in p.relative_to(d).parts[:-1]]
    return out + [p for p in EXTRA if p.exists()]


def obj_for(src):
    rel = src.relative_to(ROOT) if ROOT in src.parents else pathlib.Path(src.name)
    base = OUT_LV if LV in src.parents else OUT
    return base / (str(rel).replace(os.sep, "__").replace("/", "__") + ".o")


def newest_header():
    t = (ROOT / "sim" / "lv_conf.h").stat().st_mtime
    for d in OWN_HDR_DIRS:
        for h in d.rglob("*.h"):
            t = max(t, h.stat().st_mtime)
    return t


def compile_one(src, defs):
    obj = obj_for(src)
    cmd = [*ZIG, "cc", *CFLAGS, *defs, "-c", str(src), "-o", str(obj)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return src, r.returncode, (r.stdout + r.stderr).strip()


def main():
    if not ZIG:
        print("zig not found: set ZIG=/path/to/zig, or pip install ziglang")
        return 1
    if not fetch_lvgl.ensure():
        print("LVGL missing and could not be fetched (need git + network)")
        return 1
    if "--clean" in sys.argv:
        for d in (OUT, OUT_LV):
            if d.exists():
                shutil.rmtree(d)
    OUT.mkdir(parents=True, exist_ok=True)
    OUT_LV.mkdir(parents=True, exist_ok=True)
    skip = {str((ROOT / a).resolve()) for i, a in enumerate(sys.argv) if i and sys.argv[i - 1] == "--skip"}
    defs = []
    if (ROOT / "ui" / "fonts" / "ui_fonts.h").exists():
        defs.append("-DUI_CUSTOM_FONTS=1")
    if (ROOT / "ui" / "assets" / "ui_assets.h").exists():
        defs.append("-DUI_HAVE_ASSETS=1")
    hdr_t = newest_header()
    srcs = [s for s in sources() if str(s.resolve()) not in skip]
    todo = []
    for s in srcs:
        o = obj_for(s)
        own = LV not in s.parents
        if not o.exists() or o.stat().st_mtime < s.stat().st_mtime or (own and o.stat().st_mtime < hdr_t) \
                or (not own and o.stat().st_mtime < (ROOT / "sim" / "lv_conf.h").stat().st_mtime):
            todo.append(s)
    t0 = time.time()
    errors = 0
    with cf.ThreadPoolExecutor(max_workers=max(4, (os.cpu_count() or 8))) as ex:
        for src, rc, msg in ex.map(lambda s: compile_one(s, defs), todo):
            if rc != 0:
                errors += 1
                print(f"ERROR {src.relative_to(ROOT)}\n{msg}\n")
            elif msg and LV not in src.parents:
                print(f"warn  {src.relative_to(ROOT)}\n{msg}\n")
    print(f"compiled {len(todo)}/{len(srcs)} files in {time.time() - t0:.1f}s, {errors} errors")
    if errors:
        return 1
    objs = [str(obj_for(s)) for s in srcs]
    rsp = OUT / "link.rsp"
    rsp.write_text("\n".join(f'"{o}"' for o in objs).replace("\\", "/"), encoding="utf-8")
    WASM.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([*ZIG, "cc", *LDFLAGS, f"@{rsp}", "-o", str(WASM)], capture_output=True, text=True)
    if r.returncode:
        print("LINK ERROR\n" + r.stdout + r.stderr)
        return 1
    print(f"linked {WASM.relative_to(ROOT)} ({WASM.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
