"""Offscreen VTK renders of STL/STEP parts for visual review.

Usage (b3dvenv python):
  render.py OUT.png view [--size 1200x800] [--clip axis:value] part.stl[:#rrggbb[:opacity]] ...
view: iso | iso2 | top | bottom | front | back | left | right | az,el (degrees)
--clip x:-20 keeps the part of every mesh with x >= -20 (a section view).
"""

import argparse
import sys

import vtk


def color(hexs):
    hexs = hexs.lstrip("#")
    return tuple(int(hexs[i:i + 2], 16) / 255 for i in (0, 2, 4))


def load(path):
    if path.lower().endswith((".step", ".stp")):
        from build123d import export_stl, import_step
        import tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".stl", delete=False).name
        export_stl(import_step(path), tmp, tolerance=0.05, angular_tolerance=0.3)
        path = tmp
    r = vtk.vtkSTLReader()
    r.SetFileName(path)
    r.Update()
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("view")
    ap.add_argument("parts", nargs="+")
    ap.add_argument("--size", default="1200x800")
    ap.add_argument("--clip", default=None)
    ap.add_argument("--zoom", type=float, default=1.0)
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split("x"))

    ren = vtk.vtkRenderer()
    ren.SetBackground(0.12, 0.13, 0.16)
    ren.SetBackground2(0.22, 0.24, 0.29)
    ren.GradientBackgroundOn()
    for spec in a.parts:
        bits = spec.split(":")
        # windows drive letters: rejoin "C" + ":/..."
        if len(bits[0]) == 1 and len(bits) > 1:
            bits = [bits[0] + ":" + bits[1]] + bits[2:]
        path = bits[0]
        rgb = color(bits[1]) if len(bits) > 1 and bits[1] else (0.75, 0.77, 0.8)
        op = float(bits[2]) if len(bits) > 2 else 1.0
        src = load(path)
        port = src.GetOutputPort()
        if a.clip:
            ax, val = a.clip.split(":")
            plane = vtk.vtkPlane()
            o = [0, 0, 0]
            n = [0, 0, 0]
            i = "xyz".index(ax[-1])
            o[i] = float(val)
            n[i] = -1.0 if ax.startswith("-") else 1.0
            plane.SetOrigin(*o)
            plane.SetNormal(*n)
            clip = vtk.vtkClipPolyData()
            clip.SetInputConnection(port)
            clip.SetClipFunction(plane)
            clip.Update()
            port = clip.GetOutputPort()
        normals = vtk.vtkPolyDataNormals()
        normals.SetInputConnection(port)
        normals.SetFeatureAngle(35)
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputConnection(normals.GetOutputPort())
        act = vtk.vtkActor()
        act.SetMapper(mapper)
        p = act.GetProperty()
        p.SetColor(*rgb)
        p.SetOpacity(op)
        p.SetSpecular(0.25)
        p.SetSpecularPower(25)
        p.SetBackfaceCulling(False)
        if a.clip:
            p.BackfaceCullingOff()
        ren.AddActor(act)

    ren.ResetCamera()
    cam = ren.GetActiveCamera()
    views = {"iso": (-35, 30), "iso2": (35, 30), "top": (0, 90), "bottom": (0, -90), "front": (0, 0),
             "back": (180, 0), "left": (-90, 0), "right": (90, 0)}
    az, el = views.get(a.view) or tuple(float(v) for v in a.view.split(","))
    fp = cam.GetFocalPoint()
    d = cam.GetDistance()
    import math
    # CAD frame: Z up. Camera looks from -Y at az=0 (the user's side of the device).
    ca, sa, ce, se = math.cos(math.radians(az)), math.sin(math.radians(az)), math.cos(math.radians(el)), math.sin(math.radians(el))
    cam.SetPosition(fp[0] + d * sa * ce, fp[1] - d * ca * ce, fp[2] + d * se)
    cam.SetViewUp(0, 0, 1) if abs(el) < 89 else cam.SetViewUp(0, 1, 0)
    ren.ResetCamera()
    cam.Zoom(a.zoom)
    light = vtk.vtkLight()
    light.SetLightTypeToCameraLight()
    light.SetPosition(0.4, 0.6, 1)
    ren.AddLight(light)

    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.SetSize(w, h)
    win.SetMultiSamples(8)
    win.AddRenderer(ren)
    win.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(win)
    grab.Update()
    out = vtk.vtkPNGWriter()
    out.SetFileName(a.out)
    out.SetInputConnection(grab.GetOutputPort())
    out.Write()
    print("wrote", a.out)


if __name__ == "__main__":
    sys.exit(main())
