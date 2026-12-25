"""Fetch LVGL into display/third_party/lvgl if it is not there (the tree is not tracked in git).

Shallow-clones tag v9.2.2, the version the UI and sim/lv_conf.h are written for.
Run directly, or let sim/build.py call it.  Needs git on PATH.
"""

import pathlib
import subprocess
import sys

TAG = "v9.2.2"
URL = "https://github.com/lvgl/lvgl.git"
DEST = pathlib.Path(__file__).resolve().parent.parent / "third_party" / "lvgl"


def ensure():
    """Return True if LVGL is present afterwards."""
    if (DEST / "src" / "lvgl.h").exists() or (DEST / "lvgl.h").exists():
        return True
    DEST.parent.mkdir(parents=True, exist_ok=True)
    print(f"fetching LVGL {TAG} into {DEST}")
    r = subprocess.run(["git", "clone", "--depth", "1", "--branch", TAG, URL, str(DEST)])
    return r.returncode == 0 and (DEST / "lvgl.h").exists()


if __name__ == "__main__":
    sys.exit(0 if ensure() else 1)
