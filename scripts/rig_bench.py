#!/usr/bin/env python3
"""rig_bench — every named light rig (blender/kit/rigs.json) on the kit bench in BOTH engines, from the one definition:
Blender builds it with studio.rig, the page with st.rig, Cycles and Stage3D render the hero camera (1920x1080), and
kit_bench's comparison measures them (ColorChecker dE2000 engine-vs-engine, the grey card, the whole frame). The page
also checks st.rig's placement against the lights Blender built, and renders a 5-frame push_in (Stage3D.moves) under
product_soft with the move's speed per frame drawn under it.

    python3 scripts/rig_bench.py [<out_dir>] [--rigs a,b]     # default out: ~/code_project/film_work/kit_bench/rigs/

The bench props (and their AO atlas) are exported once to work/; each rig exports its own sweep (the dark rigs stand
on a dark one: GROUND, a scene choice, not the rig's). Writes <rig>_cycles.png, <rig>_stage3d.png, rigs_sheet.jpg
(each rig: Cycles | stage), push_in_strip.jpg and metrics.json. Exit 0 written, 1 a render failed, 2 usage.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import kit_bench as kb  # noqa: E402
from blender.kit import hdri, rigs  # noqa: E402

OUT = os.path.join(kb.BENCH, "rigs")
GROUND = {"product_low_key": "#141619", "sci_dark": "#141619"}     # else the bench's own #c8d0cd sweep
PUSH = dict(by=0.6, duration=2.0)                                   # the strip's push_in: 0.6 m in 2 s
STRIP_T = (0.0, 0.5, 1.0, 1.5, 2.0)

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;width:%(W)dpx;height:%(H)dpx;
overflow:hidden;background:#000}canvas{display:block;width:%(W)dpx;height:%(H)dpx}</style></head><body>
<canvas id="c" width="%(W)d" height="%(H)d"></canvas><script src="stage3d.js"></script><script>
const RIG = new URLSearchParams(location.search).get('rig');
let S, st, c;
window.filmReady = (async () => {
  S = await (await fetch('scene_' + RIG + '.json')).json();
  c = S.cams.hero;
  st = Stage3D.create({canvas: document.getElementById('c'), toneMapping: 'agx', pixelRatio: 2, passes: 64});
  // the rig from the same rigs.json, placed from Blender's bounds of the props (its own would count the knot's and
  // the mark's meshes, which Blender's leaves out: curves) and the hero camera
  const props = st.glb('props.glb', {ao: 'props_ao.png'});
  const rp = st.rig(RIG, S.bounds, {cam: c.pos, url: S.hdri + '.hdr', room: st.glb('sweep_' + RIG + '.glb'),
    mirrors: props.then((g) => { const a = []; g.traverse((x) => { if (x.isMesh && x.material.metalness >= 0.5) a.push(x); }); return a; })});
  await st.ready();
  const R = await rp, d = (a, b) => Math.max(...a.map((v, i) => Math.abs(v - b[i])));
  window.__parity = {n: [R.lights.length, S.lights.length],
    pos: Math.max(...R.lights.map((L, i) => d(L.pos, S.lights[i].pos))),
    up: Math.max(...R.lights.map((L, i) => d(L.up, S.lights[i].up))),
    size: Math.max(...R.lights.map((L, i) => d([L.w, L.h], [S.lights[i].w, S.lights[i].h]))),
    energy_rel: Math.max(...R.lights.map((L, i) => Math.abs(L.energy / S.lights[i].energy - 1))),
    color: Math.max(...R.lights.map((L, i) => d(L.color, S.lights[i].color))),
    rotation: Math.abs(R.rotation - S.rotation.three), strength: Math.abs(R.hdri_strength - S.world_strength)};
  return 'ok';
})();
const pose = (t) => Stage3D.moves.push_in(t, {pos: c.pos, look: c.look, fov: c.vfov, by: %(by)s, duration: %(dur)s});
window.speeds = () => Array.from({length: 51}, (_, i) => { const a = pose(i / 25), b = pose((i + 1) / 25);
  return Math.hypot(...a.pos.map((v, j) => b.pos[j] - v)) * 25; });
window.seek = (t) => {
  st.render(pose(t));
  const g = st.renderer.getContext(); g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, new Uint8Array(4));
};
</script></body></html>
"""


def render(out, names):
    from PIL import Image
    import _filmpage as fp
    W, H = kb.W, kb.H
    work = os.path.join(out, "work")
    web = os.path.join(work, "web")
    os.makedirs(web, exist_ok=True)
    swatch = os.path.join(kb.BENCH, "assets", "polyhaven", kb.SWATCH)
    if not os.path.isdir(swatch):
        r = subprocess.run([sys.executable, os.path.join(HERE, "asset_fetch.py"), kb.BENCH, "polyhaven", kb.SWATCH,
                            "--res", "2k"])
        if r.returncode:
            raise RuntimeError("could not fetch the Poly Haven swatch %s" % kb.SWATCH)
    kb._pattern(os.path.join(work, "pattern.png"))
    lin = kb.lab_to_linear_srgb([lab for _, lab in kb.COLORCHECKER])
    base = dict(patches=np.clip(lin, 0, 1).round(5).tolist(), pattern=os.path.join(work, "pattern.png"),
                swatch=swatch, size=[W, H])
    secs = {}
    if not os.path.isfile(os.path.join(web, "props_ao.png")):        # the props do not depend on the light: once
        secs["props_glb"] = kb._clip(work, dict(base, part="props"), "--glb", "--ao", "2048", "--no-ao-ground",
                                     "--name", "props")
        for f in ("props.glb", "props_ao.png"):
            shutil.copy(os.path.join(work, "models", f), web)
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), web)
    with open(os.path.join(web, "index.html"), "w") as fh:
        fh.write(PAGE % dict(W=W, H=H, by=PUSH["by"], dur=PUSH["duration"]))
    for r in names:
        p = dict(base, rig=r, ground=GROUND.get(r, "#c8d0cd"))
        kb._clip(work, dict(p, part="sweep", dump=os.path.join(web, "scene_%s.json" % r)), "--glb", "--name",
                 "sweep_" + r)
        shutil.copy(os.path.join(work, "models", "sweep_%s.glb" % r), web)
        hid = rigs.get(r)["hdri"]
        shutil.copy(hdri.path(hid), os.path.join(web, hid + ".hdr"))
        secs["cycles_" + r] = kb._clip(work, dict(p, cam="hero"), "--engine", "cycles", "--env", "--seconds", "0.04",
                                       "--fps", "25", "--still", "1", "--name", "cycles_" + r, "--size", "%dx%d" % (W, H))
        Image.open(os.path.join(work, "clips", "cycles_" + r, "still_0001.png")).convert("RGB").save(
            os.path.join(out, "%s_cycles.png" % r))
    port, srv = fp.serve(web)
    parity, speeds = {}, None
    try:
        for r in names:
            t = time.time()
            pg = fp.FilmPage(port, "index.html?rig=" + r, W, H)
            try:
                parity[r] = pg.ev("window.__parity")
                pg.seek(0.0)
                pg.shot(os.path.join(out, "%s_stage3d.png" % r), "png")
                secs["stage3d_" + r] = round(time.time() - t, 1)
                if r == "product_soft":
                    for tt in STRIP_T:
                        pg.seek(tt)
                        pg.shot(os.path.join(work, "push_%.1f.png" % tt), "png")
                    speeds = pg.ev("window.speeds()")
            finally:
                pg.close()
    finally:
        srv.shutdown()
    return secs, parity, speeds


def measure(out, names, secs, parity):
    from PIL import Image
    res = {}
    for r in names:
        with open(os.path.join(out, "work", "web", "scene_%s.json" % r)) as fh:
            sc = json.load(fh)
        cyc, stg = (np.asarray(Image.open(os.path.join(out, "%s_%s.png" % (r, e))).convert("RGB"))
                    for e in ("cycles", "stage3d"))
        reg = sc["regions"]["hero"]
        rows = kb.patch_metrics(cyc, stg, reg["patches"])
        res[r] = dict(hdri=sc["hdri"], ground=GROUND.get(r, "#c8d0cd"), patches=rows,
                      de_engines=kb.summary(rows, "de_engines"),
                      grey_L={e: round(float(kb.srgb8_to_lab(kb.region_mean(im, reg["grey"]))[0]), 2)
                              for e, im in (("cycles", cyc), ("stage3d", stg))},
                      image=kb.image_diff(cyc, stg), placement=parity.get(r),
                      seconds={k: v for k, v in secs.items() if k.endswith("_" + r)})
    return res


def sheet(out, m):
    from PIL import Image, ImageDraw, ImageFont
    W, H = kb.W, kb.H
    font = ImageFont.load_default(size=18)
    cw, ch, head = W // 2, H // 2, 34
    S = Image.new("RGB", (W, len(m) * (head + ch)), (22, 22, 22))
    d = ImageDraw.Draw(S)
    y = 0
    for r, v in m.items():
        de, im = v["de_engines"], v["image"]
        d.text((8, y + 8), "%s  (HDRI %s)   left: CYCLES   right: STAGE3D   ColorChecker dE00 engines %.2f (max %.2f)   "
               "frame mean dE00 %.1f   >10 levels %.1f %%   grey L* %.1f | %.1f" % (
                   r, v["hdri"], de["mean"], de["max"], im["mean_de2000"], im["pct_over_10"], v["grey_L"]["cycles"],
                   v["grey_L"]["stage3d"]), fill=(235, 235, 235), font=font)
        y += head
        for i, e in enumerate(("cycles", "stage3d")):
            S.paste(Image.open(os.path.join(out, "%s_%s.png" % (r, e))).convert("RGB").resize((cw, ch), Image.LANCZOS),
                    (i * cw, y))
        y += ch
    p = os.path.join(out, "rigs_sheet.jpg")
    S.save(p, quality=92)
    return p


def strip(out, speeds):
    """The push_in's frames side by side, and its speed (m/s) at 25 fps under them: one smooth hump, no corner."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = kb.W, kb.H
    font = ImageFont.load_default(size=16)
    tw, th = W // len(STRIP_T), H // len(STRIP_T)
    plot = 150
    S = Image.new("RGB", (tw * len(STRIP_T), th + 30 + plot + 30), (22, 22, 22))
    d = ImageDraw.Draw(S)
    for i, t in enumerate(STRIP_T):
        S.paste(Image.open(os.path.join(out, "work", "push_%.1f.png" % t)).convert("RGB").resize((tw, th), Image.LANCZOS),
                (i * tw, 0))
        d.text((i * tw + 6, th + 6), "t = %.1f s" % t, fill=(235, 235, 235), font=font)
    top, vmax = th + 30, max(speeds)
    pts = [(int(i / (len(speeds) - 1) * (S.width - 20)) + 10, int(top + plot - 6 - v / vmax * (plot - 20)))
           for i, v in enumerate(speeds)]
    d.line(pts, fill=(120, 200, 255), width=2)
    for x, y in pts:
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(120, 200, 255))
    d.text((10, top + plot + 6), "Stage3D.moves.push_in by %.1f m over %.1f s: camera speed per 1/25 s frame (peak %.2f m/s)"
           % (PUSH["by"], PUSH["duration"], vmax), fill=(200, 200, 200), font=font)
    p = os.path.join(out, "push_in_strip.jpg")
    S.save(p, quality=92)
    return p


def main(argv):
    ap = argparse.ArgumentParser(prog="rig_bench.py", description="every light rig in Cycles and Stage3D")
    ap.add_argument("out", nargs="?", default=OUT)
    ap.add_argument("--rigs", help="a comma list (default: every rig in rigs.json)")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    names = a.rigs.split(",") if a.rigs else list(rigs.rigs())
    bad = [r for r in names if r not in rigs.rigs()]
    if bad:
        print("rig_bench: no rig %s (%s)" % (", ".join(bad), ", ".join(rigs.rigs())), file=sys.stderr)
        return 2
    out = os.path.abspath(os.path.expanduser(a.out))
    os.makedirs(out, exist_ok=True)
    try:
        secs, parity, speeds = render(out, names)
    except Exception as e:                       # Blender or the page failed: loud, with its log
        print("rig_bench: %s" % e, file=sys.stderr)
        return 1
    m = measure(out, names, secs, parity)
    old = os.path.join(out, "metrics.json")
    prev = json.load(open(old)) if os.path.isfile(old) else {}
    prev.update(m)
    with open(old, "w") as fh:
        json.dump(prev, fh, indent=1)
    print("[rig_bench] %s" % sheet(out, {r: prev[r] for r in rigs.rigs() if r in prev}))
    if speeds:
        print("[rig_bench] %s" % strip(out, speeds))
    for r in names:
        v = m[r]
        print("[rig_bench] %-16s dE00 engines %.2f mean / %.2f max   frame dE %.1f   placement %s" % (
            r, v["de_engines"]["mean"], v["de_engines"]["max"], v["image"]["mean_de2000"], v["placement"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
