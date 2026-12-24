"""Build the tactical specimen (tools/specimen/specimen.c) against the INSTALLED ui/fonts and ui/assets,
into sim/web/sim-assets-spec.wasm, without compiling ui/*.c or model/*.c (it stubs the radar API).
View: http://127.0.0.1:8766/sim/web/index.html?wasm=sim-assets-spec.wasm&bare=1"""
import os
import pathlib
import sys

os.environ["SIM_TAG"] = "assets-spec"
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))
import build  # noqa: E402


def sources():
    return (list((build.LV / "src").rglob("*.c")) + [ROOT / "sim" / "sim_main.c", ROOT / "tools" / "specimen" / "specimen.c"]
            + list((ROOT / "ui" / "fonts").glob("*.c")) + list((ROOT / "ui" / "assets").glob("*.c")))


build.sources = sources
build.CFLAGS = build.CFLAGS + ["-DUI_CUSTOM_FONTS=1"] + (
    ["-DUI_HAVE_ASSETS=1"] if (ROOT / "ui" / "assets" / "ui_assets.h").exists() else [])
sys.argv = [sys.argv[0]]
sys.exit(build.main())
