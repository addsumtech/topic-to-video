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

SOFT (--stills, and --film; 2026-12-23). The heartbeat film's user: "从40秒左右到1分多一点，都存在一些虚化的感觉" (from about
40 s to a little past 1:00 it all looks slightly out of focus). It was: depth of field on the near tissue, a fast
denoiser, and no detail finer than ~10 px, in the Blender shots of that stretch AND in the keyframe the user had approved, and no check
said so (blur_qa reads a page's own blurs and leaves CG alone). Measured at a short side of 1080 px (caption ignored):
in 90 px tiles that carry a texture (4-8 px octave, std over TEXTURED), the finest octave over that coarser one. A
picture in focus keeps detail at every size; a soft one runs out of it. `sharp` is the lower quartile over those tiles;
under SOFT the still is reported. Calibrated on that film's frames, the soft shots against the same shots made
again (the user: "新版还可以"), and on eleven delivered films (numbers beside SOFT). It cannot tell a softness that is
MEANT (a shadow on a curtain, haze) from a mistake: look at the still at 100 % and decide.
Edge width does not tell them apart either (tried 2026-12-29): the shots that user called soft have edges as crisp (a
median 1.2-1.8 px) as accepted ones; what they lacked is detail on their surfaces, and that is what this reads.
So it says WHERE (`at`: the soft tiles; render_queue outlines them on its sheet). The Bly film, 2026-12-28, had two SOFT
stills: in one the tiles were the glowing inside of a lamp above a sharp photograph (fine), in the other the whole newspaper
sheet, a scan enlarged 2.5 times (right, and waved off as "coarse ink" because nothing said where, or named that cause).
A tile whose "texture" is an edge in the tile next door, reaching in through the wide blur (more of it than the tile's own
luma varies), is not counted. Leaving burnt-out tiles out as well was tried on ten films and is wrong: on a white page they
are the sharp ones.

    python scripts/surface_qa.py --film <film_dir>     # film_qc "soft": each shot of _plan.json in the film as delivered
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


TEXTURED = 1.5               # luma std of a tile's 4-8 px octave over which it carries a texture to judge
SOFT = 0.35                  # `sharp` of a clean still under which it is soft (heartbeat: soft shots 0.25-0.32, made again 0.41+)
SOFT_FILM = 0.38             # ...of a delivered film's frame: its grain (film_deliver --grain) adds fine detail of its own
SOFT_TILES = 20              # fewer textured tiles than this: nothing to judge (type on a flat ground)


def soft_stats(a):
    """{sharp, tiles, at} of one frame (RGB or luma): SOFT in the docstring; sharp is None when too little of it is
    textured; at: the tiles under SOFT, (x0, y0, x1, y1) as shares of the frame."""
    import numpy as np
    from PIL import Image
    from scipy.ndimage import gaussian_filter as blur
    a = np.asarray(a, dtype="float32")
    L = a if a.ndim == 2 else 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    k = 1080.0 / min(L.shape)
    if k < 1 - 1e-3:                                    # a larger picture is judged at the size a 1080 film shows it
        L = np.asarray(Image.fromarray(L).resize((round(L.shape[1] * k), round(L.shape[0] * k)), Image.LANCZOS))
    L = L[: int(L.shape[0] * (1 - CAPTION))]
    T = 90
    h, w = L.shape[0] // T, L.shape[1] // T
    std = lambda b: b[:h * T, :w * T].reshape(h, T, w, T).std(axis=(1, 3))   # noqa: E731
    fine, coarse = std(L - blur(L, 1)), std(blur(L, 4) - blur(L, 8))
    tex = (coarse > TEXTURED) & (coarse < std(L))
    n = int(tex.sum())
    H, W = L.shape[0] / (1 - CAPTION), L.shape[1]
    at = [tuple(round(float(v), 3) for v in (x * T / W, y * T / H, (x + 1) * T / W, (y + 1) * T / H))
          for y, x in zip(*np.nonzero(tex & (fine < SOFT * coarse)))]
    return {"sharp": round(float(np.percentile(fine[tex] / coarse[tex], 25)), 3) if n >= SOFT_TILES else None, "tiles": n, "at": at}


def soft_where(r):
    """The soft part of a frame in words, for its soft_stats."""
    x0, y0, x1, y1 = (f(v) * 100 for f, v in zip((min, min, max, max), zip(*r["at"])))
    return "%d of its %d textured tiles, within x %.0f-%.0f %%, y %.0f-%.0f %%" % (len(r["at"]), r["tiles"], x0, x1, y0, y1)


def stills(paths):
    """[(path, clay_stats + soft_stats)] for still images, or every .png/.jpg in a folder."""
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
    out = []
    for f in files:
        a = np.asarray(Image.open(f).convert("RGB"), dtype="float32")
        out.append((f, dict(clay_stats(a), **soft_stats(a))))
    return out


def _lumas(mp4, frames):
    """{frame number: luma at full size} of a film, in one decode (a seek per frame decodes from its last keyframe: 57
    of them took 38 s on a 97 s film, one pass 10)."""
    import numpy as np
    want = sorted(set(frames))
    w, h = (int(v) for v in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", mp4],
        capture_output=True, text=True, check=True).stdout.strip().split(",")[:2])
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", mp4, "-vf", "select=" + "+".join("eq(n\\,%d)" % f for f in want),
                          "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    out = {}
    for f in want:
        px = p.stdout.read(w * h)
        if len(px) == w * h:
            out[f] = np.frombuffer(px, np.uint8).reshape(h, w)
    p.stdout.close()
    p.wait()
    if not out:
        raise RuntimeError("could not read frames of %s" % mp4)
    return out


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


def film_soft(d):
    """[(shot number, first frame, end frame, sharp)] for the shots of <d>/_plan.json in the film as delivered: the
    median of three frames of each (at 1/4, 1/2, 3/4); sharp None where fewer than two of them carry a texture."""
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor
    plan = json.load(open(os.path.join(d, "_plan.json"), encoding="utf-8"))
    video = os.path.join(d, plan.get("video", "final.mp4"))
    if not os.path.isfile(video):
        raise FileNotFoundError("surface_qa: no film at %s" % video)
    n = int(plan["frames"])
    cuts = [0] + sorted(int(c) for c in plan.get("cuts") or [] if 0 < c < n) + [n]
    segs = list(zip(cuts, cuts[1:]))
    at = [(i, a + int((b - a) * x)) for i, (a, b) in enumerate(segs) for x in (0.25, 0.5, 0.75)]
    pics = _lumas(video, [f for _i, f in at])
    at = [(i, f) for i, f in at if f in pics]
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) // 2)) as ex:
        got = list(ex.map(lambda j: soft_stats(pics[j[1]])["sharp"], at))
    out = []
    for i, (a, b) in enumerate(segs):
        v = [g for (k, _f), g in zip(at, got) if k == i and g is not None]
        out.append((i + 1, a, b, round(float(np.median(v)), 3) if len(v) > 1 else None))
    return out


def main(argv):
    if argv[:1] == ["--film"] and len(argv) == 2:
        rows = film_soft(os.path.abspath(argv[1]))
        bad = [r for r in rows if r[3] is not None and r[3] < SOFT_FILM]
        if rows and all(r[3] is None for r in rows):
            print("[surface] NOTHING TO JUDGE: no shot has a texture whose finest detail could be read (flat pictures, or a dark film)")
            return 2
        for i, a, b, v in bad:
            print("SOFT   shot %d (frames %d-%d): fine detail %.2f of the coarse (in focus: %.2f and up)" % (i, a, b, v, SOFT_FILM))
        print("[surface] %s  %d of %d shot(s) soft%s" % ("OK" if not bad else "SOFT", len(bad), len(rows), "" if not bad else
              ": open one frame of each at 100 % beside a sharp shot; a CG shot loses its detail to depth of field, a fast "
              "denoiser, a material with none at this size, or a scan or photograph drawn past its own pixels "
              "(references/3d-engines.md, \"Soft or sharp\")"))
        return 1 if bad else 0
    if not argv or (argv[0].startswith("-") and argv[0] != "--stills"):
        print(__doc__.strip().splitlines()[0])
        return 2
    if argv[0] == "--stills":
        rows = stills([a for a in argv[1:] if a != "--json"])
        if "--json" in argv:
            print(json.dumps({os.path.basename(f): r for f, r in rows}))
            return 0
        for f, r in rows:
            soft = r["sharp"] is not None and r["sharp"] < SOFT
            flag = " ".join([w for w, on in (("CLAY", r["clay"] >= CLAY_SHARE), ("SOFT", soft)) if on]) or "ok  "
            print("[surface] %s %s clay share %.3f (report at %.2f; regions share/texture %s), sharp %s (soft under %.2f)"
                  % (flag, os.path.basename(f), r["clay"], CLAY_SHARE, r["regions"][:5], r["sharp"], SOFT))
            if soft:
                print("          soft: " + soft_where(r))
        if any(r["clay"] >= CLAY_SHARE for _f, r in rows):
            print("  CLAY: a lit surface with no texture at its size (a flat material, no detail): give it its material "
                  "(Stage3D.surface / a scan / a real model: references/object-authoring.md), not a flatter light")
        if any(r["sharp"] is not None and r["sharp"] < SOFT for _f, r in rows):
            print("  SOFT: no detail at the finest size: look at it at 100 %; unless the softness is meant, take out the depth "
                  "of field, keep the denoiser from smoothing, give the material detail at this size, move back from a scan or "
                  "photograph drawn past its own pixels (references/3d-engines.md, \"Soft or sharp\")")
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
