#!/usr/bin/env python3
"""hdri — the kit's HDRI library (blender/kit/hdri.py, blender/kit/hdri/library.json): vetted CC0 Poly Haven HDRIs,
one id for both engines.

    python3 scripts/hdri.py list                          # every id: category, key, key-to-ambient, when to use it
    python3 scripts/hdri.py get <id> <film_dir> [--key A] # copy it + its licence record into <film_dir>/assets/polyhaven/<id>/
    python3 scripts/hdri.py sheet <out.jpg>               # the preview contact sheet (Cycles, a few minutes)

`get` prints the Stage3D line to paste; with --key A (degrees, world azimuth: blender/kit/hdri.py's convention) its
rotation puts the HDRI's key at A, and the Blender side is studio.world(hdri=<id>, rotation=hdri.rotation(<id>, A,
"blender")). The copy sits where film_deliver.py credits it.

`sheet`: per HDRI a Cycles still of a chrome ball, a grey (18 %) diffuse ball and a gloss-plastic rounded box on a
shadow-catcher floor, every key turned to azimuth 225 (front left of the lens) and every world scaled to the same mean
luminance, so the HDRIs differ only in how they light; beside it the equirect and its measured key.
Exit 0 done, 1 the HDRI could not be had, 2 usage.
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from blender.kit import hdri  # noqa: E402

_USAGE = "usage: hdri.py list | get <id> <film_dir> [--key AZIMUTH] | sheet <out.jpg>"
SHEET_KEY = 225.0
SHEET_MEAN_L = 0.8        # the mean luminance every world is scaled to (file units)

_SCENE = r'''
import json, math, os, sys, bpy
sys.path.insert(0, %(root)r)
from blender.kit import studio, materials, render
job = json.load(open(%(job)r))
for it in job:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    render.configure(sc, "cycles", "rgb", 640, 360, samples=96)
    studio.world(strength=it["strength"], hdri=it["path"], rotation=it["rotation"])
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    bpy.ops.mesh.primitive_plane_add(size=40)
    bpy.context.object.is_shadow_catcher = True
    for x, kind in ((-1.25, "chrome"), (0.0, "grey")):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(x, 0, 0.5), segments=96, ring_count=48)
        bpy.ops.object.shade_smooth()
        m = materials.finish("polished_metal", "#f2f2f2") if kind == "chrome" else bpy.data.materials.new("grey")
        if kind == "grey":
            m.use_nodes = True
            p = m.node_tree.nodes["Principled BSDF"]
            p.inputs["Base Color"].default_value = (0.18, 0.18, 0.18, 1)
            p.inputs["Roughness"].default_value = 1.0
        materials.apply([bpy.context.object], m)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(1.3, 0, 0.35))
    box = bpy.context.object
    box.scale = (0.8, 0.5, 0.7)
    box.rotation_euler[2] = math.radians(-25)
    bpy.ops.object.transform_apply(scale=True)
    bev = box.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = 0.12, 6
    bpy.ops.object.shade_smooth()
    materials.apply([box], materials.finish("gloss_plastic", "#e4572e"))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 50
    cam.location = (0, -6.2, 1.9)
    cam.rotation_euler = (math.radians(77), 0, 0)
    sc.render.filepath = it["out"]
    bpy.ops.render.render(write_still=True)
'''


def _thumb(img, size):
    import numpy as np
    from PIL import Image
    Y = img @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    x = img / (np.median(Y) * 4)
    x = np.clip(x / (1 + x), 0, 1) ** (1 / 2.2)
    return Image.fromarray((x * 255).astype(np.uint8)).resize(size)


def sheet(out):
    lib = hdri.library()
    with tempfile.TemporaryDirectory(prefix="hdri_sheet_") as tmp:
        return _sheet(out, tmp, lib)


def _sheet(out, tmp, lib):
    from PIL import Image, ImageDraw, ImageFont
    job, imgs = [], {}
    for hid, e in lib.items():
        p = hdri.path(hid)
        imgs[hid] = hdri.read_hdr(p)
        job.append({"id": hid, "path": p, "out": os.path.join(tmp, hid + ".png"),
                    "strength": SHEET_MEAN_L / e["measured"]["mean_luminance"],
                    "rotation": hdri.rotation(hid, SHEET_KEY, "blender")})
    jp = os.path.join(tmp, "job.json")
    json.dump(job, open(jp, "w"))
    sp = os.path.join(tmp, "scene.py")
    open(sp, "w").write(_SCENE % {"root": ROOT, "job": jp})
    blender = os.environ.get("BLENDER") or "/Applications/Blender.app/Contents/MacOS/Blender"
    r = subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", sp],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("hdri sheet: Blender failed\n" + r.stdout[-2000:] + r.stderr[-2000:])
    font, small = ImageFont.load_default(size=17), ImageFont.load_default(size=14)
    tiles = []
    for it in job:
        e, m = lib[it["id"]], lib[it["id"]]["measured"]
        t = Image.new("RGB", (640, 360 + 150), (24, 24, 24))
        t.paste(Image.open(it["out"]).convert("RGB"), (0, 0))
        t.paste(_thumb(imgs[it["id"]], (280, 140)), (6, 365))
        d = ImageDraw.Draw(t)
        k = m["key"]
        d.text((296, 366), "%s" % it["id"], font=font, fill=(255, 255, 255))
        lines = ["%s" % e["category"],
                 "key az %.0f el %.0f  %.2g sr" % (k["azimuth_u"], k["elevation"], k["solid_angle_sr"]),
                 "key:ambient %.3g  (flux share %.2g)" % (m["key_to_ambient"], m["key_flux_share"]),
                 "CCT key %d K / ambient %d K" % (m["key_cct_K"], m["ambient_cct_K"]),
                 "mean L %.3g  clips: %s" % (m["mean_luminance"], "YES" if m["key_clips"] else "no")]
        for i, ln in enumerate(lines):
            d.text((296, 392 + 22 * i), ln, font=small, fill=(210, 210, 210))
        tiles.append(t)
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    s = Image.new("RGB", (cols * 640 + (cols - 1) * 6, rows * 510 + (rows - 1) * 6), (0, 0, 0))
    for i, t in enumerate(tiles):
        s.paste(t, ((i % cols) * 646, (i // cols) * 516))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    s.save(out, quality=90)
    return out


def main(argv):
    if argv[:1] == ["list"] and len(argv) == 1:
        for hid, e in hdri.library().items():
            m = e["measured"]
            print("%-24s %-22s key az %5.1f el %5.1f  key:ambient %-6.3g %s" % (
                hid, e["category"], m["key"]["azimuth_u"], m["key"]["elevation"], m["key_to_ambient"], e["use"]))
        return 0
    if argv[:1] == ["get"] and len(argv) in (3, 5) and (len(argv) == 3 or argv[3] == "--key"):
        hid, film = argv[1], os.path.abspath(argv[2])
        try:
            key = float(argv[4]) if len(argv) == 5 else None
            p = hdri.get(hid, film)
        except (KeyError, ValueError, RuntimeError) as err:
            print("hdri: %s" % err, file=sys.stderr)
            return 2 if isinstance(err, (KeyError, ValueError)) else 1
        rot = ", rotation: %.4f" % hdri.rotation(hid, key, "three") if key is not None else ""
        print("[hdri] %s" % os.path.relpath(p, film))
        print("await st.hdri('%s', {intensity: 0.5%s});" % (os.path.relpath(p, film), rot))
        return 0
    if argv[:1] == ["sheet"] and len(argv) == 2:
        print("[hdri] %s" % sheet(argv[1]))
        return 0
    print(_USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
