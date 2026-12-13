#!/usr/bin/env python3
"""cadence_qa — moving content that advances on a lower cadence than the film's own frame rate (a stutter).

    python3 scripts/cadence_qa.py <film.mp4> [--json]

A clip made at 24 fps placed in a 30 or 60 fps film, a page animation stepped on a coarser clock, or a source sampled
at 15 fps repeats frames while it moves: the motion judders against everything around it that moves every frame
("hands at 24 fps in a 60 fps video"). Each frame of the video (grey, 480 px wide) is cut into 16 px tiles and grouped
into a 6 x 4 grid of regions; a pair of consecutive frames is, for a region, ACTIVE (a tile changed by over HI grey
levels), a HOLD (every tile under LO, or a change under HOLD_SHARE of the pairs either side: the same picture
again, codec noise and grain aside) or neither. A stutter is a
region whose motion is broken by short holds (1-2 frames) at a REGULAR interval (starts at most one frame apart from
each other's spacing), MIN_RUNS or more of them within a second, while what moves changes by MIN_MOVE grey levels or
more (a moving edge, not a caption word appearing or text snapping a pixel at a time). A pair where nearly the whole
frame changes is a cut, never motion, so a montage flipping stills on a beat is not a stutter. A held shot has no
active pairs and is never judged. It sees content at fps/3 or faster (10-29 fps in a 30 fps film, 20-59 in 60).

Calibrated 2026-12-13: a moving square stepped at 24 and at 15 fps in a 30 fps film (encoded as film_deliver does,
grain and all) and a textured patch drifting 4 px a frame at 24 fps are red (6-15 holds a second, moves 10-90 grey
levels), as is the square at 24 fps in a 60 fps film; the same at 30 and 60 fps, and five delivered films
(gemini4_explainer, ttv_promo_zh, titanic, earth_interior, slide_maker_promo_v3), are clean: their nearest readings were
3 regular holds a second at a 6.6 grey-level move (gemini4, caption words appearing) and 4 at 1.1 (titanic, slow text
snapping a pixel at a time), and a deck montage flipping full-frame stills every 4 frames (cuts).
Exit 0 clean, 1 a stutter, 2 usage error or an unreadable video.
"""
import argparse
import json
import subprocess
import sys

import numpy as np

WIDTH = 480          # px the video is read at (a 16 px tile is ~64 px at 1080p)
TILE = 16
GRID = (4, 6)        # regions, rows x columns
CUT_SHARE = 0.9      # a pair where this share of the frame's tiles changes by over CUT_DIFF is a cut
CUT_DIFF = 10.0
MAX_HOLD = 2         # frames in one hold
MIN_RUNS = 4         # regular holds within one second
MIN_MOVE = 6.0       # grey levels: the median change of the region's active pairs
HOLD_SHARE = 0.02    # a pair changing under this share of both neighbours' change repeats its frame (codec residue)


def tile_diffs(video):
    """(fps, [pair, tile row, tile col] mean absolute difference of consecutive frames)."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate", "-of", "json", video], capture_output=True, text=True)
    st = (json.loads(out.stdout or "{}").get("streams") or [None])[0]
    if not st:
        raise ValueError("%s has no video stream" % video)
    num, den = st["r_frame_rate"].split("/")
    fps, h = float(num) / float(den), round(st["height"] * WIDTH / st["width"] / 2) * 2
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", video, "-vf", "scale=%d:%d:flags=area,format=gray" % (WIDTH, h),
                          "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    ty, tx, n, prev, d = h // TILE, WIDTH // TILE, WIDTH * h, None, []
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        f = np.frombuffer(b, np.uint8).reshape(h, WIDTH)[:ty * TILE, :tx * TILE].astype(np.float32)
        if prev is not None:
            d.append(np.abs(f - prev).reshape(ty, TILE, tx, TILE).mean(axis=(1, 3)))
        prev = f
    p.wait()
    return fps, np.array(d).reshape(-1, ty, tx)


def _holds(state):
    """Starts of the holds (1..MAX_HOLD hold pairs with an active pair on each side) in a region's pair states."""
    out, i, n = [], 1, len(state)
    while i < n:
        if state[i] == 0 and state[i - 1] == 2:
            j = i
            while j < n and state[j] == 0:
                j += 1
            if j < n and state[j] == 2 and j - i <= MAX_HOLD:
                out.append(i)
            i = j
        else:
            i += 1
    return out


def stutters(D, fps):
    """[{from, to, region, holds_per_s, content_fps, move}] — one entry per stuttering stretch of a region."""
    if len(D) < 2:
        return []
    floor = float(np.median(D))
    hi, lo = max(1.0, 8 * floor), max(0.35, 3 * floor)
    n, ty, tx = D.shape
    cut = (D.reshape(n, -1) > max(hi, CUT_DIFF)).mean(1) >= CUT_SHARE
    win, found = max(2, int(round(fps))), []
    for a in range(GRID[0]):
        for b in range(GRID[1]):
            R = D[:, a * ty // GRID[0]:(a + 1) * ty // GRID[0], b * tx // GRID[1]:(b + 1) * tx // GRID[1]].reshape(n, -1)
            m = R.max(1)
            near = np.minimum(np.r_[0.0, m[:-1]], np.r_[m[1:], 0.0])      # the smaller change of the pairs either side
            held = (R < lo).all(1) | (m < HOLD_SHARE * near)
            state = np.where(cut, 1, np.where(m > hi, 2, np.where(held, 0, 1)))
            starts = _holds(state)
            for w0 in range(0, n, win // 2):
                rr = [s for s in starts if w0 <= s < w0 + win]
                if len(rr) < MIN_RUNS:
                    continue
                iv = np.diff(rr)
                act = m[w0:w0 + win][state[w0:w0 + win] == 2]
                move = float(np.median(act))
                if iv.max() - iv.min() > 1 or move < MIN_MOVE:
                    continue
                nh = int((state[rr[0]:rr[-1]] == 0).sum())
                span = rr[-1] - rr[0]
                e = {"from": round(rr[0] / fps, 2), "to": round((rr[-1] + 1) / fps, 2), "region": [a, b],
                     "holds_per_s": round(fps / float(np.mean(iv)), 1), "content_fps": round(fps * (span - nh) / span, 1),
                     "move": round(move, 1)}
                last = found[-1] if found else None
                if last and last["region"] == e["region"] and e["from"] <= last["to"] + 0.5:
                    last.update(to=e["to"], holds_per_s=max(last["holds_per_s"], e["holds_per_s"]))
                else:
                    found.append(e)
    return sorted(found, key=lambda e: (e["from"], e["region"]))


def main(argv):
    ap = argparse.ArgumentParser(prog="cadence_qa.py")
    ap.add_argument("video")
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:          # an unknown flag or no video: the usage error, never ignored
        return e.code
    try:
        fps, D = tile_diffs(a.video)
    except (ValueError, KeyError, OSError) as e:
        print("cadence_qa: %s" % e, file=sys.stderr)
        return 2
    if not len(D):
        print("cadence_qa: no frames read from %s" % a.video, file=sys.stderr)
        return 2
    found = stutters(D, fps)
    if a.json:
        print(json.dumps({"fps": fps, "stutters": found}))
    else:
        for e in found:
            print("STUTTER  %.1f-%.1f s  region row %d col %d (of %dx%d): moving content held every %.1f frames, about %.0f "
                  "fps in a %g fps film" % (e["from"], e["to"], e["region"][0] + 1, e["region"][1] + 1, GRID[0], GRID[1],
                                            fps / e["holds_per_s"], e["content_fps"], fps))
        print("[cadence_qa] %s  %d stuttering stretch(es)%s" % (
            "OK" if not found else "RED", len(found),
            "" if not found else " — render or retime that element at the film's own frame rate (a clip at 24 fps: "
                                 "interpolate it, or make the film's fps its own)"))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
