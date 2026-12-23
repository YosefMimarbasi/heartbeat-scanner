"""Colored 3D view of the whole device (no build plate) as one HTML file.

Run: C:/Users/ymima/tools/cadvenv/Scripts/python.exe make_viewer.py
Writes CAD/viewer/radar-device.glb and CAD/viewer/radar-device-viewer.html (GLB embedded,
so it opens straight from disk). Needs internet once to load the model-viewer script.
"""

import base64
from pathlib import Path

import cadquery as cq

from make_assembly import WS, build

CAD = Path(__file__).resolve().parent.parent
OUT = CAD / "viewer"


def board_colored():
    """Waveshare STEP split into colored groups by solid position/size (STEP colors aren't imported)."""
    solids = cq.importers.importStep(str(WS)).solids().vals()
    groups = {k: [] for k in ("pcb", "screen", "frame", "header", "usb", "parts")}
    for s in solids:
        b = s.BoundingBox()
        area = b.xlen * b.ylen
        if area > 6000 and abs(b.zmin + 3.7) < 0.2:
            groups["pcb"].append(s)
        elif area > 6000 and b.zmax > 4.5:
            groups["frame"].append(s)
        elif area > 6000:
            groups["screen"].append(s)
        elif b.xmax < -47 and b.zmin < -9:
            groups["header"].append(s)
        elif b.xmin > 44 and b.zmin < -2.5 and b.zmax < -2.5:
            groups["usb"].append(s)
        else:
            groups["parts"].append(s)
    colors = {"pcb": (0.05, 0.25, 0.6), "screen": (0.02, 0.02, 0.03), "frame": (0.75, 0.75, 0.78),
              "header": (0.95, 0.95, 0.93), "usb": (0.8, 0.8, 0.82), "parts": (0.15, 0.15, 0.17)}
    a = cq.Assembly(name="waveshare_esp32s3_lcd43")
    for k, v in groups.items():
        if v:
            a.add(cq.Compound.makeCompound(v), name=k, color=cq.Color(*colors[k]))
    return a


def main():
    OUT.mkdir(exist_ok=True)
    asm = build()  # radar, power bank, plugs, wires, USB cable (already colored)
    asm.add(board_colored(), name="board")
    glb = OUT / "radar-device.glb"
    asm.export(str(glb), tolerance=0.25, angularTolerance=0.5)
    data = base64.b64encode(glb.read_bytes()).decode()
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Radar device: 3D view</title>
<script type="module" src="https://ajax.googleapis.com/ajax/libs/model-viewer/4.0.0/model-viewer.min.js"></script>
<style>html,body{{margin:0;height:100%;background:#1e1f24;color:#ddd;font-family:sans-serif}}
model-viewer{{width:100%;height:100%;--poster-color:transparent}}
#k{{position:fixed;left:12px;bottom:10px;font-size:13px;line-height:1.6;background:#0008;padding:8px 12px;border-radius:6px}}
i{{display:inline-block;width:11px;height:11px;margin-right:6px;border-radius:2px}}</style></head><body>
<model-viewer src="data:model/gltf-binary;base64,{data}" camera-controls touch-action="pan-y"
  shadow-intensity="0.6" exposure="1.1" camera-orbit="-35deg 60deg auto" interaction-prompt="none"></model-viewer>
<div id="k"><b>Drag</b> rotate · <b>Scroll</b> zoom · <b>Right-drag</b> pan<br>
<i style="background:#0d3f99"></i>Screen board (Waveshare) &nbsp;<i style="background:#1a1aff"></i>HLK-LD2450 radar<br>
<i style="background:#333"></i>Power bank &nbsp;<i style="background:#eee"></i>PH2.0 plugs &nbsp;<i style="background:#555"></i>USB cable<br>
<i style="background:red"></i>5V &nbsp;<i style="background:#000;border:1px solid #888"></i>GND &nbsp;<i style="background:yellow"></i>TX to GPIO6</div>
</body></html>"""
    (OUT / "radar-device-viewer.html").write_text(html, encoding="utf-8")
    print("glb MB", round(glb.stat().st_size / 1e6, 1))


if __name__ == "__main__":
    main()
