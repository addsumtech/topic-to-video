#!/usr/bin/env python3
"""picture_glide_qa — does a PICTURE under a moving camera glide, or step? Read from the pixels.

    python3 scripts/picture_glide_qa.py <out_dir>                 # every beat of out.mp4 (the render record's spans)
    python3 scripts/picture_glide_qa.py <promo_dir> [--spec=promo.json] [--video=out.mp4]   # a promo film's page shots
    python3 scripts/picture_glide_qa.py --clip <file.mp4> [--from=F --to=F]
    python3 scripts/picture_glide_qa.py --calibrate                # synthetic glide vs whole-pixel staircase

WHY. jitter_qa judges TYPE against the DOM's own geometry, and it says so: pictures are out of its scope. shake_qa
judges a frame that vibrates in place (path / net), and a staircase is not a vibration — it walks the right way in
uneven steps. So a screenshot under a page camera that was re-laid out every frame (its box rounded to whole pixels
at each new zoom) trembled in a delivered zh film — the viewer saw "文字和图像抖动" — while jitter_qa measured only
the overlay labels and shake_qa said OK. This is the instrument for the picture itself.

HOW. Per beat, textured tiles on a grid; for every consecutive frame pair, each tile's shift by phase correlation
with a sub-pixel peak (skimage, upsample 20). A camera move is smooth, so each tile's shift series is smooth too:
the error is the series minus its own smoothed self (Savitzky-Golay, 9 frames, quadratic). A glide leaves ~0.02 px;
a whole-pixel staircase at sub-pixel speeds leaves 0.2-0.5 px with 1 px pops. Per beat the verdict is the MEDIAN
tile's RMS error (a moving overlay or a reveal disturbs a few tiles, not the median) over the frames that MOVE under
a CAMERA: pairs where one field (a pan plus a push) explains the tiles' shifts better than it leaves unexplained
(camera_moves). Line art redrawn with a value, each tile turning its own way, is content, not a picture under a camera.

EXIT 0 every beat glides · 1 a beat steps · 2 nothing to judge.
"""
import json
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FAIL_RMS = 0.12      # px; calibrated below: a glide 0.01-0.04, a staircase 0.2+
FAIL_SHIMMER = 0.04  # sharpness change a frame on creeping pairs (sharpness()): see SHARP_FLOOR for what it was measured on
# Sharpness is read after a 1 px Gaussian. Without it the finest layer is the grain, which x264 keeps less of on a B-frame
# than on the P-frame beside it: that alone changed it by 3-14 % a frame, and 14 of the 27 shots of the Costco film
# "shimmered" (every creeping shot of every delivered film did, 2026-12-29). With it: codec and grain 1-2.4 %, a creep drawn
# with a good filter 0.3-2.5 %, two pages of text and four pictures creeping bilinearly 4.2-16 % at 0.17 px a frame and
# 9-32 % at 0.4; of the seven creeping shots measured in four delivered films three are left (5.5, 7 and 14 %), not seven.
SHARP_FLOOR = 8.0    # a tile under this has no detail to pulse (the old floor of 50 on the unsmoothed picture)
POP = 0.6            # px; a single pair's error this large is a visible jump
SEAM = 12            # frames at each beat edge left out (the cut / dissolve)
TILE = 160
# A tile judges a shift only in the directions its texture pins down above the grain (structure()): both when the
# smaller eigenvalue clears this floor, else only ACROSS its one strong direction when the larger clears twice it, else
# none. Measured on the v4.0.0 bench films (2026-12-02, film_deliver's grain 3): the smaller eigenvalue of grain-only and
# one-directional tiles (dusk sky ramps, s11's beams, s20's limb bands) 0.01-0.03, ridges 0.5-1.7; the larger of a sky
# ramp 0.03-0.10, of a beam or band 0.2-70. Shifts along a ramp, beam or band were all grain: the sky film's s02 (a
# locked camera; the caption sits below the tiles, which stop at 80 %), s11 (a glow brightening) and s19 (the sky
# recomputed) read 0.12-0.13 px "STEPS" from six to ten such tiles while every ridge tile measured a shift of exactly 0.
CORNER_FLOOR = 0.08


def sharpness(tile):
    """How much fine detail a tile holds: the variance of its Laplacian after a 1 px Gaussian (see FAIL_SHIMMER)."""
    from scipy import ndimage as _ndi
    return float(_ndi.laplace(_ndi.gaussian_filter(tile, 1.0)).var())


def structure(tile):
    """(smaller, larger eigenvalue, unit direction (x, y) of the larger) of the tile's structure tensor: mean gradient
    products in grey levels^2 per px^2, after a 1 px Gaussian so the delivery grain is not read as texture. The smaller
    says how well the tile pins a shift down in BOTH directions (Shi & Tomasi's "good features to track"); a sky ramp,
    a beam or a limb band has one strong direction and none across it, so a shift ALONG it is unmeasurable and phase
    correlation returns the grain there."""
    from scipy import ndimage as _ndi
    gy, gx = np.gradient(_ndi.gaussian_filter(tile, 1.0))
    a, b, c = float((gx * gx).mean()), float((gx * gy).mean()), float((gy * gy).mean())
    r = np.sqrt((a - c) ** 2 + 4 * b * b)
    lo, hi = 0.5 * ((a + c) - r), 0.5 * ((a + c) + r)
    v = np.array([b, hi - a]) if abs(b) > 1e-12 else (np.array([1.0, 0.0]) if a >= c else np.array([0.0, 1.0]))
    return lo, hi, v / np.linalg.norm(v)


def _probe(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,nb_frames,r_frame_rate",
                          "-of", "json", video], capture_output=True, text=True).stdout
    streams = (json.loads(out or "{}") or {}).get("streams") or []
    if not streams:
        raise SystemExit("[picture_glide] %s: no video stream (missing or unreadable file)" % video)
    st = streams[0]
    num, den = st["r_frame_rate"].split("/")
    return int(st["width"]), int(st["height"]), int(st.get("nb_frames") or 0), float(num) / float(den)


def frames(video, a, b, W, H, fps):
    """Gray frames a..b (inclusive) at full resolution, decoded once in order."""
    # FRAME-EXACT: an input seek (`-ss` before `-i`) lands on a keyframe and can hand back the first frame twice — a
    # zero shift followed by the real one, which read as a 0.4 px "pop" on the first pair of every span
    # ...and it STOPS at b: `select` alone dropped the frames after the span while ffmpeg decoded on to the end of the
    # film, for every span (audit 2026-11-15, step 7). The same frames.
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf", "select=between(n\\,%d\\,%d)" % (a, b), "-vsync", "0",
           "-frames:v", str(int(b) - int(a) + 1), "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = W * H
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(H, W).astype(np.float32)
    p.wait()


def tiles_for(W, H, cols=None, rows=None, top=0.06, bottom=0.80):
    # the grid follows the frame: ~one tile per 220 px each way (8 x 4 at 16:9, 4 x 6 at 9:16), so a portrait frame is
    # sampled down its height and not along one band of it
    cols = cols or max(3, int(round((W - TILE) / 220)))
    rows = rows or max(3, int(round(H * (bottom - top) / 220)))
    xs = np.linspace(TILE, W - 2 * TILE, cols).astype(int)
    ys = np.linspace(H * top, H * bottom - TILE, rows).astype(int)
    return [(int(x), int(y)) for y in ys for x in xs]


class _Film:
    """The film decoded ONCE, in order, handing each span its frames: spans pulled one by one with `select` decoded the
    film from its start up to every span (27 shots of a 2-minute film: ~50,000 decoded 1080p frames instead of 3,700,
    an hour under load, 2026-11-18). Spans must be asked for in increasing order; frames between them are skipped."""
    def __init__(self, video, W, H):
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", video, "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                                  stdout=subprocess.PIPE)
        self.n, self.W, self.H, self.at = W * H, W, H, 0

    def span(self, a, b):
        assert a >= self.at, "spans out of order (%d after %d)" % (a, self.at)
        while self.at <= b:
            buf = self.p.stdout.read(self.n)
            if len(buf) < self.n:
                return
            i, self.at = self.at, self.at + 1
            if i >= a:
                yield np.frombuffer(buf, np.uint8).reshape(self.H, self.W).astype(np.float32)

    def close(self):
        self.p.stdout.close()
        self.p.kill()
        self.p.wait()


def _jobs(argv, n):
    from _common import argflag
    j = argflag(argv, "jobs", None)
    return max(1, min(n, int(j) if j else max(1, (os.cpu_count() or 2) // 2)))


def _judge_group(job):
    """One worker: its spans, in order, from one decode of the film (single-threaded maths: see _judge_parallel)."""
    video, W, H, fps, group, ordered = job
    film = _Film(video, W, H) if ordered else None
    try:
        return [(beat, judge_span(video, a, b, W, H, fps, film)) for beat, a, b in group]
    finally:
        if film is not None:
            film.close()


def _judge_parallel(video, W, H, fps, todo, ordered, jobs):
    """The spans split into `jobs` contiguous groups of about equal frames, judged in separate processes, each with ONE
    maths thread: a tile match is 3.5 ms alone but 64 ms when every process's BLAS starts a thread per core (13 checks
    side by side, 2026-11-18: this check ran past an hour)."""
    if not todo:
        return {}
    total, groups, acc = sum(b - a for _, a, b in todo), [[]], 0
    for t in todo:
        if acc >= total * len(groups) / jobs and groups[-1] and len(groups) < jobs:
            groups.append([])
        groups[-1].append(t)
        acc += t[2] - t[1]
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[k] = "1"
    work = [(video, W, H, fps, g, ordered) for g in groups]
    if len(work) == 1:
        out = _judge_group(work[0])
    else:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(len(work)) as pool:
            out = [r for rs in pool.map(_judge_group, work) for r in rs]
    return dict(out)


def judge_span(video, a, b, W, H, fps, film=None):
    from skimage.registration import phase_cross_correlation
    from scipy.signal import savgol_filter
    tl = tiles_for(W, H)
    prev = None
    shifts = {t: [] for t in tl}      # what each tile can measure: both directions, the one across it, or nothing (nan)
    raw = {t: [] for t in tl}         # the full 2-D reading of every tile with contrast (std >= 6): the shimmer's input
    sharp = {t: [] for t in tl}
    across = {t: [] for t in tl}      # per pair: None (the tile measures both directions) or the one direction it measures
    for k, fr in enumerate(film.span(a, b) if film is not None else frames(video, a, b, W, H, fps)):
        for t in tl:
            x, y = t
            sharp[t].append(sharpness(fr[y:y + TILE, x:x + TILE]))
        if prev is not None:
            for t in tl:
                x, y = t
                p0, p1 = prev[y:y + TILE, x:x + TILE], fr[y:y + TILE, x:x + TILE]
                if p0.std() < 6:
                    raw[t].append((np.nan, np.nan))
                    shifts[t].append((np.nan, np.nan))
                    across[t].append(None)
                    continue
                sh, err, _ = phase_cross_correlation(p0, p1, upsample_factor=20, normalization=None)
                raw[t].append((sh[1], sh[0]))
                lo, hi, e = structure(p0)
                if hi < 2 * CORNER_FLOOR:
                    shifts[t].append((np.nan, np.nan))
                    across[t].append(None)
                    continue
                if lo < CORNER_FLOOR:           # one direction only: keep the shift across it, the part it measures
                    k = sh[1] * e[0] + sh[0] * e[1]
                    sh = (k * e[1], k * e[0])
                shifts[t].append((sh[1], sh[0]))
                across[t].append(e if lo < CORNER_FLOOR else None)
        prev = fr
    # The step error is judged on what each tile can measure. The shimmer is judged as it always was, on every tile
    # with contrast: a sharpness pulse needs no shift measured, and leaving the ramps out of its median turned content
    # acts into shimmer (the sky film's fan swinging into a ruler, a diagram's travelling waves: 13-27 %, 2026-12-02).
    per_tile, _, worst_pop = _analyse(shifts, across, sharp, tl, W, H, savgol_filter)
    _, shimmer, _ = _analyse(raw, {t: [None] * len(raw[t]) for t in tl}, sharp, tl, W, H, savgol_filter)
    sh = float(np.median(shimmer)) if len(shimmer) >= 3 else None
    if len(per_tile) < 3:
        return None if not per_tile and sh is None else {"rms": None, "tiles": len(per_tile), "pop": worst_pop, "shimmer": sh}
    return {"rms": float(np.median(per_tile)), "tiles": len(per_tile), "pop": worst_pop, "shimmer": sh}


def creeping(shifts, keys, n_pairs, mags):
    """Per frame pair: does the whole picture creep — its median shift vector, held over 9 pairs, over 0.03 px, and its
    75th-percentile tile under 0.9 px? A creep is one sustained direction; the grain's median turns every pair (and
    lands on the sub-pixel step, 0.05, by chance on a pair in ten). shifts: {tile: [(dx, dy) | (nan, nan)]}; mags:
    [pair, tile] magnitudes."""
    if not (keys and n_pairs) or not mags.size:
        return np.zeros(n_pairs, bool)
    p75 = np.nanpercentile(mags, 75, axis=1)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)   # a pair no tile could read: its median is nan, not a creep
            vec = np.array([[np.nanmedian([shifts[t][i][c] if i < len(shifts[t]) else np.nan for t in keys]) for c in (0, 1)]
                            for i in range(n_pairs)])
    vec = np.nan_to_num(vec)
    held = np.stack([np.convolve(vec[:, c], np.ones(9) / 9, mode="same") for c in (0, 1)], 1)
    return (np.hypot(held[:, 0], held[:, 1]) > 0.03) & (p75 < 0.9)


def camera_moves(fld, off):
    """Per frame pair: is what moves a CAMERA — one field (a pan and a push) that explains the tiles' shifts better than
    it leaves unexplained, over 9 pairs (a staircase's held pairs sit between its steps)? Line art REDRAWN with a value
    (a cone closing as n counts up, a ray swinging with an angle) moves each tile its own way and the field explains
    less than is left (the diamond film's cone, 2026-12-18: off 1.3-1.7x the field on every moving pair, read as
    0.133 px "STEPS" on a shot with no camera and no picture); a camera's pan or push is explained down to the grain and
    parallax (a panel sliding across: off 0.4-0.85x). A pair the field cannot be fitted on (under 3 tiles) is judged as
    before."""
    k = np.ones(9) / 9
    known = ~np.isnan(fld)
    f = np.convolve(np.nan_to_num(fld), k, mode="same")
    o = np.convolve(np.nan_to_num(off), k, mode="same")
    return ~known | (o < f)


def _analyse(shifts, across, sharp, tl, W, H, savgol_filter):
    """(per-tile step RMS, per-tile shimmer, worst pair) from the tiles' shift series."""
    # THE CAMERA IS COHERENT; AN ELEMENT IS LOCAL. Per pair, the tiles' shifts are fitted with one field — a translation
    # plus a uniform scale about the frame centre (a pan and a push) — refitted once without the worst tile; a tile more
    # than LOCAL px off the field on that pair is watching its OWN element move (a card popping in, a label rising) and
    # that pair is not counted for it. A whole-page staircase is in the field itself, so it is still measured; measured
    # on a 9:16 beat whose shapes pop in one by one, the acts alone read 0.230 px against 0.081 for the camera alone.
    keys = [t for t in tl if len(shifts[t]) and not np.isnan(np.array(shifts[t], float)).any()]
    n_pairs = max((len(shifts[t]) for t in tl), default=0)
    local = {t: np.zeros(n_pairs, bool) for t in tl}
    LOCAL = 0.4
    # per pair: how far the field moves the tiles (RMS) and how far the tiles are off it (RMS); nan where unknown
    fld, off = np.full(n_pairs, np.nan), np.full(n_pairs, np.nan)
    for i in range(n_pairs):
        pts = [(t, shifts[t][i], across[t][i]) for t in keys if i < len(shifts[t]) and not np.isnan(shifts[t][i][0])]
        if len(pts) < 3:
            continue
        use = list(range(len(pts)))
        for _ in range(2):
            A, bx, by = [], [], []
            for j in use:
                (x, y), (dx, dy), e = pts[j]
                cx_, cy_ = x + TILE / 2 - W / 2, y + TILE / 2 - H / 2
                if e is None:
                    A.append([1, 0, cx_]); bx.append(dx)
                    A.append([0, 1, cy_]); bx.append(dy)
                else:                       # a one-directional tile constrains the field across itself only
                    A.append([e[0], e[1], e[0] * cx_ + e[1] * cy_]); bx.append(dx * e[0] + dy * e[1])
            sol, *_ = np.linalg.lstsq(np.array(A, float), np.array(bx, float), rcond=None)
            res = []
            for j, ((x, y), (dx, dy), e) in enumerate(pts):
                cx_, cy_ = x + TILE / 2 - W / 2, y + TILE / 2 - H / 2
                fx, fy = sol[0] + sol[2] * cx_, sol[1] + sol[2] * cy_
                res.append(np.hypot(dx - fx, dy - fy) if e is None else abs((dx - fx) * e[0] + (dy - fy) * e[1]))
            worst = int(np.argmax([res[j] for j in use]))
            if len(use) > 3 and res[use[worst]] > LOCAL:
                use.pop(worst)
            else:
                break
        for j, (t, _, _) in enumerate(pts):
            if res[j] > LOCAL:
                local[t][i] = True
        pred = []                           # the field's move at every tile, measured as its residual is
        for (x, y), _, e in pts:
            fx, fy = sol[0] + sol[2] * (x + TILE / 2 - W / 2), sol[1] + sol[2] * (y + TILE / 2 - H / 2)
            pred.append(np.hypot(fx, fy) if e is None else abs(fx * e[0] + fy * e[1]))
        pred = np.array(pred)
        fld[i], off[i] = float(np.sqrt((pred ** 2).mean())), float(np.sqrt((np.array(res) ** 2).mean()))
    camera = camera_moves(fld, off)
    mags = np.array([[np.hypot(*shifts[t][i]) if i < len(shifts[t]) and not np.isnan(shifts[t][i][0]) else np.nan for t in keys]
                     for i in range(n_pairs)]) if keys and n_pairs else np.zeros((0, 0))
    # the CAMERA creeps when the typical tile moves (median > 0.03 px) and the fast ones stay under a pixel (p75 < 0.9):
    # on a held page whose cards pop in one by one, the median is still — that is an act settling, not a creep.
    # The typical move is the MEDIAN SHIFT (a vector), not the median of the tiles' magnitudes: the delivery grain reads
    # as a small shift in a random direction on every tile of a held picture, so its magnitudes sit near 0.05 px while
    # their median vector is ~0; a creep moves every tile the same way. Judged on magnitudes, the Claude film's held
    # composer (s13) and prompt (s29) "shimmered" 4-6 % on frames that were identical before the grain (2026-12-04).
    frame_creeps = creeping(shifts, keys, n_pairs, mags)
    per_tile = []
    shimmer = []
    worst_pop = 0.0
    for t, s in shifts.items():
        arr = np.array(s, float)
        if len(arr) < 12 or np.isnan(arr).mean() > 0.2:
            continue
        loc = local[t][:len(arr)]
        keep = ~np.isnan(arr).any(1)
        arr, loc = arr[keep], loc[keep]
        if len(arr) < 12:
            continue
        # a pair where this tile watched its own element: replaced by the camera's path through it, never counted
        if loc.any() and (~loc).sum() >= 4:
            idx = np.arange(len(arr))
            for c in (0, 1):
                arr[loc, c] = np.interp(idx[loc], idx[~loc], arr[~loc, c])
        mag = np.hypot(arr[:, 0], arr[:, 1])
        # JUDGE THE SLOW STRETCHES. A whole-pixel staircase is visible where the picture moves under a few px a frame
        # (a drift, the tail of a move settling); a fast move's own acceleration (49 -> 39 -> 31 px a frame) is not a
        # staircase, but a 9-frame quadratic cannot follow it and reported it as one. So the error counts only on pairs
        # moving 0.05-6 px that are 4+ pairs away from any faster pair.
        fast = mag > 6
        near_fast = np.convolve(fast.astype(float), np.ones(9), mode="same") > 0
        moving = (mag > 0.05) & ~near_fast & ~np.convolve(loc.astype(float), np.ones(5), mode="same").astype(bool) \
            & camera[:len(keep)][keep]
        if moving.sum() < 6:
            continue
        smooth = np.stack([savgol_filter(arr[:, i], 9, 2) for i in (0, 1)], 1)
        e = np.hypot(*(arr - smooth).T)
        # SHIMMER: on a picture creeping under a pixel a frame, the resample is crisp on a whole pixel and soft half-way,
        # so its sharpness pulses at speed x 30 Hz — at 0.17 px a frame a 5 Hz flicker read as 抖动 although the position
        # glides. Measured as the frame-to-frame change of the tile's sharpness() on CREEPING pairs.
        sv = np.array(sharp[t], float)
        sv = sv[1:][keep] if len(sv) > len(keep) else sv[:len(keep)][keep]
        # only where the WHOLE picture creeps (its 75th-percentile tile under 0.9 px a frame): the centre of a real push
        # is always slow, and a push is a move, not a creep
        creep = (mag > 0.03) & (mag < 0.9) & (frame_creeps & camera)[keep] & ~np.convolve(loc.astype(float), np.ones(5), mode="same").astype(bool)
        # a flicker is seen as one only over a couple of its cycles: at the 3-7 Hz of a creep that is ~12 frames. A
        # decisive move's landing passes the creep band for a few frames — a settle, not a shimmer — and is not judged.
        if creep.sum() >= 12 and sv.mean() > SHARP_FLOOR:
            rel = sv / sv.mean()
            d = np.abs(np.diff(rel))[creep[1:]]
            if len(d) >= 5:
                shimmer.append(float(np.percentile(d, 90)))
        per_tile.append(float(np.sqrt((e[moving] ** 2).mean())))
        worst_pop = max(worst_pop, float(e[moving].max()))
    return per_tile, shimmer, worst_pop


def spans_of(out_dir, spec=None):
    """Each beat's frames, seams excluded: a narrated film's render record, else the _plan.json every renderer writes
    (render.py's html films had no spans at all, so no picture of theirs was ever judged), else a promo film's table."""
    rec = os.path.join(out_dir, ".render_record.json")
    if spec is None and os.path.isfile(rec):
        r = json.load(open(rec, encoding="utf-8"))
        return [(k + 1, int(a) + SEAM, int(b) - SEAM) for k, (a, b, *_) in enumerate(r["segments"])]
    plan = os.path.join(out_dir, "_plan.json")
    if spec is None and os.path.isfile(plan) and not os.path.isfile(os.path.join(out_dir, "promo.json")):
        segs = json.load(open(plan, encoding="utf-8")).get("segments") or []
        return [(k + 1, int(sg["start"]) + SEAM, int(sg["end"]) - SEAM) for k, sg in enumerate(segs)
                if sg.get("kind") != "loop"]
    path = spec or os.path.join(out_dir, "promo.json")
    if not os.path.isfile(path):
        raise RuntimeError("no render record, _plan.json or promo.json in %s — re-render to write the plan" % out_dir)
    tbl = json.load(open(path, encoding="utf-8"))
    out, t = [], 0
    for k, sh in enumerate(tbl["shots"]):
        d = int(round(sh["dur"]))
        # the shots that move a PICTURE: a page under its camera, a staged object arriving, a wall the camera glides over
        if sh.get("kind") in ("page", "object", "wall"):
            out.append((k + 1, t + 8, t + d - 8))
        t += d
    return out


# registers that carry a camera of their own (a stage the camera travels through), judged whatever the beat's camera
_OWN_CAMERA = ("WorldStage", "LivingMap", "CardStage")


def camera_beats(out_dir):
    """{beat (1-based): why it is judged} for a narrated board: a beat whose authored camera moves (push/pull, a
    handoff) or whose register is a stage with its own camera. None when there is no board (a promo, a clip). On every
    other beat what moves is the beat's own content — a travelling wave, an exploded part — and the tiles read that
    as steps: on ANC, 7 of its 9 flags were beats with no camera at all (particles and parts in motion)."""
    try:
        board = json.load(open(os.path.join(out_dir, "storyboard.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None
    out = {}
    for k, sl in enumerate(board.get("slides") or []):
        cam = sl.get("camera") if isinstance(sl.get("camera"), dict) else {}
        shot = str(sl.get("shot") or "")
        if cam.get("move") not in (None, "hold"):
            out[k + 1] = "camera %s" % cam["move"]
        elif any(n in shot for n in _OWN_CAMERA):
            out[k + 1] = "%s's own camera" % shot
    return out


def calibrate():
    """A textured plane moving 0.37 px/frame: drawn at sub-pixel positions (a glide) vs rounded to whole pixels."""
    import tempfile
    from PIL import Image
    rng = np.random.default_rng(7)
    tex = (rng.random((1300, 2200)) * 255).astype(np.float32)
    from scipy import ndimage as ndi
    tex = ndi.gaussian_filter(tex, 1.2)
    out = {}
    for mode in ("glide", "stairs"):
        d = tempfile.mkdtemp()
        for i in range(60):
            dx = 0.37 * i
            if mode == "stairs":
                dx = round(dx)
            fr = ndi.shift(tex, (0, dx), order=3)[100:1180, 100:2020]
            Image.fromarray(np.clip(fr, 0, 255).astype(np.uint8)).save(os.path.join(d, "%03d.png" % i))
        mp4 = os.path.join(d, "c.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", os.path.join(d, "%03d.png"), "-c:v", "libx264",
                        "-crf", "12", "-pix_fmt", "yuv420p", mp4], check=True)
        out[mode] = judge_span(mp4, 0, 59, 1920, 1080, 30)
    # the shimmer control: a sharp texture CREEPING 0.17 px a frame, resampled bilinearly (as a compositor does), against
    # the same texture held still
    for mode in ("creep", "held"):
        d = tempfile.mkdtemp()
        sharp_tex = (rng.random((1300, 2200)) > 0.5).astype(np.float32) * 255
        for i in range(60):
            dy = 0.17 * i if mode == "creep" else 0.0
            fr = ndi.shift(sharp_tex, (dy, 0), order=1)[100:1180, 100:2020]
            Image.fromarray(np.clip(fr, 0, 255).astype(np.uint8)).save(os.path.join(d, "%03d.png" % i))
        mp4 = os.path.join(d, "c.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", os.path.join(d, "%03d.png"), "-c:v", "libx264",
                        "-crf", "12", "-pix_fmt", "yuv420p", mp4], check=True)
        out[mode] = judge_span(mp4, 0, 59, 1920, 1080, 30)
    cs = out["creep"]["shimmer"]
    print("[picture_glide] calibrate: glide %.3f px · stairs %.3f px (fail over %.2f) · creep shimmer %s (fail over %.0f%%)"
          % (out["glide"]["rms"], out["stairs"]["rms"], FAIL_RMS, "%.1f%%" % (cs * 100) if cs is not None else "n/a", FAIL_SHIMMER * 100))
    return 0 if (out["glide"]["rms"] < FAIL_RMS < out["stairs"]["rms"] and cs is not None and cs > FAIL_SHIMMER) else 1


def main(argv):
    from _common import argflag
    if "--calibrate" in argv:
        return calibrate()
    if "--clip" in argv:
        video = argv[argv.index("--clip") + 1]
        W, H, n, fps = _probe(video)
        spans = [(1, int(argflag(argv, "from", 0)), int(argflag(argv, "to", max(1, n - 1))))]
    elif argv and not argv[0].startswith("-"):
        out_dir = os.path.abspath(argv[0])
        video = argflag(argv, "video", os.path.join(out_dir, "out.mp4"))
        W, H, n, fps = _probe(video)
        spec = argflag(argv, "spec", None)
        try:
            spans = spans_of(out_dir, os.path.join(out_dir, spec) if spec else None)
        except RuntimeError as e:
            print("[picture_glide] NOT MEASURED — %s" % e)
            return 2
    else:
        print(__doc__.strip().splitlines()[0])
        return 2
    cams = camera_beats(out_dir) if "--clip" not in argv and not os.path.isfile(os.path.join(out_dir, "promo.json")) else None
    bad, judged, short = [], 0, []
    ordered = spans == sorted(spans, key=lambda s: s[1]) and all(x[2] < y[1] for x, y in zip(spans, spans[1:]))
    todo = [(beat, a, b) for beat, a, b in spans if not (cams is not None and beat not in cams) and b - a >= 14]
    results = _judge_parallel(video, W, H, fps, todo, ordered, _jobs(argv, len(todo)))
    for beat, a, b in spans:
        if cams is not None and beat not in cams:
            print("  beat %2d  frames %d-%d  no camera move — what moves is the beat's own content (not judged)" % (beat, a, b))
            continue
        if b - a < 14:
            short.append(beat)                  # counted and said below: a path needs 14 frames, a flash shot has fewer
            continue
        r = results[beat]
        if r is None:
            print("  beat %2d  frames %d-%d  nothing moving to judge" % (beat, a, b))
            continue
        if r["rms"] is None and not (r["shimmer"] or 0) > FAIL_SHIMMER:
            print("  beat %2d  frames %d-%d  too little texture to judge (%d tile(s); a verdict needs 3)" % (beat, a, b, r["tiles"]))
            continue
        if r["rms"] is None:                    # its shimmer is judged though no step can be: too few tiles pin a shift
            judged += 1
            bad.append(beat)
            print("  beat %2d  frames %d-%d  step not judged (%d tile(s)) · shimmer %.1f%%   <- SHIMMERS"
                  % (beat, a, b, r["tiles"], r["shimmer"] * 100))
            continue
        judged += 1
        shim = r.get("shimmer")
        flag = r["rms"] > FAIL_RMS or (shim is not None and shim > FAIL_SHIMMER)
        print("  beat %2d  frames %d-%d  %.3f px RMS (median of %d tiles) · worst pair %.2f px · shimmer %s%s"
              % (beat, a, b, r["rms"], r["tiles"], r["pop"], "%.1f%%" % (shim * 100) if shim is not None else "n/a (no creep)",
                 "   <- STEPS" if r["rms"] > FAIL_RMS else ("   <- SHIMMERS" if flag else "")))
        if flag:
            bad.append(beat)
    if not judged:
        print("[picture_glide] NOTHING TO JUDGE — no beat moves a textured picture")
        return 2
    print("[picture_glide] %s — %d of %d beat(s) judged%s%s" % ("FAIL" if bad else "OK", judged, len(spans),
                                                               ", stepping: %s" % bad if bad else "",
                                                               "; too short to judge: %s" % short if short else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
