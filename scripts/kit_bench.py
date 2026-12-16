#!/usr/bin/env python3
"""kit_bench — the kit's cross-engine bench: ONE fixed scene (blender/kit/scenes/kit_bench.py) rendered by Blender
Cycles and by the three.js stage (Stage3D, from the GLB the same scene exports), compared side by side and by numbers.
Every kit change (HDRIs, materials, light rigs, cross-engine calibration) is judged on it against the baseline sheet.

    python3 scripts/kit_bench.py [<out_dir>] [--label L]     # default out: ~/code_project/film_work/kit_bench/bench/<L>/

The route is the documented one (references/3d-engines.md): Blender builds the scene, `blender_clip.py --glb --ao 2048
--no-ao-ground` exports the props (the sweep is exported apart), `--still 1 --engine cycles` renders it; the stage page
loads those GLBs under the same HDRI at the same strength, one `areaLight` per Blender area light (same watts, same
rectangle), the sweep as the probe's room and AgX, 64 passes at pixelRatio 2. Two cameras: hero (50 mm)
and macro (100 mm), 1920x1080.

Writes cycles_<cam>.png, stage3d_<cam>.png, bench_<label>.jpg (both engines per camera, then 100 % crops of the
chrome sphere, the glass, the scan swatch and the printed mark: Cycles left, stage right) and metrics.json: per
ColorChecker patch each engine's mean sRGB and CIELAB (D50) and dE2000 engine-vs-engine and each-vs-reference; the
grey card; render seconds per engine; an image-level difference per camera and per crop. work/ keeps the inputs.
Exit 0 written, 1 a render failed, 2 usage.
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
SCENE = os.path.join(ROOT, "blender", "kit", "scenes", "kit_bench.py")
HDRI = os.path.join(ROOT, "blender", "kit", "hdri", "studio_small_09_1k.hdr")
BENCH = os.path.expanduser("~/code_project/film_work/kit_bench")
SWATCH = "brown_leather"                       # Poly Haven CC0 scan, fetched once into BENCH/assets/polyhaven/
W, H = 1920, 1080
CAMS = ("hero", "macro")

# ColorChecker Classic reference, CIE L*a*b* (D50, 2 deg), charts made after November 2014: X-Rite (2016), "New color
# specifications for ColorChecker SG and Classic Charts", as transcribed in colour-science
# (colour/characterisation/datasets/colour_checkers/chromaticity_coordinates.py, DATA_COLORCHECKER24_AFTER_NOV2014_CIE_LAB).
COLORCHECKER = (
    ("dark skin", (37.54, 14.37, 14.92)), ("light skin", (64.66, 19.27, 17.5)), ("blue sky", (49.32, -3.82, -22.54)),
    ("foliage", (43.46, -12.74, 22.72)), ("blue flower", (54.94, 9.61, -24.79)),
    ("bluish green", (70.48, -32.26, -0.37)), ("orange", (62.73, 35.83, 56.5)),
    ("purplish blue", (39.43, 10.75, -45.17)), ("moderate red", (50.57, 48.64, 16.67)), ("purple", (30.1, 22.54, -20.87)),
    ("yellow green", (71.77, -24.13, 58.19)), ("orange yellow", (71.51, 18.24, 67.37)), ("blue", (28.37, 15.42, -49.8)),
    ("green", (54.38, -39.72, 32.27)), ("red", (42.43, 51.05, 28.62)), ("yellow", (81.8, 2.67, 80.41)),
    ("magenta", (50.63, 51.28, -14.12)), ("cyan", (49.57, -29.71, -28.32)), ("white 9.5", (95.19, -1.03, 2.93)),
    ("neutral 8", (81.29, -0.57, 0.44)), ("neutral 6.5", (66.89, -0.75, -0.06)), ("neutral 5", (50.76, -0.13, 0.14)),
    ("neutral 3.5", (35.63, -0.46, -0.48)), ("black 2", (20.64, 0.07, -0.46)))
GREY_CARD = 0.18          # Kodak Gray Card R-27: 18 % reflectance -> linear albedo 0.18, L* 49.5

# colour: the ICC D50 white (the chart's reference white), D65 (sRGB's), Bradford adaptation, IEC 61966-2-1 sRGB
D50 = np.array([0.9642, 1.0, 0.8249])
D65 = np.array([0.95047, 1.0, 1.08883])
BRADFORD = np.array([[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]])
SRGB_TO_XYZ = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])


def _adapt(src, dst):
    s, d = BRADFORD @ src, BRADFORD @ dst
    return np.linalg.inv(BRADFORD) @ np.diag(d / s) @ BRADFORD


def lab_to_xyz(lab, white=D50):
    lab = np.asarray(lab, float)
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    e, k = 216 / 24389, 24389 / 27
    t = np.where(f ** 3 > e, f ** 3, (116 * f - 16) / k)
    return t * white


def xyz_to_lab(xyz, white=D50):
    t = np.asarray(xyz, float) / white
    e, k = 216 / 24389, 24389 / 27
    f = np.where(t > e, np.cbrt(t), (k * t + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_linear_srgb(lab):
    """Reference Lab (D50) -> linear sRGB (D65), unclipped: what a patch's albedo is."""
    xyz = lab_to_xyz(lab) @ _adapt(D50, D65).T
    return xyz @ np.linalg.inv(SRGB_TO_XYZ).T


def srgb8_to_lab(rgb):
    """8-bit sRGB (a picture's pixels) -> CIELAB D50, the chart's reference frame."""
    c = np.asarray(rgb, float) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return xyz_to_lab(lin @ SRGB_TO_XYZ.T @ _adapt(D65, D50).T)


def encode_srgb(lin):
    lin = np.clip(np.asarray(lin, float), 0, 1)
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)


def delta_e2000(lab1, lab2):
    """CIEDE2000 (Sharma, Wu & Dalal 2005, Color Res. Appl. 30:21), kL = kC = kH = 1; broadcasts over [..., 3]."""
    L1, a1, b1 = np.moveaxis(np.asarray(lab1, float), -1, 0)
    L2, a2, b2 = np.moveaxis(np.asarray(lab2, float), -1, 0)
    Cb = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    G = 0.5 * (1 - np.sqrt(Cb ** 7 / (Cb ** 7 + 25.0 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dLp, dCp = L2 - L1, C2p - C1p
    dh = h2p - h1p
    dh = np.where(C1p * C2p == 0, 0, np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh)))
    dHp = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh / 2))
    Lbp, Cbp = (L1 + L2) / 2, (C1p + C2p) / 2
    hs = h1p + h2p
    hbp = np.where(C1p * C2p == 0, hs, np.where(np.abs(h1p - h2p) <= 180, hs / 2,
                                                np.where(hs < 360, (hs + 360) / 2, (hs - 360) / 2)))
    T = (1 - 0.17 * np.cos(np.radians(hbp - 30)) + 0.24 * np.cos(np.radians(2 * hbp))
         + 0.32 * np.cos(np.radians(3 * hbp + 6)) - 0.20 * np.cos(np.radians(4 * hbp - 63)))
    dth = 30 * np.exp(-(((hbp - 275) / 25) ** 2))
    Rc = 2 * np.sqrt(Cbp ** 7 / (Cbp ** 7 + 25.0 ** 7))
    Sl = 1 + 0.015 * (Lbp - 50) ** 2 / np.sqrt(20 + (Lbp - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cbp, 1 + 0.015 * Cbp * T
    Rt = -np.sin(np.radians(2 * dth)) * Rc
    return np.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh))


def region_mean(img, box):
    """Mean RGB of img[y0:y1, x0:x1] (box = [x0, y0, x1, y1], pixels); refuses an empty or off-frame box."""
    x0, y0, x1, y1 = (int(v) for v in box)
    h, w = img.shape[:2]
    if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
        raise ValueError("kit_bench: region %s is empty or outside the %dx%d frame" % (box, w, h))
    return img[y0:y1, x0:x1, :3].reshape(-1, 3).mean(0)


def patch_metrics(cyc, stg, boxes):
    """Per ColorChecker patch: each engine's mean sRGB and Lab, dE2000 engine-vs-engine and each-vs-reference."""
    ref = np.array([lab for _, lab in COLORCHECKER])
    rows = []
    for (name, _), box, r in zip(COLORCHECKER, boxes, ref):
        c, s = region_mean(cyc, box), region_mean(stg, box)
        lc, ls = srgb8_to_lab(c), srgb8_to_lab(s)
        rows.append(dict(patch=name, cycles_srgb=np.round(c, 1).tolist(), stage3d_srgb=np.round(s, 1).tolist(),
                         cycles_lab=np.round(lc, 2).tolist(), stage3d_lab=np.round(ls, 2).tolist(),
                         de_engines=round(float(delta_e2000(lc, ls)), 2),
                         de_cycles_ref=round(float(delta_e2000(lc, r)), 2),
                         de_stage3d_ref=round(float(delta_e2000(ls, r)), 2)))
    return rows


def summary(rows, key, worst=3):
    v = np.array([r[key] for r in rows])
    order = np.argsort(-v)[:worst]
    return dict(mean=round(float(v.mean()), 2), max=round(float(v.max()), 2),
                worst=[[rows[i]["patch"], rows[i][key]] for i in order])


def image_diff(a, b):
    """Whole-frame difference of two same-size 8-bit RGB pictures: mean and p95 absolute difference (levels), the share
    of pixels where any channel differs by more than 10 levels, each one's mean luma, and the mean dE2000 on a 1/4-size
    copy (local colour, not edges)."""
    if a.shape != b.shape:
        raise ValueError("kit_bench: frames differ in size %s vs %s" % (a.shape, b.shape))
    d = np.abs(a[..., :3].astype(float) - b[..., :3].astype(float))
    luma = np.array([0.2126, 0.7152, 0.0722])

    def small(x):
        h, w = x.shape[0] // 4 * 4, x.shape[1] // 4 * 4
        return x[:h, :w, :3].astype(float).reshape(h // 4, 4, w // 4, 4, 3).mean((1, 3))
    return dict(mean_abs=round(float(d.mean()), 2), p95_abs=round(float(np.percentile(d.max(-1), 95)), 1),
                pct_over_10=round(float((d.max(-1) > 10).mean() * 100), 2),
                luma_a=round(float((a[..., :3] @ luma).mean()), 2), luma_b=round(float((b[..., :3] @ luma).mean()), 2),
                mean_de2000=round(float(delta_e2000(srgb8_to_lab(small(a)), srgb8_to_lab(small(b))).mean()), 2))


def crop_box(centre, size, w=W, h=H):
    x = int(min(max(centre[0] - size // 2, 0), w - size))
    y = int(min(max(centre[1] - size // 2, 0), h - size))
    return [x, y, x + size, y + size]


# ------------------------------------------------------------------------------------------------ inputs
def _pattern(path):
    """The card behind the glass: a fine grid and lines of type, black on white, so refraction reads."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (1200, 850), (245, 245, 242))
    d = ImageDraw.Draw(im)
    for x in range(0, 1200, 40):
        d.line((x, 0, x, 850), fill=(30, 30, 30), width=3 if x % 200 == 0 else 1)
    for y in range(0, 850, 40):
        d.line((0, y, 1200, y), fill=(30, 30, 30), width=3 if y % 200 == 0 else 1)
    font = ImageFont.load_default(size=64)
    for i, line in enumerate(("REFRACTION 0123", "ABCDEFG abcdefg", "KIT BENCH 4567")):
        d.rectangle((90, 150 + i * 220, 1110, 240 + i * 220), fill=(245, 245, 242))
        d.text((110, 160 + i * 220), line, fill=(200, 40, 30) if i == 1 else (10, 10, 10), font=font)
    im.save(path)


PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;width:%(W)dpx;height:%(H)dpx;
overflow:hidden;background:#000}canvas{display:block;width:%(W)dpx;height:%(H)dpx}</style></head><body>
<canvas id="c" width="%(W)d" height="%(H)d"></canvas><script src="stage3d.js"></script><script>
let S, st;
const metals = (g) => { const a = []; g.traverse((x) => { if (x.isMesh && x.material.metalness >= 0.5) a.push(x); }); return a; };
window.filmReady = (async () => {
  S = await (await fetch('scene.json')).json();
  st = Stage3D.create({canvas: document.getElementById('c'), toneMapping: 'agx', pixelRatio: 2, passes: 64});
  st.hdri('studio.hdr', {intensity: S.world_strength});
  // a Blender area light (w x h m, its h side along `up`, watts) -> the stage's soft box of the same shape and watts
  for (const L of S.lights) st.areaLight({pos: L.pos, aim: L.aim, width: L.w, height: L.h, up: L.up, power: L.energy});
  const props = st.glb('props.glb', {ao: 'props_ao.png'});
  // the sweep is the room: lit, it is what the props reflect and the light they get back (every light aims at the centre);
  // the metals mirror their neighbours (each its own capture)
  st.probe({at: S.lights[0].aim, room: st.glb('sweep.glb'), mirrors: props.then(metals)});
  await st.ready();
  return 'ok';
})();
window.seek = (t) => {
  const c = S.cams[t < 0.5 ? 'hero' : 'macro'], t0 = performance.now();
  st.render({pos: c.pos, look: c.look, fov: c.vfov});
  const g = st.renderer.getContext(); g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, new Uint8Array(4));
  window.__ms = performance.now() - t0;
};
</script></body></html>
"""


def _clip(work, params, *extra):
    cmd = [sys.executable, os.path.join(HERE, "blender_clip.py"), work, SCENE, "--params", json.dumps(params)] + list(extra)
    t = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("blender_clip %s failed:\n%s" % (" ".join(extra), (r.stdout + r.stderr)[-3000:]))
    return round(time.time() - t, 1)


def render(out, label):
    from PIL import Image
    sys.path.insert(0, HERE)
    import _filmpage as fp
    work = os.path.join(out, "work")
    web = os.path.join(work, "web")
    os.makedirs(web, exist_ok=True)
    swatch = os.path.join(BENCH, "assets", "polyhaven", SWATCH)
    if not os.path.isdir(swatch):
        r = subprocess.run([sys.executable, os.path.join(HERE, "asset_fetch.py"), BENCH, "polyhaven", SWATCH,
                            "--res", "2k"])
        if r.returncode:
            raise RuntimeError("could not fetch the Poly Haven swatch %s" % SWATCH)
    _pattern(os.path.join(work, "pattern.png"))
    lin = lab_to_linear_srgb([lab for _, lab in COLORCHECKER])
    base = dict(patches=np.clip(lin, 0, 1).round(5).tolist(), pattern=os.path.join(work, "pattern.png"),
                swatch=swatch, size=[W, H])
    secs = {}
    _clip(work, dict(base, part="props", dump=os.path.join(web, "scene.json")), "--glb", "--ao", "2048",
          "--no-ao-ground", "--name", "props")
    _clip(work, dict(base, part="sweep"), "--glb", "--name", "sweep")
    for f in ("props.glb", "props_ao.png", "sweep.glb"):
        shutil.copy(os.path.join(work, "models", f), web)
    shutil.copy(HDRI, os.path.join(web, "studio.hdr"))
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), web)
    with open(os.path.join(web, "index.html"), "w") as fh:
        fh.write(PAGE % dict(W=W, H=H))
    for cam in CAMS:
        secs["cycles_" + cam] = _clip(work, dict(base, cam=cam), "--engine", "cycles", "--env", "--seconds", "0.04",
                                      "--fps", "25", "--still", "1", "--name", "cycles_" + cam,
                                      "--size", "%dx%d" % (W, H))
        Image.open(os.path.join(work, "clips", "cycles_" + cam, "still_0001.png")).convert("RGB").save(
            os.path.join(out, "cycles_%s.png" % cam))
    port, srv = fp.serve(web)
    try:
        t = time.time()
        p = fp.FilmPage(port, "index.html", W, H)
        secs["stage3d_load"] = round(time.time() - t, 1)
        try:
            for i, cam in enumerate(CAMS):
                t = time.time()
                p.seek(float(i))
                p.shot(os.path.join(out, "stage3d_%s.png" % cam), "png")
                secs["stage3d_" + cam] = round(time.time() - t, 2)
                secs["stage3d_%s_frame" % cam] = round(p.ev("window.__ms") / 1000, 3)
            p.seek(0.0)                          # the first frame compiles the shaders: time a warm one too
            secs["stage3d_hero_warm_frame"] = round(p.ev("window.__ms") / 1000, 3)
        finally:
            p.close()
    finally:
        srv.shutdown()
    return secs


def measure(out, secs):
    from PIL import Image
    with open(os.path.join(out, "work", "web", "scene.json")) as fh:
        sc = json.load(fh)
    img = {(e, c): np.asarray(Image.open(os.path.join(out, "%s_%s.png" % (e, c))).convert("RGB"))
           for e in ("cycles", "stage3d") for c in CAMS}
    reg = sc["regions"]["hero"]
    rows = patch_metrics(img["cycles", "hero"], img["stage3d", "hero"], reg["patches"])
    grey = {}
    for e in ("cycles", "stage3d"):
        m = region_mean(img[e, "hero"], reg["grey"])
        grey[e] = dict(srgb=np.round(m, 1).tolist(), L=round(float(srgb8_to_lab(m)[0]), 2))
    grey["reference"] = dict(srgb=round(float(encode_srgb(GREY_CARD) * 255), 1),
                             L=round(float(xyz_to_lab(np.array([GREY_CARD] * 3) * D50)[0]), 2))
    crops = {}
    for c in CAMS:
        for name, centre in sc["regions"][c]["crops"].items():
            b = crop_box(centre, sc["crop_px"])
            crops[name] = dict(cam=c, box=b, **image_diff(img["cycles", c][b[1]:b[3], b[0]:b[2]],
                                                          img["stage3d", c][b[1]:b[3], b[0]:b[2]]))
    return dict(patches=rows, summary={k: summary(rows, k) for k in ("de_engines", "de_cycles_ref", "de_stage3d_ref")},
                grey_card=grey, seconds=secs, image={c: image_diff(img["cycles", c], img["stage3d", c]) for c in CAMS},
                crops=crops, scene=dict(world_strength=sc["world_strength"], view=sc["view"], look=sc["look"],
                                        lights=len(sc["lights"])))


def sheet(out, label, m):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(size=18)
    small = ImageFont.load_default(size=14)
    cw, ch, head, cp = W // 2, H // 2, 34, m["crops"] and next(iter(m["crops"].values()))
    tile = cp["box"][2] - cp["box"][0]
    per = W // (2 * tile)                                   # crops (Cycles | stage pairs) to a row
    rows = -(-len(m["crops"]) // per)
    S = Image.new("RGB", (W, len(CAMS) * (head + ch) + head + rows * (tile + head)), (22, 22, 22))
    d = ImageDraw.Draw(S)
    y = 0
    for c in CAMS:
        im = m["image"][c]
        d.text((8, y + 8), "%s   left: CYCLES   right: STAGE3D   mean |diff| %.1f  >10 levels %.1f %%  mean dE00 %.1f  "
               "luma %.0f vs %.0f" % (c.upper(), im["mean_abs"], im["pct_over_10"], im["mean_de2000"], im["luma_a"],
                                      im["luma_b"]), fill=(235, 235, 235), font=font)
        y += head
        for i, e in enumerate(("cycles", "stage3d")):
            S.paste(Image.open(os.path.join(out, "%s_%s.png" % (e, c))).convert("RGB").resize((cw, ch), Image.LANCZOS),
                    (i * cw, y))
        y += ch
    s = m["summary"]
    d.text((8, y + 8), "100 %% crops (Cycles | stage)    ColorChecker dE00 engines %.1f (max %.1f)   Cycles-ref %.1f   "
           "stage-ref %.1f    grey card L* %.1f | %.1f (ref %.1f)" % (
               s["de_engines"]["mean"], s["de_engines"]["max"], s["de_cycles_ref"]["mean"], s["de_stage3d_ref"]["mean"],
               m["grey_card"]["cycles"]["L"], m["grey_card"]["stage3d"]["L"], m["grey_card"]["reference"]["L"]),
           fill=(235, 235, 235), font=font)
    y += head
    for i, (name, cr) in enumerate(m["crops"].items()):
        b, yy = cr["box"], y + i // per * (tile + head)
        for j, e in enumerate(("cycles", "stage3d")):
            x = (2 * (i % per) + j) * tile
            S.paste(Image.open(os.path.join(out, "%s_%s.png" % (e, cr["cam"]))).convert("RGB").crop(b), (x, yy))
        d.text((2 * (i % per) * tile + 6, yy + tile + 8), "%s (%s)  |diff| %.1f" % (name, cr["cam"], cr["mean_abs"]),
               fill=(235, 235, 235), font=small)
    d.text((W - 260, y + (rows - 1) * (tile + head) + tile + 8), "kit bench  " + label, fill=(150, 150, 150), font=small)
    path = os.path.join(out, "bench_%s.jpg" % label)
    S.save(path, quality=92)
    return path


def _label():
    r = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "bench"


def main(argv):
    ap = argparse.ArgumentParser(prog="kit_bench.py", description="Cycles vs Stage3D on one fixed scene")
    ap.add_argument("out", nargs="?", help="default ~/code_project/film_work/kit_bench/bench/<label>/")
    ap.add_argument("--label", help="names the sheet bench_<label>.jpg (default: the repo's short HEAD)")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    label = a.label or _label()
    if not label or any(ch in label for ch in "/\\ ") or label.startswith("."):
        print("kit_bench: --label must be one plain word (no slash or space), got %r" % label, file=sys.stderr)
        return 2
    out = os.path.abspath(os.path.expanduser(a.out or os.path.join(BENCH, "bench", label)))
    os.makedirs(out, exist_ok=True)
    try:
        secs = render(out, label)
    except Exception as e:                       # Blender, the page or a fetch failed: loud, with its log
        print("kit_bench: %s" % e, file=sys.stderr)
        return 1
    m = measure(out, secs)
    m["label"] = label
    with open(os.path.join(out, "metrics.json"), "w") as fh:
        json.dump(m, fh, indent=1)
    path = sheet(out, label, m)
    s = m["summary"]
    print("[kit_bench] %s\n[kit_bench] ColorChecker dE00 engines %.2f mean / %.2f max; Cycles vs ref %.2f; stage vs ref "
          "%.2f; seconds %s" % (path, s["de_engines"]["mean"], s["de_engines"]["max"], s["de_cycles_ref"]["mean"],
                                s["de_stage3d_ref"]["mean"], secs))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
