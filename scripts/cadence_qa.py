#!/usr/bin/env python3
"""cadence_qa — motion that breaks: content on a lower cadence than the film's own (a stutter), or a picture that freezes.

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
A stutter is MOTION held, so each stretch found is then looked at in the frames themselves: every changed tile of its
active pairs is searched for in the frame before, up to SEARCH px away; when a shift explains under MIN_SHIFTED of the
change (median over the pairs), the content was REPLACED where it stands, not moved: a number or readout ticking on
its own clock ("入射角 N°" stepping an integer every 2.5 frames on the diamond film, 2026-12-18: shifted 0.01) is not a
stutter. Measured: a square stepped at 24 / 15 fps 0.92-0.98, a readout carried across at 12 fps 0.75-0.78, the same
readout ticking in place 0.09.

Calibrated 2026-12-13: a moving square stepped at 24 and at 15 fps in a 30 fps film (encoded as film_deliver does,
grain and all) and a textured patch drifting 4 px a frame at 24 fps are red (6-15 holds a second, moves 10-90 grey
levels), as is the square at 24 fps in a 60 fps film; the same at 30 and 60 fps, and five delivered films
(gemini4_explainer, ttv_promo_zh, titanic, earth_interior, slide_maker_promo_v3), are clean: their nearest readings were
3 regular holds a second at a 6.6 grey-level move (gemini4, caption words appearing) and 4 at 1.1 (titanic, slow text
snapping a pixel at a time), and a deck montage flipping full-frame stills every 4 frames (cuts).

A FREEZE is one longer hold (3 frames and up) of a picture that was moving: at least FREEZE_SHARE of the regions were, and
nearly all of them stop on one frame at full speed (what is designed eases into its hold, part by part). Then the picture
steps on by at least a usual step and keeps moving: frames were repeated (RED); or it stands to the cut or the end, as a
clip shorter than its shot does on its last frame (WARN: a freeze-frame ending is the same measurement).
WHY: 36 repeated frames in a moving shot passed every check (seeded into a delivered film, 2026-12-29). Measured on 60
delivered films: no RED, one WARN (an end card). With 4, 12 or 36 frames repeated at 51 random places in their moving
shots, 48, 45 and 42 are named (48, 43 and 37 RED: a jump that changes the whole frame looks like a cut). A picture less than half of which moves is not judged.
Exit 0 clean, 1 a stutter or a freeze, 2 usage error or an unreadable video.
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
SEARCH = 8           # px at WIDTH: the farthest a changed tile's content is looked for in the frame before (32 px at 1080p)
FREEZE_SHARE, FREEZE_ALL = 0.5, 0.8     # of the picture's regions moving before a freeze; of those, stopping on one frame
STOP = (0.6, 1.8)    # the last step before the hold over the usual one: an eased stop is under it, a flash or a cut over
JUMP = (1.0, 8.0)    # the first step after it: motion that went on unseen; more is a new picture
GRAIN = 0.5          # grey levels a tile changes by from grain and codec alone, at the most (film_deliver.py: 0.3-0.4)
GOES_ON = 0.6        # of the regions keep moving after the jump
TO_CUT = 8           # frames a dead stop stands before a cut to be worth a look
MIN_SHIFTED = 0.5    # a stretch is MOTION when a shift explains at least this share of its active pairs' change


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
                     "move": round(move, 1),
                     "_pairs": [w0 + int(k) for k in np.flatnonzero(state[w0:w0 + win] == 2)], "_hi": hi,
                     "_box": (a * ty // GRID[0], (a + 1) * ty // GRID[0], b * tx // GRID[1], (b + 1) * tx // GRID[1])}
                last = found[-1] if found else None
                if last and last["region"] == e["region"] and e["from"] <= last["to"] + 0.5:
                    last.update(to=e["to"], holds_per_s=max(last["holds_per_s"], e["holds_per_s"]),
                                _pairs=sorted(set(last["_pairs"]) | set(e["_pairs"])))
                else:
                    found.append(e)
    return sorted(found, key=lambda e: (e["from"], e["region"]))


def _states(D):
    """([pair, region] state: 2 active, 0 held, 1 neither; [pair, region] largest tile change; [pair] a cut)."""
    floor = min(GRAIN, float(np.median(D)))             # over GRAIN the median is motion: a shot that never stands still
    hi, lo = max(1.0, 8 * floor), max(0.35, 3 * floor)
    n, ty, tx = D.shape
    cut = (D.reshape(n, -1) > max(hi, CUT_DIFF)).mean(1) >= CUT_SHARE
    m = np.stack([D[:, a * ty // GRID[0]:(a + 1) * ty // GRID[0], b * tx // GRID[1]:(b + 1) * tx // GRID[1]].reshape(n, -1).max(1)
                  for a in range(GRID[0]) for b in range(GRID[1])], 1)
    return np.where(m > hi, 2, np.where(m < lo, 0, 1)), m, cut


def freezes(D, fps):
    """[{from, to, frame, frames, share, kind: "jump" | "cut"}]: a picture that stood still in the middle of its motion."""
    if len(D) < 8:
        return []
    state, m, cut = _states(D)
    # a fast pan changes the whole frame on every pair, a cut on one: three such pairs in a row are motion
    three = cut[2:] & cut[1:-1] & cut[:-2]
    cut = cut & ~(np.r_[three, False, False] | np.r_[False, three, False] | np.r_[False, False, three])
    n, k, out, i = len(D), state.shape[1], [], 6
    while i < n:
        moving = (state[i - 6:i] == 2).sum(0) >= 5
        held = moving & (state[i] == 0) & (state[i - 1] == 2)
        if moving.sum() < FREEZE_SHARE * k or held.sum() < FREEZE_ALL * moving.sum() or cut[i - 6:i].any():
            i += 1
            continue
        usual = np.median(m[i - 6:i], 0)[held]
        j = i
        while j < n and not cut[j] and (state[j][held] == 0).mean() > 0.5:
            j += 1
        kind = None
        if STOP[0] <= np.median(m[i - 1][held] / usual) <= STOP[1]:
            if j < n and not cut[j]:
                after = state[j + 1:j + 1 + int(np.argmax(np.r_[cut[j + 1:j + 6], True]))][:, held]     # 5 pairs, or to the next cut
                goes_on = not len(after) or (after == 2).mean() >= GOES_ON
                kind = "jump" if j - i > MAX_HOLD and goes_on and JUMP[0] <= np.median(m[j][held] / usual) <= JUMP[1] else None
            else:
                kind = "cut" if j - i >= TO_CUT else None
        if kind:
            out.append({"from": round(i / fps, 2), "to": round((j + 1) / fps, 2), "frame": i, "frames": j - i,
                        "share": round(float(held.mean()), 2), "kind": kind})
        i = j + 1
    return out


def _frames(video, first, count):
    """Frames first..first+count-1 of the video, grey at WIDTH px wide, as float32 [n, h, WIDTH]."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                          "-of", "json", video], capture_output=True, text=True)
    st = json.loads(out.stdout)["streams"][0]
    num, den = st["r_frame_rate"].split("/")
    h = round(st["height"] * WIDTH / st["width"] / 2) * 2
    # sought, not selected from the start: 1.4 s instead of 12 for a stretch 5 s into a film, the same pixels
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.6f" % max(0.0, (first - 0.5) * float(den) / float(num)), "-i", video,
                          "-frames:v", str(count), "-vf", "scale=%d:%d:flags=area,format=gray" % (WIDTH, h), "-vsync", "0",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, WIDTH).astype(np.float32)


def shifted_share(A, B, tiles):
    """How much of the change from frame A to frame B, over the given (row, col) tiles, a SHIFT explains: 1 - (the
    change left after each tile's content is found, within SEARCH px, in A) / (its change in place). Something moving
    is found displaced (~0.6-1); a number or a word replaced where it stands is not (~0-0.3)."""
    h, w = A.shape
    P = np.pad(A, SEARCH, mode="edge")
    zero = best = 0.0
    for r, c in tiles:
        y, x = r * TILE, c * TILE
        tb = B[y:y + TILE, x:x + TILE]
        win = P[y:y + TILE + 2 * SEARCH, x:x + TILE + 2 * SEARCH]
        v = np.lib.stride_tricks.sliding_window_view(win, (TILE, TILE))     # [2S+1, 2S+1, TILE, TILE]
        sad = np.abs(v - tb).mean(axis=(2, 3))
        zero += float(sad[SEARCH, SEARCH])
        best += float(sad.min())
    return 1.0 - best / zero if zero else 1.0


def displaced(video, D, found):
    """Keep the stretches whose change is MOTION (content found shifted in the frame before) and drop the ones whose
    change happens in place: a counter or readout ticking ("入射角 N°" stepping an integer every 2.5 frames on the
    diamond film, 2026-12-18) changes on a regular beat by many grey levels, but nothing moves, so it is no stutter."""
    out = []
    for e in found:
        r0, r1, c0, c1 = e.pop("_box")
        pairs, hi = e.pop("_pairs"), e.pop("_hi")
        F = _frames(video, pairs[0], pairs[-1] - pairs[0] + 2)
        shares = []
        for p in pairs:
            i = p - pairs[0]
            if i + 1 >= len(F):
                break
            tiles = [(r, c) for r in range(r0, r1) for c in range(c0, c1) if D[p, r, c] > hi]
            if tiles:
                shares.append(shifted_share(F[i], F[i + 1], tiles))
        e["shifted"] = round(float(np.median(shares)), 2) if shares else 1.0
        if e["shifted"] >= MIN_SHIFTED:
            out.append(e)
    return out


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
    found, still = displaced(a.video, D, stutters(D, fps)), freezes(D, fps)
    froze = [e for e in still if e["kind"] == "jump"]
    if a.json:
        print(json.dumps({"fps": fps, "stutters": found, "freezes": still}))
    else:
        for e in found:
            print("STUTTER  %.1f-%.1f s  region row %d col %d (of %dx%d): moving content held every %.1f frames, about %.0f "
                  "fps in a %g fps film" % (e["from"], e["to"], e["region"][0] + 1, e["region"][1] + 1, GRID[0], GRID[1],
                                            fps / e["holds_per_s"], e["content_fps"], fps))
        for e in froze:
            print("FREEZE  %.2f-%.2f s (frames %d-%d): the whole moving picture stands still for %d frames, then jumps on - "
                  "frames were repeated: draw them again (a clip's own frames first, then the film's)"
                  % (e["from"], e["to"], e["frame"], e["frame"] + e["frames"], e["frames"]))
        for e in still:
            if e["kind"] == "cut":
                print("WARN  %.2f-%.2f s (frames %d-%d): the moving picture stops dead and stands to the cut - a clip shorter "
                      "than its shot stands on its last frame; let the move land (ease), or make the clip as long as the shot"
                      % (e["from"], e["to"], e["frame"], e["frame"] + e["frames"]))
        print("[cadence_qa] %s  %d stuttering stretch(es)%s%s" % (
            "OK" if not found and not froze else "RED", len(found), ", %d freeze(s)" % len(froze) if froze else "",
            "" if not found else " — render or retime that element at the film's own frame rate (a clip at 24 fps: "
                                 "interpolate it, or make the film's fps its own)"))
    return 1 if found or froze else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
