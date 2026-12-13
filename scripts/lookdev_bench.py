#!/usr/bin/env python3
"""lookdev_bench — every look recipe (blender/kit/lookdev.py) rendered on a neutral bench beside REAL photos of the
material, one sheet per look, so a look is judged against the thing itself and not against our memory of it.

    python3 scripts/lookdev_bench.py <out_dir> [--recipes asphalt,granite] [--refs <dir>] [--sky <hdr>]
        [--overcast <hdr>] [--pbr <texture folder>=<tile_m>,<disp_m>,<ref key>] [--size 640x400] [--samples 48]

The bench: a 0.5 m shader ball and a bevelled 0.3 m cube (edges for wear and dirt) on a 2 m tile of the material, on
an 18 % grey floor. Two scales: NEAR (50 mm, ~1.5 m of ground across the frame: grain, roughness breakup) and FAR
(35 mm from 3 m up across a 120 m plane of the material: macro patches and any repeat period). Two lights: LOW SUN
(a 0.53-degree sun 9 degrees up, raking, under the clear-sky HDRI `--sky`) and OVERCAST (the overcast HDRI
`--overcast` alone). Each row of a sheet is [real photo | low sun | overcast]; the photos are <refs>/<recipe>_near.jpg
and _far.jpg (fetch them with imagefetch.py or asset_fetch.py, which write the licence beside each; a missing one is
drawn as a labelled grey cell, never skipped silently). `--pbr` adds a texture set (lookdev.pbr_set, stochastic
tiling) as the look `pbr_<folder name>`, judged beside <ref key>'s photos.

Writes <out_dir>/cells/<look>_<near|far>_<sun|overcast>.png, <out_dir>/<look>.jpg and <out_dir>/bench_times.json
(seconds per render). Exit 0 sheets written, 1 Blender failed, 2 usage.

WHY. The astra trial (2026-12-13) judged materials only inside the finished shot, where a repeat period or a wrong
grain size hides among everything else; the realism judge still read them as CG. One sheet per look puts both
scales and both lights beside the real material at once.
"""
import argparse
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# the parameters each look is benched at: its defaults, plus the wear/wet states worth seeing
BENCH = {"asphalt": dict(wetness=0.5, puddles=0.6, tyre_polish=0.6), "steel": dict(rust=0.5),
         "granite": dict(lichen=0.3), "painted_metal": dict(panel_axes="xy", edge_wear=0.35, dirt=0.4),
         "desert_sand": dict(pebbles=0.15)}
SUN_ELEV, SUN_AZ = 9.0, 205.0
CAMS = {"near": dict(lens=50, loc=(1.25, -1.55, 0.72), at=(0.12, 0.05, 0.16)),
        "far": dict(lens=35, loc=(0.0, -8.0, 3.0), at=(0.0, 2.0, 0.0))}


# ------------------------------------------------------------------------------------------------ Blender side
def _blender_main(job):
    import math
    import bpy
    from mathutils import Vector
    sys.path.insert(0, ROOT)
    from blender.kit import lookdev, render, studio
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc = bpy.context.scene
    render.configure(sc, "cycles", "rgb", job["w"], job["h"], samples=job["samples"])
    studio.tune_cycles(job["samples"])

    def plane(name, size, z):
        bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
        ob = bpy.context.active_object
        ob.name = name
        return ob
    floor = plane("floor", 600, -0.002)
    grey = bpy.data.materials.new("grey18")
    grey.use_nodes = True
    p = grey.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.18, 0.18, 0.18, 1)
    p.inputs["Roughness"].default_value = 0.9
    floor.data.materials.append(grey)
    tile, big = plane("tile", 2.0, 0.0), plane("big", 120.0, -0.001)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=0.25, location=(0, 0, 0.25))
    ball = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_cube_add(size=0.3, location=(0.43, 0.24, 0.15), rotation=(0, 0, math.radians(25)))
    cube = bpy.context.active_object
    bev = cube.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = 0.008, 4
    subjects = (tile, big, ball, cube)

    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    sc.camera = cam
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.active_object
    sun.data.energy, sun.data.angle = 4.5, math.radians(0.53)
    sun.rotation_euler = (math.radians(90 - SUN_ELEV), 0, math.radians(SUN_AZ))

    def world(name, hdr, strength):
        w = bpy.data.worlds.new(name)
        w.use_nodes = True
        bg = w.node_tree.nodes["Background"]
        bg.inputs["Strength"].default_value = strength
        if hdr:
            env = w.node_tree.nodes.new("ShaderNodeTexEnvironment")
            env.image = bpy.data.images.load(hdr, check_existing=True)
            w.node_tree.links.new(env.outputs["Color"], bg.inputs["Color"])
        else:                                   # no HDRI given: a flat sky (an overcast sky is near-uniform)
            bg.inputs["Color"].default_value = (0.55, 0.6, 0.68, 1) if name == "sun" else (0.6, 0.6, 0.62, 1)
        return w
    worlds = {"sun": world("sun", job.get("sky"), 0.35), "overcast": world("overcast", job.get("overcast"), 0.5)}
    tpath = os.path.join(job["out"], "bench_times.json")
    times = json.load(open(tpath)) if os.path.isfile(tpath) else {}      # a partial run keeps what it rendered
    for look in job["looks"]:
        if look["kind"] == "recipe":
            m = lookdev.RECIPES[look["name"]](**look["params"])
        else:
            m = lookdev.pbr_set(look["folder"], look["tile_m"], look["disp_m"], name=look["name"])
        for ob in subjects:                     # glass is a prop, not a ground: its tile and plane stay grey
            ob.data.materials.clear()
            ob.data.materials.append(grey if look["name"] == "glass" and ob in (tile, big) else m)
        for scale, c in CAMS.items():
            cam.data.lens = c["lens"]
            cam.location = c["loc"]
            cam.rotation_euler = (Vector(c["at"]) - Vector(c["loc"])).to_track_quat("-Z", "Y").to_euler()
            big.hide_render = scale == "near"
            for light in ("sun", "overcast"):
                sc.world = worlds[light]
                sun.hide_render = light != "sun"
                sc.render.filepath = os.path.join(job["out"], "cells", "%s_%s_%s.png" % (look["name"], scale, light))
                t = time.time()
                bpy.ops.render.render(write_still=True)
                times["%s_%s_%s" % (look["name"], scale, light)] = round(time.time() - t, 2)
                print("[lookdev_bench] %s %s %s %.1f s" % (look["name"], scale, light, time.time() - t), flush=True)
                with open(tpath, "w") as fh:
                    json.dump(times, fh, indent=1)


# ------------------------------------------------------------------------------------------------ sheet side
def _fit(im, w, h):
    from PIL import Image
    s = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def sheet(out, look, ref_key, refs, w, h, times, params):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(size=15)
    pad, head = 6, 30
    S = Image.new("RGB", (3 * w + 4 * pad, head + 2 * (h + pad) + pad), (24, 24, 24))
    d = ImageDraw.Draw(S)
    secs = [times.get("%s_%s_%s" % (look, s, l)) for s in CAMS for l in ("sun", "overcast")]
    secs = [x for x in secs if x is not None]
    d.text((pad, 7), "%s  %s   %.1f s/frame" % (look, params, sum(secs) / max(1, len(secs))), fill=(235, 235, 235),
           font=font)
    for r, scale in enumerate(CAMS):
        y = head + r * (h + pad)
        ref = os.path.join(refs, "%s_%s.jpg" % (ref_key, scale)) if refs else None
        cells = [("REAL  " + scale, ref)] + [("%s  %s" % (l, scale),
                                              os.path.join(out, "cells", "%s_%s_%s.png" % (look, scale, l)))
                                             for l in ("sun", "overcast")]
        for c, (label, path) in enumerate(cells):
            x = pad + c * (w + pad)
            if path and os.path.isfile(path):
                S.paste(_fit(Image.open(path).convert("RGB"), w, h), (x, y))
            else:
                S.paste((90, 90, 90), (x, y, x + w, y + h))
                label += "  (no reference photo)"
            d.rectangle((x, y, x + 8 + 8 * len(label), y + 20), fill=(0, 0, 0))
            d.text((x + 4, y + 2), label, fill=(255, 255, 255), font=font)
    path = os.path.join(out, look + ".jpg")
    S.save(path, quality=92)
    return path


def main(argv):
    if "--" in argv:                                  # inside Blender
        with open(argv[argv.index("--") + 1]) as fh:
            _blender_main(json.load(fh))
        return 0
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import blender_plate as bp
    ap = argparse.ArgumentParser(prog="lookdev_bench.py")
    ap.add_argument("out")
    ap.add_argument("--recipes", default="")
    ap.add_argument("--refs")
    ap.add_argument("--sky")
    ap.add_argument("--overcast")
    ap.add_argument("--pbr", action="append", default=[])
    ap.add_argument("--size", default="640x400")
    ap.add_argument("--samples", type=int, default=48)
    a = ap.parse_args(argv)
    names = [n for n in a.recipes.split(",") if n] or list(_recipe_names())
    unknown = [n for n in names if n not in _recipe_names()]
    if unknown:
        print("lookdev_bench: unknown recipe(s) %s — one of %s" % (unknown, ", ".join(_recipe_names())))
        return 2
    w, h = (int(x) for x in a.size.split("x"))
    looks = [dict(kind="recipe", name=n, params=BENCH.get(n, {}), ref=n) for n in names]
    for spec in a.pbr:
        folder, _, rest = spec.partition("=")
        try:
            tile_m, disp_m, ref = rest.split(",")
            looks.append(dict(kind="pbr", name="pbr_" + os.path.basename(os.path.normpath(folder)),
                              folder=os.path.abspath(folder), tile_m=float(tile_m), disp_m=float(disp_m), ref=ref,
                              params=dict(tile_m=float(tile_m), disp_m=float(disp_m), tiling="stochastic")))
        except ValueError:
            print("lookdev_bench: --pbr is <folder>=<tile_m>,<disp_m>,<ref key>, got %r" % spec)
            return 2
    for hdr in (a.sky, a.overcast):
        if hdr and not os.path.isfile(hdr):
            print("lookdev_bench: no HDRI at %s" % hdr)
            return 2
    out = os.path.abspath(a.out)
    os.makedirs(os.path.join(out, "cells"), exist_ok=True)
    job = dict(out=out, w=w, h=h, samples=a.samples, looks=looks,
               sky=a.sky and os.path.abspath(a.sky), overcast=a.overcast and os.path.abspath(a.overcast))
    jp = os.path.join(out, "bench_job.json")
    with open(jp, "w") as fh:
        json.dump(job, fh, indent=1)
    blender = bp.blender_bin()
    if not blender:
        print("lookdev_bench: no Blender found")
        return 1
    t = time.time()
    r = subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                        os.path.abspath(__file__), "--", jp])
    if r.returncode:
        print("lookdev_bench: Blender failed (exit %d)" % r.returncode)
        return 1
    with open(os.path.join(out, "bench_times.json")) as fh:
        times = json.load(fh)
    for lk in looks:
        print("[lookdev_bench] sheet " + sheet(out, lk["name"], lk["ref"], a.refs and os.path.abspath(a.refs), w, h,
                                               times, lk["params"]))
    print("[lookdev_bench] %d look(s), %d renders, %.0f s wall, %.1f s/render" % (
        len(looks), len(times), time.time() - t, sum(times.values()) / max(1, len(times))))
    return 0


def _recipe_names():
    """The recipe names without importing bpy: the RECIPES tuple at the end of lookdev.py."""
    import re
    src = open(os.path.join(ROOT, "blender", "kit", "lookdev.py")).read()
    body = src[src.index("RECIPES = "):]
    return re.findall(r"\b([a-z_]+)\b", body[body.index("in (") + 4:body.index(")}")])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
