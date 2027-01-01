#!/usr/bin/env python3
"""film_frames — render a director-path film page to frames: every frame is window.seek(t), captured in headless Chrome.

    python3 scripts/film_frames.py <film_dir> [--page film.html] [--fps N, default the plan's] [--from A] [--to B] [--workers 4]
                                   [--out work/frames] [--probe 6] [--quality 95]    # A, B: FRAME numbers
    python3 scripts/film_frames.py <film_dir> --at 2.9,8.9,19.8 [--out work/look]    # just these moments (seconds)
    python3 scripts/film_frames.py <film_dir> --at gate,duel:.4 [--sheet design/keyframes.jpg]    # shots by their id, and how far in
    python3 scripts/film_frames.py <film_dir> --at all --out work/all    # every shot at its turn and at its end, on sheets

Writes <out>/f_%05d.jpg for frames A..B-1 (default: the whole film, from _plan.json "frames" or timeline.json
"duration"). EVERY frame in the range is written: an existing file is replaced, never skipped (a renderer that skipped
existing frames re-rendered nothing after an edit, and the stale frames were judged as new, Grok Bot 2026-11-18).
Workers take CONTIGUOUS blocks, each its own page (scripts/_filmpage.py: ready = filmReady ok + fonts loaded + seek).
`--at` renders only the given moments, in one page and without the probe, and tiles them into ONE
labelled sheet (`<out>/sheet.jpg`, each cell its time and shot): look at the sheet once, then pull a full frame only
for a cell that needs it. A moment is a second of the film, or a shot of the page's window.filmShots by its id: `gate` its
settled picture (85 % in), `gate:.4` that far in, `all` every shot at 35 and 85 %. Over 12 moments make sheet_01.jpg,
sheet_02.jpg ...; `--sheet PATH` puts the sheet there too. The shots slowest to draw are named. (The Three Kingdoms film of
2026-12 wrote five small scripts of its own to turn ids into seconds, tile a hundred shots and time them.) Measured on the Meta Muse run (2026-12-10): agents opened 151 images (126 distinct) and
tiled frames with ad-hoc scripts; images were ~25-30 % of the context every later turn re-read. `--at` is the way to LOOK at chosen
moments of a blocking or a build. On the v4.0.0 bench (2026-12-01) a designer rendered the whole 900-frame film twice
before the animatic only to tile 28 stills of it.

THE PROBE. A frame must be a pure function of t, the same in any page and after any other frame. After rendering,
`--probe` K moments spread over the range are drawn in two FRESH pages as PNG and compared; any visible difference
fails (exit 1) and both pictures are kept in <out>/_probe/. The second page draws them in REVERSE order (after another
moment first when K is 1), so each moment is compared as a page's first frame against the same moment drawn after
others. It catches what alternating render pages turn into flicker: canvas text drawn before its font loaded (a
fallback in one page, the real font in another), Math.random, timers, a texture still loading — and state the first
frame finds missing (probe_creative B, 2026-12-03: a helper read world matrices only a render updates, so every
worker's first frame put the camera elsewhere, and two fresh pages starting on the same t agreed on the error).
`--probe 0` skips it (a draft render).

WHAT IT LEAVES BESIDE THE FRAMES: what they were drawn from, by content (every file the page loaded: scripts/made_from.py,
<film_dir>/_made.json), so a later edit to any of them is known; and, for work/frames, the film's cut plan `_plan.json`
from the page's own `window.filmShots` (scripts/film_plan.py).

Every run is counted in <film_dir>/_renders.jsonl (scripts/render_ledger.py) and the running total is printed against
the film's frames: film_status.py shows it by stage.

Encode afterwards with scripts/film_deliver.py (it converts to limited-range BT.709 and tags it: _common.BT709_VF).

MEASURED CAPTURE DECISIONS (2026-11-25, film_work/html_bench; keep them unless a new bench says otherwise):
- JPEG q95 frames, not PNG. Chrome's JPEG is always 4:2:0, but so is the delivered H.264: saturated 24-56 px text on
  light and dark grounds, encoded by film_deliver, gained only 0.3-1.3 dB PSNR from lossless PNG frames and looked the
  same at 3x zoom; PNG (optimizeForSpeed) costs 122 vs 82 ms a frame and 7x the disk (738 vs 107 KB).
- The two animation frames after each seek stay: dropping them saves ~18 s on a 2,300-frame film across 4 workers,
  not worth a frame captured before it is presented.
- Chrome runs with --force-color-profile=srgb (no pixel changed on this Mac; frames stay sRGB on a P3-profiled one),
  and the ready gate loads every declared font face (one first used mid-film was still 'unloaded' after
  document.fonts.ready).
Exit 0 rendered (and probe clean), 1 the probe found a page-dependent frame, 2 usage error or the page failed to load.
"""
import glob
import json
import os
import shutil
import sys
import time
from multiprocessing import Process, Queue

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402
import film_plan as _plan  # noqa: E402
import made_from as _mf  # noqa: E402
import render_ledger as _rl  # noqa: E402

_USAGE = ("usage: film_frames.py <film_dir> [--page film.html] [--fps N, default the plan's] [--from A] [--to B] [--workers 4]"
          " [--out work/frames] [--probe 6] [--quality 95] | --at T1,T2,... [--sheet PATH]\n"
          "  --from/--to take FRAME numbers (whole numbers; frame = seconds x fps); --at takes SECONDS, a shot's id, id:.4 "
          "(how far into it) or all")
SLOW_S = .4                   # a frame that takes longer than this is named by --at: a full render pays it 60 times a second
TURN, SETTLED = .35, .85      # where in a shot --at looks: something has happened, and its picture is held
PROBE_LEVEL = 24        # a pixel differs when its RGB sum moves more than this (PNG: identical renders differ by 0)
PROBE_SHARE = 0.0002    # and the frame differs when more than this share of pixels do (a glyph, a speck, a texture)


def _worker(port, page, frames, fps, out, quality, q):
    parent = os.getppid()
    try:
        p, took = _fp.FilmPage(port, page), {}
        try:
            for f in frames:
                if os.getppid() != parent:      # the render was stopped: its pages went on drawing for twelve minutes, six Chromes at full speed (2027-01-01)
                    return
                t0 = time.time()
                p.seek(f / fps)
                p.shot(os.path.join(out, "f_%05d.jpg" % f), "jpeg", quality)
                took[f] = time.time() - t0
            shots = p.film_shots(), p.film_cuts()
        finally:
            p.close()
        q.put(("ok", shots, took))
    except Exception as e:  # reported by the parent; a worker must not die silently
        q.put(("err", "%s: %s" % (type(e).__name__, e), {}))


# a picture drawn under half its own pixels: Chrome may decode it at a reduced scale, differently in each page (a
# ~3200 px picture drawn at 0.46 differed between two fresh pages at 80.7 s of the slide-maker intro, 2026-12-02)
SMALL_RASTER = 0.5
_SMALL_JS = """[...document.querySelectorAll('img, video')].map(e => { const r = e.getBoundingClientRect(),
  nw = e.naturalWidth || e.videoWidth, nh = e.naturalHeight || e.videoHeight, cs = getComputedStyle(e);
  if (!nw || !nh || r.width < 1 || cs.visibility === 'hidden' || r.right <= 0 || r.bottom <= 0 || r.left >= innerWidth
      || r.top >= innerHeight) return null;
  const k = Math.max(r.width / nw, r.height / nh);
  return k < %s ? [(e.currentSrc || e.src).split('/').pop(), nw, Math.round(k * 100) / 100] : null; }).filter(Boolean)"""


def probe(port, page, times, out):
    """Draw `times` in two fresh pages as PNG, the second in reverse order (after another moment first when there is
    one time); return [(t, share_of_pixels_that_differ, [[picture, its px width, drawn scale], ...] drawn under
    SMALL_RASTER of their pixels at t)] for the ones that differ."""
    import numpy as np
    from PIL import Image
    d = os.path.join(out, "_probe")
    os.makedirs(d, exist_ok=True)
    shots, small = [], {}
    for k in ("a", "b"):
        p = _fp.FilmPage(port, page)
        try:
            if k == "b" and len(times) == 1:
                p.seek(0.0 if times[0] > 0 else times[0] + 1.0)       # its one moment, drawn after another
            for t in (times if k == "a" else times[::-1]):
                path = os.path.join(d, "%s_%08.3f.png" % (k, t))
                p.seek(t)
                p.shot(path, "png")
                shots.append(path)
                if k == "a":
                    small[t] = p.ev(_SMALL_JS % SMALL_RASTER) or []
        finally:
            p.close()
    bad = []
    for t in times:
        a = np.asarray(Image.open(os.path.join(d, "a_%08.3f.png" % t)).convert("RGB")).astype(int)
        b = np.asarray(Image.open(os.path.join(d, "b_%08.3f.png" % t)).convert("RGB")).astype(int)
        share = float((np.abs(a - b).sum(2) > PROBE_LEVEL).mean())
        if share > PROBE_SHARE:
            bad.append((t, share, small[t]))
    if not bad:
        for s in shots:
            os.remove(s)
    return bad


def sheet(film_dir, out, frames, fps, page_shots=None):
    """The rendered moments tiled in time order, each labelled with its time and the shot it falls in: the page's own
    window.filmShots when it sets one (what is drawn), else shot_plan.json. A sheet is about 1920 x 1540 whatever the film's
    shape, so its cells are read as they are. Returns ([paths], where the shots came from)."""
    from PIL import Image, ImageDraw
    spans, src = [], None
    p = os.path.join(film_dir, "shot_plan.json")
    if page_shots:
        spans, src = [(s["start"], s["end"], s["id"]) for s in page_shots], "the page's window.filmShots"
    elif os.path.isfile(p):
        src = "shot_plan.json"
        spans = [(float(s["start"]), float(s["end"]), s["id"]) for s in json.load(open(p, encoding="utf-8")).get("shots", [])
                 if "start" in s and "end" in s]
    w0, h0 = Image.open(os.path.join(out, "f_%05d.jpg" % frames[0])).size
    cols = (2 if len(frames) <= 4 else 3) if w0 >= 1.2 * h0 else (4 if w0 >= .8 * h0 else 5)
    cell, lab = 1920 // cols, 26
    h = round(cell * h0 / w0)
    per, cols = cols * max(1, 1560 // (h + lab)), min(cols, len(frames))
    for old in glob.glob(os.path.join(glob.escape(out), "sheet*.jpg")):
        os.remove(old)
    paths = []
    for k in range(0, len(frames), per):
        part = frames[k:k + per]
        sh = Image.new("RGB", (cols * cell, -(-len(part) // cols) * (h + lab)), (18, 18, 18))
        dr = ImageDraw.Draw(sh)
        for i, f in enumerate(part):
            x, y, t = (i % cols) * cell, (i // cols) * (h + lab), f / fps
            sh.paste(Image.open(os.path.join(out, "f_%05d.jpg" % f)).convert("RGB").resize((cell, h), Image.LANCZOS), (x, y + lab))
            shot = next((sid for s0, s1, sid in spans if s0 <= t < s1), "")
            dr.text((x + 8, y + 6), "%.2f s  f%d  %s" % (t, f, shot), fill=(235, 235, 235))
        paths.append(os.path.join(out, "sheet.jpg" if len(frames) <= per else "sheet_%02d.jpg" % (k // per + 1)))
        sh.save(paths[-1], quality=88)
    return paths, src


def draw(d, srv_port, page, frames, fps, out, workers=4, quality=95, took=None):
    """Draw these frames of the page into the folder `out` with `workers` pages side by side. Returns the page's
    (filmShots, filmCuts); PageError when a page fails. took: a dict that gets {frame: seconds it took}."""
    nw = max(1, min(workers, len(frames)))
    size = -(-len(frames) // nw)
    blocks = [frames[i:i + size] for i in range(0, len(frames), size)]
    q = Queue()
    ps = [Process(target=_worker, args=(srv_port, page, blk, fps, out, quality, q)) for blk in blocks]
    for p in ps:
        p.start()
    results = [q.get() for _ in ps]
    for p in ps:
        p.join()
    errs = [m for s, m, _ in results if s == "err"]
    if errs:
        raise _fp.PageError("a render page failed: %s" % errs[0])
    for r in results if took is not None else []:
        took.update(r[2])
    return results[0][1]


def moments(asked, shots, fps):
    """The frames --at asks for, in film order: seconds, a shot's id, id:.4 or all. ValueError says what is wrong."""
    spans, out = {s["id"]: s for s in shots or []}, set()
    if any(x == "all" for x in asked):
        if not spans:
            raise ValueError("'all' needs the page's shots, and it sets no window.filmShots")
        asked = [x for x in asked if x != "all"] + ["%s:%s" % (i, u) for i in spans for u in (TURN, SETTLED)]
    for x in asked:
        name, _, u = x.rpartition(":") if ":" in x else (x, "", "")
        try:
            if name in spans:
                u = float(u) if u else SETTLED
                if not 0 <= u <= 1:
                    raise ValueError
                a, b = spans[name]["start"] * fps, spans[name]["end"] * fps
                out.add(min(int(a + u * (b - a)), int(round(b)) - 1))
            else:
                out.add(int(round(float(x) * fps)))
        except ValueError:
            raise ValueError("--at takes seconds, a shot's id, id:.4 (0 to 1, how far into it) or all, comma-separated; got %r%s"
                             % (x, "; the page's shots: " + " ".join(spans) if spans else ""))
    return sorted(out)


def redraw(d, page, frames, fps, folder, workers=4):
    """Draw these frames of <d>/<folder> again from the page as it is now and put them in place, recorded. Returns the
    numbers whose picture changed (a 16 px block by more than film_deliver.VERIFY_TOL grey levels)."""
    from film_deliver import picture_moved
    out = os.path.join(d, folder)
    tmp = os.path.join(out, "_redraw")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    known = _mf.known_stamps(d, folder)
    port, srv = _fp.serve(d)
    t0 = time.time()
    try:
        draw(d, port, page, frames, fps, tmp, workers)
        moved = []
        _mf.frames_begin(d, folder, frames)
        for f in frames:
            new, old = os.path.join(tmp, "f_%05d.jpg" % f), os.path.join(out, "f_%05d.jpg" % f)
            if not os.path.isfile(old) or picture_moved(old, new):
                moved.append(f)
            os.replace(new, old)
        _mf.frames_done(d, folder, frames, page, fps, srv.sources(known))
    finally:
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    _rl.log(d, _rl.PAGE_TOOL, len(frames), _fp.page_size(os.path.join(d, page)), "stale frames drawn again -> %s" % folder,
            seconds=round(time.time() - t0, 1))
    return moved


def main(argv):
    _c.refuse_unknown(argv, valued=("page", "fps", "from", "to", "workers", "out", "probe", "quality", "at", "sheet"), usage=_USAGE)
    vals = {k: _c.argflag(argv, k, None) for k in ("page", "fps", "from", "to", "workers", "out", "probe", "quality", "at", "sheet")}
    args = [a for a in argv if not a.startswith("--") and a not in vals.values()]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    page = vals["page"] or "film.html"
    if not os.path.isfile(os.path.join(d, page)):
        print("film_frames: no page at %s" % os.path.join(d, page), file=sys.stderr)
        return 2
    fps = float(vals["fps"] or _c.plan_fps(d))
    try:
        _plan.load(d)
    except _plan.PlanError as e:                    # one this tool wrote is written again below; a hand's is not guessed at
        if not _plan.ours(d):
            print("film_frames: %s" % e, file=sys.stderr)
            return 2
    total = _fp.film_frames_count(d, fps)
    a, b = 0, total
    for k in ("from", "to"):
        v = vals[k]
        if v is None:
            continue
        if not v.isdigit():  # a frame is a whole number; "14.6", "3.0", "12s" are seconds (three runs passed them)
            try:
                hint = " (%s s is frame %d at %g fps)" % (v, round(float(v.rstrip("s")) * fps), fps)
            except ValueError:
                hint = ""
            print("film_frames: --%s takes a whole frame number, got %r%s; --at takes seconds" % (k, v, hint),
                  file=sys.stderr)
            return 2
        if k == "from":
            a = int(v)
        else:
            b = int(v)
    if b is None:
        print("film_frames: no frame count (no _plan.json \"frames\" or timeline.json \"duration\"): pass --to",
              file=sys.stderr)
        return 2
    if not 0 <= a < b:
        print("film_frames: empty range %d..%d" % (a, b), file=sys.stderr)
        return 2
    frames = list(range(a, b))
    if vals["at"]:
        asked, shots = [x.strip() for x in vals["at"].split(",") if x.strip()], None
        try:
            try:
                [float(x) for x in asked]
            except ValueError:                      # a name: the page knows its shots
                port, srv = _fp.serve(d)
                try:
                    p = _fp.FilmPage(port, page)
                    shots = p.film_shots()
                    p.close()
                finally:
                    srv.shutdown()
            frames = moments(asked, shots, fps)
        except (ValueError, _fp.PageError) as e:
            print("film_frames: %s" % e, file=sys.stderr)
            return 2
        if not frames or frames[0] < 0 or (total and frames[-1] >= total):
            print("film_frames: --at moments must lie inside the film (0-%s s)" % (total and "%.2f" % (total / fps)),
                  file=sys.stderr)
            return 2
        a, b = frames[0], frames[-1] + 1
        vals["probe"] = vals["probe"] or "0"
        vals["workers"] = vals["workers"] or "1"
    out = os.path.join(d, vals["out"] or os.path.join("work", "frames"))
    os.makedirs(out, exist_ok=True)
    nw = max(1, min(int(vals["workers"] or 4), len(frames)))
    folder = os.path.relpath(out, d)
    known = _mf.known_stamps(d, folder)
    port, srv = _fp.serve(d)
    t0 = time.time()
    try:
        if not vals["at"]:
            _mf.frames_begin(d, folder, frames)
        took = {}
        shots, cuts = draw(d, port, page, frames, fps, out, nw, int(vals["quality"] or 95), took)
        print("[film_frames] rendered frames %d-%d (%d) in %.0f s with %d page(s) -> %s"
              % (a, b - 1, len(frames), time.time() - t0, nw, folder))
        if not vals["at"]:
            _mf.frames_done(d, folder, frames, page, fps, srv.sources(known))      # what these frames were drawn from
            if folder == os.path.join("work", "frames"):
                plan, how = _plan.write(d, shots, cuts, fps)
                if plan and how == "written":
                    print("[film_frames] %s written from the page's shots: %d frames, %d cut(s)"
                          % (_plan.NAME, plan["frames"], len(plan["cuts"])))
                if shots and total and abs(shots[-1]["end"] * fps - total) > 2:
                    print("[film_frames] WARN the page's shots end at %.2f s and the film at %.2f s (timeline.json): the page is "
                          "on another clock" % (shots[-1]["end"], total / fps))
                for sid, f in _plan.not_in_plan(plan, shots, fps) if plan and how == "kept" and shots else []:
                    print("[film_frames] WARN %s (written by hand) has no cut where the page cuts to %s (frame %d): delete it "
                          "and it is written from the page" % (_plan.NAME, sid, f))
        if vals["at"]:
            paths, src = sheet(d, out, frames, fps, shots)
            print("[film_frames] sheet -> %s (look at it once; open a full frame only for a cell that needs it)%s"
                  % (" ".join(os.path.relpath(p, d) for p in paths), "; shots from " + src if src else ""))
            if vals["sheet"]:
                to = os.path.join(d, vals["sheet"])
                os.makedirs(os.path.dirname(to), exist_ok=True)
                for k, p in enumerate(paths):
                    shutil.copyfile(p, to if len(paths) == 1 else "%s_%02d%s" % (os.path.splitext(to)[0], k + 1, os.path.splitext(to)[1]))
            slow = {}
            for f, v in took.items():
                name = next((x["id"] for x in shots or [] if x["start"] <= f / fps < x["end"]), "%.2f s" % (f / fps))
                slow[name] = max(v, slow.get(name, 0))
            slow = sorted(((v, n) for n, v in slow.items() if v > SLOW_S), reverse=True)[:5]
            if slow:
                print("[film_frames] slowest to draw: %s a frame" % ", ".join("%s %.1f s" % (n, v) for v, n in slow))
        full = bool(total) and len(frames) >= _rl.FULL_SHARE * total
        _rl.log(d, _rl.PAGE_TOOL, len(frames), _fp.page_size(os.path.join(d, page)),
                "%s %d-%d -> %s" % ("full film" if full else ("%d moments" % len(frames) if vals["at"] else "frames"),
                                    a, b - 1, os.path.relpath(out, d)),
                range=[a, b], seconds=round(time.time() - t0, 1))
        if total:
            s = _rl.summary(_rl.read(d), total)
            n = sum(r["page"] for r in s["rows"].values())
            since = ("; since the last animatic {:,} ({:.2f}x, aim under ~{:.1f}x)".format(
                s["rows"]["build"]["page"], s["rows"]["build"]["x_film"], _rl.BUILD_AIM) if s["animatic_runs"] else "")
            print("[film_frames] ledger: {:,} page frames rendered for this {:,}-frame film ({:.2f}x){}".format(
                n, total, n / total, since))
        k = int(vals["probe"] if vals["probe"] is not None else 6)
        if k > 0:
            span = (b - a) / fps
            times = [round(a / fps + span * (i + 0.5) / k, 3) for i in range(k)]
            bad = probe(port, page, times, out)
            if bad:
                for t, share, small in bad:
                    print("PAGE-DEPENDENT  t=%.3fs  %.3f%% of pixels differ between two pages (one drew other moments"
                          " first)" % (t, share * 100))
                    for name, nw, k in small:
                        print("  %s (%d px wide) is drawn at %.2f of its pixels: Chrome may decode it at another scale in"
                              " each page; scale the file down to about its drawn size" % (name, nw, k))
                print("[film_frames] RED  a frame is not a pure function of t (fonts loaded after drawing? random?"
                      " timers? state only an earlier frame sets?): compare %s" % os.path.relpath(os.path.join(out, "_probe"), d))
                return 1
            print("[film_frames] probe OK  %d moment(s) identical in two pages, drawn in opposite orders" % k)
        return 0
    except _fp.PageError as e:
        print("film_frames: %s" % e, file=sys.stderr)
        return 2
    finally:
        srv.shutdown()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
