"""Build and run the native model tests (display/model/tests/test_*.c). Exit 1 on any failure.

Each test is compiled together with every display/model/*.c (the model has no other
dependencies) with -DRADAR_SIM, run, and must exit 0.  Compiler: env CC, gcc, cc, clang,
else zig cc (env ZIG / PATH / python -m ziglang).

Run:  python display/tools/run_tests.py [test_name ...]
"""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent          # display/
sys.path.insert(0, str(ROOT / "tools"))
import toolchain      # noqa: E402

MODEL = ROOT / "model"
OUT = ROOT / "build" / "tests"


def main():
    cc = toolchain.cc_cmd()
    if not cc:
        print("no C compiler found (gcc/cc/clang, or pip install ziglang)")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    tests = sorted(p for p in (MODEL / "tests").glob("test_*.c") if not only or p.stem in only)
    lib = sorted(MODEL.glob("*.c"))
    exe_ext = ".exe" if sys.platform == "win32" else ""
    bad = []
    print("compiler:", " ".join(cc))
    for t in tests:
        exe = OUT / (t.stem + exe_ext)
        cmd = [*cc, "-O2", "-Wall", "-DRADAR_SIM", f"-I{MODEL}", str(t), *map(str, lib), "-lm", "-o", str(exe)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            print(f"[BUILD FAIL] {t.stem}\n{r.stdout}{r.stderr}")
            bad.append(t.stem)
            continue
        r = subprocess.run([str(exe)], capture_output=True, text=True, cwd=ROOT)
        tail = (r.stdout.strip().splitlines() or [""])[-1]
        print(f"[{'PASS' if r.returncode == 0 else 'FAIL'}] {t.stem}: {tail}")
        if r.returncode:
            print(r.stdout + r.stderr)
            bad.append(t.stem)
    print(f"{len(tests) - len(bad)}/{len(tests)} test programs passed")
    return 1 if bad or not tests else 0


if __name__ == "__main__":
    sys.exit(main())
