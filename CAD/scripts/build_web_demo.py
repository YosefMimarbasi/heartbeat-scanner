"""Copy the interactive 3D demo (CAD/docs/guide.html + live display emulator) into one static folder.

    python CAD/scripts/build_web_demo.py <out_dir>

Layout: out/index.html (the guide), its js/svg, device.glb, sim/ (emulator + sim.wasm). Paths are rewritten for
the flat layout and both pages add a trailing slash to their URL so relative paths work on hosts with clean URLs.
"""
import pathlib, re, shutil, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCS, SIM = ROOT / "CAD" / "docs", ROOT / "display" / "sim" / "web"
SLASH = "<script>if(!location.pathname.endsWith('/'))location.replace(location.pathname+'/'+location.search+location.hash)</script>"


def main(out):
    out = pathlib.Path(out); sim = out / "sim"
    if out.exists(): shutil.rmtree(out)
    sim.mkdir(parents=True)
    html = (DOCS / "guide.html").read_text(encoding="utf-8").replace("<head>", "<head>" + SLASH, 1)
    (out / "index.html").write_text(html, encoding="utf-8")
    for f in ["look.js", "room.js", *[p.name for p in DOCS.glob("section-x*.svg")]]:
        shutil.copy2(DOCS / f, out / f)
    js = (DOCS / "guide.js").read_text(encoding="utf-8")
    js = js.replace("'../viewer/fast/device.glb'", "'device.glb'").replace("'../../display/sim/web/index.html?", "'sim/?")
    assert "'device.glb'" in js and "'sim/?" in js, "guide.js paths changed; update build_web_demo.py"
    (out / "guide.js").write_text(js, encoding="utf-8")
    shutil.copy2(ROOT / "CAD" / "viewer" / "fast" / "device.glb", out / "device.glb")
    emu = (SIM / "index.html").read_text(encoding="utf-8")
    (sim / "index.html").write_text(re.sub(r"<head>", "<head>" + SLASH, emu, count=1), encoding="utf-8")
    for f in ["emu.js", "emu.css", "device.js", "sim.wasm"]:
        shutil.copy2(SIM / f, sim / f)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"wrote {out} ({size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "web-demo")
