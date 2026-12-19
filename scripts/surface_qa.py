#!/usr/bin/env python3
"""surface_qa.py — is the film's subject a LIT SURFACE or a flat fill? (advisory; references/craft-study.md P0)

WHY. After the 2026-11-10 craft round the user saw "no real difference in the design", and was right: the round's
instruments (rhythm, scale, tonal key) never looked at what the eye sees first between a B&O frame and ours — whether
the subject is a surface the light has modelled. Measured on 28 published films and ours with this instrument:
LIT FRAMES (frames where modelled regions cover >= 5 % of the picture) B&O 0.70-0.87, Dyson 0.85-0.92, Nothing
0.58-0.90, Apple 0.59-0.73 against ours 0.10-0.29. Flat-graphic registers are flat BY DESIGN (Kurzgesagt 0.22,
Notion and Linear 0.00), so the band applies to a film whose subject is a PHYSICAL object.

A frame (480 px wide; the bottom 20 % — the burned caption — ignored; luma blurred sigma 1 so codec noise is not
shading): content = pixels > 24 RGB from the frame's dominant colour; regions = content split at strong edges
(gradient >= 8 /px); a region over 0.5 % of the frame is MODELLED when its luma p95-p5 >= 25.

    python scripts/surface_qa.py <out_dir | film.mp4> [--every 2.0] [--json]
    python scripts/surface_qa.py --stills <design/keyframes | still.png ...> [--json]

ADVISORY: prints the film's numbers beside the band and never fails a render.

CLAY (--stills; 2026-12-19). Three bench rounds built 3D heroes as bare boxes in one flat colour; every blind review and
the user said "flat matte boxes under clay-like light, no material read on the steel". The band above did not see it: a
clay box under an area light is MODELLED (its luma ramps). What it lacks is any fine texture: a real surface at its
screen size carries grain, pores, tool marks, wear; a flat material carries none. Measured on PNG/JPG stills at a short
side of 1080 px (the burned caption, the bottom 20 %, ignored): regions as above; for each region over 1 % of the frame
with mean luma >= 30 that is not a sky (a region reaching the frame's top whose luma ramps with the row alone: a
background gradient), its texture is the MEDIAN |band-pass| (luma blurred sigma 1.5 px minus blurred 6 px: the stage's
1-level dither and JPEG blocks fall under it). A region under 0.12 levels is clay; the still's clay share is their area
over the frame. On the bench keyframes: the elevator page judged finished (board-formed concrete, brushed steel) 0.000
on all three (its least textured region 0.14); the rail pages judged clay 0.311 and 0.537 (x: the bare slabs; the
ground that "reads as sand", 0.119) and 0.276 and 0.378 (y: "chamfered boxes under clay-like light"); flat-graphic films
(ripgrep) 0.000. It MISSES a clay made of many small parts (rail x h1: 0.011, each sleeper under 1 % of the frame;
rail y k1: 0.026): the reviewer's eye stays the judge. A still at or over 0.05 prints a CLAY line: the
builder gives its surfaces their material (Stage3D.surface, a scan, a real model), never a flatter light. Judge PNG
stills: an H.264 encode can smooth a fine texture away.
"""
import json
import os
import subprocess
import sys
from io import BytesIO

BAND = (0.54, 0.92)          # lit frames, physical-product films (B&O, Dyson, Nothing, Apple; craft study 2026-11-11)
LIT_REGION = 0.05            # a frame is lit when modelled regions cover this share of it
RAMP = 25.0                  # a region whose luma spans this (p95-p5) inside it is modelled
EDGE = 8.0                   # gradient (luma/px at 480 px) that splits regions
MIN_REGION = 0.005           # regions smaller than this share of the frame are ignored (type, hairlines, dots)
CAPTION = 0.2


def frame_stats(a):
    """{modelled, flat_area, content} of one RGB frame (H x W x 3, any size)."""
    import numpy as np
    from scipy import ndimage as ndi
    a = np.asarray(a, dtype="float32")
    if a.ndim != 3 or a.shape[2] < 3 or a.shape[0] < 10 or a.shape[1] < 10:
        raise ValueError("surface_qa: expected an RGB frame, got shape %r" % (a.shape,))
    a = a[: int(a.shape[0] * (1 - CAPTION)), :, :3]
    q = (a // 24).astype(int)
    codes = q[..., 0] * 10000 + q[..., 1] * 100 + q[..., 2]
    vals, cnt = np.unique(codes, return_counts=True)
    bg = a[codes == vals[cnt.argmax()]].mean(axis=0)
    content = np.linalg.norm(a - bg, axis=-1) > 24
    L = ndi.gaussian_filter(0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2], 1.0)
    gy, gx = np.gradient(L)
    G = np.hypot(gx, gy)
    lab, k = ndi.label(content & (G < EDGE))
    area = np.bincount(lab.ravel(), minlength=k + 1)
    modelled = flat = 0
    for r in np.where(area > MIN_REGION * content.size)[0]:
        if r == 0:
            continue
        v = L[lab == r]
        rng = float(np.percentile(v, 95) - np.percentile(v, 5))
        if rng >= RAMP:
            modelled += int(area[r])
        elif rng < 12:
            flat += int(area[r])
    n = float(content.size)
    return {"modelled": modelled / n, "flat_area": flat / n, "content": float(content.mean())}


CLAY_TEXTURE = 0.12          # median |band-pass| (luma levels) under which a region carries no texture (bench: 0.14 vs <= 0.10)
CLAY_REGION = 0.01           # regions over this share of the frame
CLAY_SHARE = 0.05            # a still whose clay regions cover this share of the frame is reported (bench: 0.007 vs >= 0.065)


def clay_stats(a):
    """{clay, regions: [(share, texture)]} of one RGB still (H x W x 3, any size): CLAY in the docstring."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage as ndi
    a = np.asarray(a, dtype="float32")
    if a.ndim != 3 or a.shape[2] < 3 or min(a.shape[:2]) < 64:
        raise ValueError("surface_qa: expected an RGB still, got shape %r" % (a.shape,))
    k = 1080.0 / min(a.shape[:2])
    if abs(k - 1) > 1e-3:
        im = Image.fromarray(np.clip(a[..., :3], 0, 255).astype("uint8"))
        a = np.asarray(im.resize((round(a.shape[1] * k), round(a.shape[0] * k)), Image.LANCZOS), dtype="float32")
    a = a[: int(a.shape[0] * (1 - CAPTION)), :, :3]
    Lf = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    band = np.abs(ndi.gaussian_filter(Lf, 1.5) - ndi.gaussian_filter(Lf, 6.0))
    w = 480
    h = round(a.shape[0] * w / a.shape[1])
    s = np.asarray(Image.fromarray(a.astype("uint8")).resize((w, h), Image.BILINEAR), dtype="float32")
    q = (s // 24).astype(int)
    codes = q[..., 0] * 10000 + q[..., 1] * 100 + q[..., 2]
    vals, cnt = np.unique(codes, return_counts=True)
    bg = s[codes == vals[cnt.argmax()]].mean(axis=0)
    content = np.linalg.norm(s - bg, axis=-1) > 24
    L = ndi.gaussian_filter(0.299 * s[..., 0] + 0.587 * s[..., 1] + 0.114 * s[..., 2], 1.0)
    gy, gx = np.gradient(L)
    lab, n = ndi.label(content & (np.hypot(gx, gy) < EDGE))
    area = np.bincount(lab.ravel(), minlength=n + 1)
    big = np.asarray(Image.fromarray(lab.astype("int32")).resize((Lf.shape[1], Lf.shape[0]), Image.NEAREST))
    regions, clay = [], 0.0
    for r in np.where(area > CLAY_REGION * content.size)[0]:
        if r == 0 or L[lab == r].mean() < 30:
            continue
        t = float(np.median(band[big == r]))
        share = float(area[r]) / content.size
        if t < CLAY_TEXTURE and _sky(L, lab == r):
            continue
        regions.append((round(share, 3), round(t, 3)))
        if t < CLAY_TEXTURE:
            clay += share
    return {"clay": round(clay, 3), "regions": sorted(regions, reverse=True)}


def _sky(L, m):
    """A sky or a backdrop gradient, not a surface: the region reaches the frame's top, its luma ramps (>= 8 levels, or
    any ramp when it spans the whole width) and the row alone explains it (within 3 levels): a screen-space gradient
    behind the scene (the rail page's sky). A flat face cut by the top edge is not one: it does not ramp."""
    import numpy as np
    if not m[0].any():
        return False
    v = L[m]
    if np.percentile(v, 95) - np.percentile(v, 5) < 8 and not (m[:, 0].any() and m[:, -1].any()):
        return False                                    # a faint gradient counts only across the whole width
    rows = np.where(m, L, 0).sum(axis=1) / np.maximum(m.sum(axis=1), 1)
    res = (L - rows[:, None])[m]
    return float(np.percentile(res, 95) - np.percentile(res, 5)) < 3


def stills(paths):
    """[(path, clay_stats)] for still images, or every .png/.jpg in a folder."""
    import numpy as np
    from PIL import Image
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith((".png", ".jpg", ".jpeg")))
        elif os.path.isfile(p):
            files.append(p)
        else:
            raise FileNotFoundError("surface_qa: no still at %s" % p)
    if not files:
        raise FileNotFoundError("surface_qa: no .png/.jpg stills in %s" % " ".join(paths))
    return [(f, clay_stats(np.asarray(Image.open(f).convert("RGB"), dtype="float32"))) for f in files]


def _grab(mp4, t):
    import numpy as np
    from PIL import Image
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % t, "-i", mp4, "-frames:v", "1", "-vf", "scale=480:-2",
                        "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        raise RuntimeError("could not read a frame at %.2fs of %s: %s" % (t, mp4, r.stderr.decode()[-200:]))
    return np.asarray(Image.open(BytesIO(r.stdout)).convert("RGB"))


def _beats(out_dir):
    """[(first_frame, last_frame, fps, shot)] of a rendered film dir, or [] when it has no render record."""
    rec, sb = os.path.join(out_dir, ".render_record.json"), os.path.join(out_dir, "storyboard.json")
    if not (os.path.isfile(rec) and os.path.isfile(sb)):
        return []
    segs = json.load(open(rec)).get("segments") or []
    board = json.load(open(sb, encoding="utf-8"))
    slides, fps = board.get("slides") or [], float((board.get("meta") or {}).get("fps") or 30)
    return [(int(a), int(b), fps, (slides[i].get("shot") or slides[i].get("blender", {}).get("id") or "?")
             if i < len(slides) else "?") for i, (a, b, *_rest) in enumerate(segs)]


def measure(path, every=2.0):
    import numpy as np
    mp4, beats = path, []
    if os.path.isdir(path):
        rec = os.path.join(path, ".render_record.json")
        name = json.load(open(rec)).get("out", "out.mp4") if os.path.isfile(rec) else "out.mp4"
        mp4 = os.path.join(path, name)
        beats = _beats(path)
    if not os.path.isfile(mp4):
        raise FileNotFoundError("surface_qa: no film at %s" % mp4)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4],
                               capture_output=True, text=True).stdout or 0)
    if dur <= 1.0:
        raise RuntimeError("surface_qa: %s is too short to sample (%.2fs)" % (mp4, dur))
    ts = list(np.arange(min(1.0, dur / 4), dur - 0.3, every))
    # every beat gets at least one sample at its middle, so a short beat is never invisible in the per-beat list
    for a, b, fps, _shot in beats:
        if not any(a / fps <= t <= b / fps for t in ts):
            ts.append((a + b) / 2 / fps)
    ts.sort()
    rows = [frame_stats(_grab(mp4, t)) for t in ts]
    m = np.array([r["modelled"] for r in rows])
    out = {"frames": len(rows), "lit_frames": round(float((m >= LIT_REGION).mean()), 2),
           "modelled_mean": round(float(m.mean()), 3)}
    if beats:
        per = []
        for i, (a, b, fps, shot) in enumerate(beats):
            mine = [float(v) for t, v in zip(ts, m) if a / fps <= t <= b / fps]
            per.append({"beat": i + 1, "shot": shot, "lit": round(float(np.mean([v >= LIT_REGION for v in mine])), 2)})
        out["beats"] = per
    return out


def main(argv):
    if not argv or (argv[0].startswith("-") and argv[0] != "--stills"):
        print(__doc__.strip().splitlines()[0])
        return 2
    if argv[0] == "--stills":
        rows = stills([a for a in argv[1:] if a != "--json"])
        if "--json" in argv:
            print(json.dumps({os.path.basename(f): r for f, r in rows}))
            return 0
        for f, r in rows:
            flag = "CLAY" if r["clay"] >= CLAY_SHARE else "ok  "
            print("[surface] %s %s clay share %.3f (report at %.2f; regions share/texture %s)"
                  % (flag, os.path.basename(f), r["clay"], CLAY_SHARE, r["regions"][:5]))
        if any(r["clay"] >= CLAY_SHARE for _f, r in rows):
            print("  CLAY: a lit surface with no texture at its size (a flat material, no detail): give it its material "
                  "(Stage3D.surface / a scan / a real model: references/object-authoring.md), not a flatter light")
        return 0
    every = float(argv[argv.index("--every") + 1]) if "--every" in argv else 2.0
    r = measure(os.path.abspath(argv[0]), every)
    if "--json" in argv:
        print(json.dumps(r))
        return 0
    lo, hi = BAND
    where = "below" if r["lit_frames"] < lo else ("above" if r["lit_frames"] > hi else "inside")
    print("[surface] %d frames sampled; lit frames %.2f (published product films %.2f-%.2f: %s); mean modelled share %.3f"
          % (r["frames"], r["lit_frames"], lo, hi, where, r["modelled_mean"]))
    print("  the band applies to a PHYSICAL subject (a product, a machine, a part); a flat-graphic register is flat by design")
    flat = [b for b in r.get("beats") or [] if b["lit"] < 0.5]
    if flat:
        # the film-wide share mixes object beats with diagram beats: an explainer about a product (the ANC film,
        # 2026-11-11: every object beat lit, 11 of 24 beats waves and timelines) sits below the band with nothing
        # to fix. Read the list: an OBJECT drawn flat is the finding, a diagram drawn flat is the register.
        print("  flat beats (judge each: is its subject a physical object, or a diagram that is flat by design?):")
        for b in flat:
            print("    beat %d  %s  (lit %.2f)" % (b["beat"], b["shot"], b["lit"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
