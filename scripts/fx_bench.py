"""Bench blender/kit/fx.py: each effect in a small neutral scene at 960x540 (Cycles, GPU), one contact sheet with the
measured seconds per frame, and one 2 s rain clip at 1080p with motion blur (frames + per-frame times).

  python3 scripts/fx_bench.py --out ~/code_project/film_work/kit_bench/fx [--only rain,haze] [--clip] [--samples 64]

Each panel runs in its own Blender process (`--panel NAME`); build seconds and render seconds are recorded apart, in
bench.json. The same file runs inside Blender (it imports bpy there)."""
import argparse
import json
import math
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANELS = ["rain", "spray", "dust", "haze", "godrays", "ocean", "plume", "mantaflow"]
RAIN = 10.0          # mm/h: heavy rain


# ----------------------------------------------------------------------------------------------- inside Blender
def _scene(w, h, samples, frames=30):
    import bpy
    from blender.kit import render
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, frames
    render.configure(sc, "cycles", "rgb", w, h, samples=samples)
    sc.cycles.use_light_tree = True
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.data.lens = 35
    sc.camera = cam
    return sc, cam


def _world(sc, color, strength=1.0):
    import bpy
    w = bpy.data.worlds.new("w")
    sc.world = w
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*color, 1)
    bg.inputs["Strength"].default_value = strength


def _plane(sc, name, size, color, rough=0.7, loc=(0, 0, 0)):
    import bpy
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc)
    ob = bpy.context.active_object
    ob.name = name
    m = bpy.data.materials.new(name)
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rough
    ob.data.materials.append(m)
    return ob, m


def _sun(sc, rot, strength=3.0, angle=0.53):
    import bpy
    s = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sc.collection.objects.link(s)
    s.rotation_euler = [math.radians(a) for a in rot]
    s.data.energy, s.data.angle = strength, math.radians(angle)
    return s


def _box(name, loc, dims, color=(0.5, 0.5, 0.5)):
    import bpy
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    ob = bpy.context.active_object
    ob.name, ob.scale = name, dims
    m = bpy.data.materials.get("grey_" + name[:3]) or bpy.data.materials.new("grey_" + name[:3])
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*color, 1)
    if not ob.data.materials:
        ob.data.materials.append(m)
    return ob


def _aim(cam, loc, pitch, yaw=0.0):
    cam.location = loc
    cam.rotation_euler = (math.radians(90 + pitch), 0, math.radians(yaw))


def build(panel, sc, cam, out):
    """Build one panel; returns the frame to render and notes."""
    import bpy
    from blender.kit import fx
    col = sc.collection
    if panel == "rain":
        sc.cycles.max_bounces, sc.cycles.transmission_bounces, sc.cycles.transparent_max_bounces = 8, 8, 8
        _world(sc, (0.004, 0.005, 0.007), 1.0)
        _aim(cam, (0, 0, 1.6), -6)
        bpy.context.view_layer.update()
        g, m = _plane(sc, "asphalt", 80, (0.05, 0.05, 0.05), 0.75, (0, 30, 0))
        fx.puddle_surface(m, coverage=0.35, rain_rate=RAIN)
        for i, (x, y) in enumerate(((-3.5, 9.0), (4.0, 17.0), (-3.5, 27.0))):     # street lamps, 5 m poles
            _box("pole%d" % i, (x, y, 2.5), (0.12, 0.12, 5.0), (0.2, 0.2, 0.2))
            hx = 0.9 if x < 0 else -0.9
            _box("arm%d" % i, (x + hx / 2, y, 5.0), (abs(hx), 0.1, 0.1), (0.2, 0.2, 0.2))
            lamp = bpy.data.objects.new("lamp%d" % i, bpy.data.lights.new("lamp%d" % i, "SPOT"))
            col.objects.link(lamp)
            lamp.location = (x + hx, y, 4.9)
            lamp.data.energy, lamp.data.shadow_soft_size = 1500, 0.15
            lamp.data.spot_size, lamp.data.spot_blend = math.radians(120), 0.5
            lamp.data.color = (1.0, 0.82, 0.6)
            head = _box("head%d" % i, (x + hx, y, 4.97), (0.5, 0.25, 0.06), (0.15, 0.15, 0.15))
            em = bpy.data.materials.new("lens%d" % i)
            pe = em.node_tree.nodes["Principled BSDF"]
            pe.inputs["Emission Color"].default_value = (1.0, 0.82, 0.6, 1)
            pe.inputs["Emission Strength"].default_value = 40.0
            head.data.materials.clear()
            head.data.materials.append(em)
        # a backlight down the street facing the lens: rain shows where light comes THROUGH it (forward scatter)
        back = bpy.data.objects.new("backlight", bpy.data.lights.new("backlight", "SPOT"))
        col.objects.link(back)
        back.location, back.rotation_euler = (1.5, 30.0, 3.5), (math.radians(80), 0, math.radians(180))
        back.data.energy, back.data.shadow_soft_size, back.data.spot_size = 6000, 0.1, math.radians(70)
        back.data.color = (0.85, 0.9, 1.0)
        fx.haze(col, (-40, -5, -1), (40, 80, 20), beta=fx.rain_extinction(RAIN) + fx.koschmieder(3000.0))
        r = fx.rain(col, cam, RAIN, far=22.0, seed=1)
        s = fx.splashes(col, cam, RAIN, far=12.0, seed=2)
        fx.rain_pass(sc, [r, s])                 # opaque rain layer, composited at its physical opacity
        return 15, {"drops": r["fx"]["drops"], "impacts": s["fx"]["impacts"], "ejecta": s["fx"]["ejecta"],
                    "rate_mm_h": RAIN}
    if panel == "spray":
        _world(sc, (0.45, 0.55, 0.7), 1.0)
        _sun(sc, (55, 0, 150), 3.5)
        _aim(cam, (0, -14, 2.5), -4)
        fx.ocean(col, size=60, resolution=9, wind=5.0, repeat=3)
        d, m, f = fx.water_splash(col, (0, 4, 0.0), t0=0.0, n=8000)
        fx.haze(col, (-200, -30, -2), (200, 400, 60), visibility=6000)
        return 15, {"droplets": 8000}
    if panel == "dust":
        _world(sc, (0.5, 0.58, 0.7), 1.0)
        _sun(sc, (50, 0, 200), 4.0)
        _plane(sc, "dirt", 120, (0.32, 0.26, 0.2), 0.95)
        _box("block", (1.2, 6, 0.4), (1.6, 0.8, 0.8), (0.4, 0.4, 0.42))
        _aim(cam, (0, -2.0, 1.2), -6)
        fx.dust_kickup(col, (0, 6, 0.0), t0=0.0, n=6000)
        return 18, {"grains": 6000}
    if panel == "haze":
        _world(sc, (0.5, 0.6, 0.75), 1.0)
        _sun(sc, (75, 0, 30), 3.0)
        _plane(sc, "ground", 4000, (0.25, 0.25, 0.23), 0.9)
        for i, dist in enumerate((10, 20, 40, 80, 160, 320, 640)):
            ang = math.radians(-14 + 4 * i)
            _box("pillar%d" % i, (dist * math.sin(ang), dist * math.cos(ang), 5), (2, 2, 10), (0.35, 0.33, 0.3))
        _aim(cam, (0, 0, 1.7), 2)
        fx.haze(col, (-900, -10, -1), (900, 1200, 200), visibility=1500)
        fx.ground_fog(col, (-60, 2, 0), (60, 120, 6), beta0=0.06, height=1.2)
        return 1, {"visibility_m": 1500, "beta_per_m": fx.koschmieder(1500)}
    if panel == "godrays":
        _world(sc, (0.02, 0.025, 0.03), 1.0)
        _sun(sc, (35, 0, 160), 6.0, angle=0.53)
        _plane(sc, "floor", 60, (0.3, 0.3, 0.3), 0.8)
        for i in range(14):                                                # a slatted roof, 0.5 m boards, 0.3 m gaps
            _box("board%d" % i, (0, 2 + i * 0.8, 6), (14, 0.5, 0.06), (0.3, 0.3, 0.3))
        _box("wall", (0, 13.5, 3), (14, 0.2, 6), (0.3, 0.3, 0.3))
        _aim(cam, (0, -6, 1.6), 6)
        fx.haze(col, (-7, -8, 0), (7, 13.4, 5.97), beta=0.04, anisotropy=0.7)
        return 1, {"beta_per_m": 0.04}
    if panel == "ocean":
        _world(sc, (0.5, 0.6, 0.75), 1.0)
        _sun(sc, (78, 0, 180), 4.0)
        _aim(cam, (0, -40, 4), -9)
        o = fx.ocean(col, size=100, resolution=11, wind=12.0, repeat=4)
        fx.haze(col, (-400, -100, -5), (400, 500, 80), visibility=5000)
        return 1, dict(o["fx"].to_dict())
    if panel == "plume":
        _world(sc, (0.45, 0.55, 0.7), 1.0)
        _sun(sc, (60, 0, 220), 3.5)
        _plane(sc, "ground", 200, (0.3, 0.3, 0.28), 0.9)
        for x in (-4, 4):
            _box("stack%d" % x, (x, 10, 1.0), (0.6, 0.6, 2.0), (0.35, 0.3, 0.28))
        fx.plume(col, (-4, 10, 2.0), height=8, wind=(0.8, 0), kind="steam", seed=1)
        fx.plume(col, (4, 10, 2.0), height=8, wind=(0.8, 0), kind="smoke", seed=2, name="fx_smoke")
        _aim(cam, (0, -6, 2.5), 10)
        return 20, {}
    if panel == "mantaflow":
        _world(sc, (0.45, 0.55, 0.7), 1.0)
        _sun(sc, (60, 0, 220), 3.5)
        _plane(sc, "ground", 60, (0.3, 0.3, 0.28), 0.9)
        dom, secs = fx.smoke_sim(col, (0, 6, 0), os.path.join(out, "cache_mantaflow"), size=2.0, res=48)
        _aim(cam, (0, 0.5, 1.4), 4)
        return 30, {"bake_s": secs, "res": 48, "frames": 30}
    raise SystemExit("unknown panel %r" % panel)


def blender_main(argv):
    import bpy
    sys.path.insert(0, ROOT)
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--w", type=int, default=960)
    ap.add_argument("--h", type=int, default=540)
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--clip", type=int, default=0, help="render this many frames from frame 1 instead of one still")
    a = ap.parse_args(argv)
    t0 = time.time()
    sc, cam = _scene(a.w, a.h, a.samples, frames=max(30, a.clip))
    frame, notes = build(a.panel, sc, cam, a.out)
    built = time.time() - t0
    # a still renders twice: the first pays Metal's kernel compile for this scene's features (minutes, once per
    # feature set on a machine), the second is the frame cost; render_s lists both
    frames = range(1, a.clip + 1) if a.clip else [frame, frame]
    times = []
    for f in frames:
        sc.frame_set(f)
        sc.render.filepath = os.path.join(a.out, ("%s_clip/%04d.png" % (a.panel, f)) if a.clip else a.panel + ".png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        times.append(round(time.time() - t, 2))
    if a.panel == "rain" and not a.clip:         # the same frame without the rain layer: what the rain costs
        sc.view_layers["fx_rain"].use = False
        sc.render.filepath = os.path.join(a.out, "rain_beauty.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        notes["beauty_s"] = round(time.time() - t, 2)
    print("FX-BENCH " + json.dumps({"panel": a.panel, "w": a.w, "h": a.h, "samples": a.samples, "frame": frame,
                                    "build_s": round(built, 1), "render_s": times, "notes": notes}))


# ----------------------------------------------------------------------------------------------- host
def _run(blender, panel, out, extra=()):
    cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.abspath(__file__), "--",
           "--panel", panel, "--out", out, *extra]
    r = subprocess.run(cmd, capture_output=True, text=True)
    line = [ln for ln in r.stdout.splitlines() if ln.startswith("FX-BENCH ")]
    if r.returncode or not line:
        raise SystemExit("%s failed:\n%s\n%s" % (panel, r.stdout[-3000:], r.stderr[-2000:]))
    return json.loads(line[-1][9:])


def sheet(out, recs):
    from PIL import Image, ImageDraw, ImageFont
    cols, w, h, pad = 3, 960, 540, 44
    rows = math.ceil(len(recs) / cols)
    S = Image.new("RGB", (cols * w, rows * (h + pad)), (18, 18, 18))
    d = ImageDraw.Draw(S)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 26)
    except OSError:
        font = ImageFont.load_default()
    for i, r in enumerate(recs):
        x, y = (i % cols) * w, (i // cols) * (h + pad)
        S.paste(Image.open(os.path.join(out, r["panel"] + ".png")).convert("RGB").resize((w, h)), (x, y + pad))
        d.text((x + 12, y + 8), "%s   %.1f s/frame @960x540 %d spp (build %.1f s)" % (
            r["panel"], r["render_s"][-1], r["samples"], r["build_s"]), fill=(235, 235, 235), font=font)
    S.save(os.path.join(out, "sheet.jpg"), quality=92)


def main(argv):
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import blender_plate as bp
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.expanduser("~/code_project/film_work/kit_bench/fx"))
    ap.add_argument("--only", default="")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--clip", action="store_true", help="also the 2 s 1080p rain clip")
    ap.add_argument("--clip-samples", type=int, default=32)
    a = ap.parse_args(argv)
    blender = bp.blender_bin()
    if not blender:
        raise SystemExit("no Blender")
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "bench.json")
    recs = json.load(open(path)) if os.path.exists(path) else {}
    for p in (a.only.split(",") if a.only else PANELS):
        recs[p] = _run(blender, p, a.out, ["--samples", str(a.samples)])
        print(p, recs[p]["render_s"], "s (first pays the kernel compile); build", recs[p]["build_s"], "s", flush=True)
        json.dump(recs, open(path, "w"), indent=1)
    sheet(a.out, [recs[p] for p in PANELS if p in recs])
    if a.clip:
        t = time.time()
        rec = _run(blender, "rain", a.out, ["--w", "1920", "--h", "1080", "--samples", str(a.clip_samples),
                                           "--clip", "60"])
        rec["wall_s"] = round(time.time() - t, 1)
        recs["rain_clip"] = rec
        json.dump(recs, open(path, "w"), indent=1)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i",
                        os.path.join(a.out, "rain_clip", "%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "16", os.path.join(a.out, "rain_clip.mp4")], check=True)
        print("clip", rec["render_s"], "wall", rec["wall_s"])


if __name__ == "__main__":
    if "--" in sys.argv:                      # inside Blender
        blender_main(sys.argv[sys.argv.index("--") + 1:])
    else:
        main(sys.argv[1:])
