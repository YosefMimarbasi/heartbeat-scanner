"""Locate compilers for the display tools (shared by sim/build.py and run_tests.py).

zig_cmd()  -> argv prefix that runs zig, e.g. ["zig"] or [sys.executable, "-m", "ziglang"]; None if absent.
              Order: env ZIG, `zig` on PATH, `python -m ziglang`, the author's local venv path.
cc_cmd()   -> argv prefix of a native C compiler. Order: env CC, gcc, cc, clang, then `zig cc`.
"""

import os
import pathlib
import shutil
import subprocess
import sys

LOCAL_ZIG = pathlib.Path(r"C:\Users\ymima\tools\zigvenv\Lib\site-packages\ziglang\zig.exe")


def _works(cmd):
    try:
        return subprocess.run(cmd + ["version"], capture_output=True, text=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def zig_cmd():
    env = os.environ.get("ZIG")
    if env and pathlib.Path(env).exists():
        return [env]
    on_path = shutil.which("zig")
    if on_path:
        return [on_path]
    py = [sys.executable, "-m", "ziglang"]
    if _works(py):
        return py
    if LOCAL_ZIG.exists():
        return [str(LOCAL_ZIG)]
    return None


def cc_cmd():
    env = os.environ.get("CC")
    if env:
        return env.split()
    for name in ("gcc", "cc", "clang"):
        p = shutil.which(name)
        if p:
            return [p]
    z = zig_cmd()
    return z + ["cc"] if z else None
