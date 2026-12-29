#!/usr/bin/env python3
"""line_sheet — every spoken line beside the picture under it, and a reviewer's verdict on each: does the picture
SHOW what the line says?

    python3 scripts/line_sheet.py <film_dir> --page film.html      # the blocking (step 5b): captured from the page
    python3 scripts/line_sheet.py <film_dir> [--video PATH]         # a cut: final.mp4 by default
    python3 scripts/line_sheet.py <film_dir> --check                # the ledger's verdicts

For each SENTENCE of each line of `timeline.json`, the frame at AT (90 %) of it — the settled picture, never
mid-move — with the
page's own captions hidden (the caption says the line by construction; only the picture can show it), set beside the
line's words: `design/lines/sheet_NN.jpg` (ROWS lines a sheet) and each frame at full size `design/lines/<id>.jpg`.
It writes `design/line_ledger.json`, one entry per line ({id, t, text, verdict, why}); a rerun keeps the verdict of a
line whose words AND picture did not change and empties the rest. The reviewer (agents/keyframe-review.md, animatic mode) fills
each verdict: SHOWS (the picture shows what the line says), PARTLY, NOT-SHOWN (the picture says nothing about it),
CONTRADICTS (the picture shows something the line says is not so: a wrong count, a wrong direction, a wrong order,
a thing in the wrong place), with one line of why for every verdict but SHOWS.

--check: RED (exit 1) on a page or video changed since the pictures were taken, a line with no verdict, an unknown verdict, a verdict without its why, a ledger line the
timeline no longer has, or any CONTRADICTS: the user does not see the cut until it is fixed and re-reviewed.
PARTLY and NOT-SHOWN are listed (a bridge line may show nothing new; a line about a thing the film draws may not).

WHY. The Titanic animatic (2026-11-27) put the 711 survivors on the sea while the voice said "aboard", and kept the
hull level under "the water is level, the ship is not"; a sunset computed without aerosols read khaki under a line
about red. The reviews judged SHOTS (review_sheet: a row per shot, no words), and whether each line was shown was left
to whoever remembered to read the timeline beside it. Here each sentence has a picture, a verdict and a gate. ONE frame
per LINE was not enough (measured 2026-12-10 on that Titanic animatic): a fresh reviewer given the frame at 90 % of
"Twenty-two hundred and one were aboard. Seven hundred and eleven were saved." saw the 711 on the sea under "saved",
where they belong, and marked it SHOWS; the contradiction sat in the first sentence.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = "usage: line_sheet.py <film_dir> [--page film.html | --video PATH | --check]"
VERDICTS = ("SHOWS", "PARTLY", "NOT-SHOWN", "CONTRADICTS")
AT = 0.9
ROWS = 6
CELL_W = 800


def sentences(text):
    """The line's sentences: split after . ! ? followed by a space, and after 。！？."""
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+|(?<=[。！？])", text) if _alnum(x)]


def _alnum(x):
    return "".join(ch for ch in x if ch.isalnum())


def line_times(lines):
    """[(id, t, text)] — each sentence of each spoken line at AT of its own span, `<line id>.<k>` when a line has more
    than one (a pause, a line with no words, has nothing to show). A sentence's span runs from its first word to the
    next sentence's first word (the timeline's `words`, matched by their letters and digits; without words, by its
    share of the line's characters)."""
    out = []
    for k, ln in enumerate(lines):
        text = str(ln.get("text") or "").strip()
        if not text:
            continue
        lid, a, b = ln.get("id") or "l%02d" % (k + 1), float(ln["start"]), float(ln["end"])
        parts = sentences(text) or [text]
        sizes = [len(_alnum(x)) for x in parts]
        words = [(len(_alnum(w.get("w", ""))), float(w["t"])) for w in ln.get("words") or []]
        starts, n, i, seen = [], 0, 0, 0
        if sum(c for c, _t in words) == sum(sizes):
            for size in sizes:
                while i < len(words) and words[i][0] == 0:
                    i += 1
                starts.append(words[i][1] if i < len(words) else b)
                seen += size
                while i < len(words) and n + words[i][0] <= seen:
                    n += words[i][0]
                    i += 1
        else:
            starts = [a + (b - a) * sum(sizes[:j]) / max(1, sum(sizes)) for j in range(len(parts))]
        ends = starts[1:] + [b]
        for j, x in enumerate(parts):
            out.append((lid if len(parts) == 1 else "%s.%d" % (lid, j + 1), starts[j] + AT * (ends[j] - starts[j]), x))
    return out


def merge(old, items, moved=()):
    """The new ledger entries: an old verdict and why kept for a line whose id and words are unchanged and whose picture
    is (`moved`: the ids whose picture is not the one judged: a SHOWS used to stand over a redrawn shot)."""
    prev = {e.get("id"): e for e in (old or {}).get("lines") or []}
    out = []
    for lid, t, text in items:
        e = prev.get(lid) or {}
        keep = e.get("text") == text and lid not in moved
        out.append({"id": lid, "t": round(t, 2), "text": text, "verdict": e.get("verdict", "") if keep else "",
                    "why": e.get("why", "") if keep else ""})
    return out


def check(ledger, lines):
    """(problems, notes): problems block the user checkpoint; notes are PARTLY / NOT-SHOWN lines."""
    want = {lid: text for lid, _t, text in line_times(lines)}
    probs, notes, got = [], [], set()
    for e in (ledger or {}).get("lines") or []:
        lid, v, why = e.get("id"), str(e.get("verdict") or "").strip().upper(), str(e.get("why") or "").strip()
        got.add(lid)
        if lid not in want or want[lid] != e.get("text"):
            probs.append("%s: the timeline no longer says this line: re-run line_sheet.py and review it again" % lid)
        elif not v:
            probs.append("%s: no verdict yet" % lid)
        elif v not in VERDICTS:
            probs.append("%s: verdict %r is not one of %s" % (lid, e.get("verdict"), " / ".join(VERDICTS)))
        elif v != "SHOWS" and not why:
            probs.append("%s: %s with no why" % (lid, v))
        elif v == "CONTRADICTS":
            probs.append("%s CONTRADICTS: %s  (\"%s\")" % (lid, why, e.get("text")))
        elif v != "SHOWS":
            notes.append("%s %s: %s" % (lid, v, why))
    probs += ["%s: no verdict in the ledger" % lid for lid in want if lid not in got]
    return probs, notes


def _page_frames(d, page, items, out_dir):
    import _filmpage as _fp
    from film_deliver import CAPTION_SELECTORS
    hide = ("document.querySelectorAll(%s).forEach(e => e.style.setProperty('visibility', 'hidden', 'important'))"
            % json.dumps(CAPTION_SELECTORS))
    port, srv = _fp.serve(d)
    try:
        p = _fp.FilmPage(port, page)
        try:
            for lid, t, _text in items:
                p.seek(t)
                p.ev(hide)
                p.ev("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))", True)
                p.shot(os.path.join(out_dir, "%s.jpg" % lid), "jpeg", 92)
        finally:
            p.close()
        return srv.sources()
    finally:
        srv.shutdown()


def _video_frames(video, items, out_dir):
    for lid, t, _text in items:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % t, "-i", video, "-frames:v", "1", "-q:v", "2",
                        os.path.join(out_dir, "%s.jpg" % lid)], check=True)


def sheets(items, out_dir):
    """design/lines/sheet_NN.jpg: ROWS rows a sheet, each the line's frame and, beside it, its id, time and words."""
    from PIL import Image, ImageDraw
    from animatic import _font, wrap
    paths = []
    for p0 in range(0, len(items), ROWS):
        part = items[p0:p0 + ROWS]
        ims = [Image.open(os.path.join(out_dir, "%s.jpg" % lid)).convert("RGB") for lid, _t, _x in part]
        ims = [im.resize((CELL_W, max(1, round(im.height * CELL_W / im.width)))) for im in ims]
        h = max(im.height for im in ims)
        sheet = Image.new("RGB", (2 * CELL_W + 12, len(part) * (h + 8)), "white")
        g = ImageDraw.Draw(sheet)
        for i, ((lid, t, text), im) in enumerate(zip(part, ims)):
            y = i * (h + 8)
            sheet.paste(im, (0, y))
            g.text((CELL_W + 12, y + 6), "%s   %.2f s" % (lid, t), fill=(150, 90, 0), font=_font(24, True))
            for k, ln in enumerate(wrap(text, _font(30), CELL_W - 24)[:int((h - 50) / 40)]):
                g.text((CELL_W + 12, y + 46 + k * 40), ln, fill="black", font=_font(30))
        path = os.path.join(out_dir, "sheet_%02d.jpg" % (p0 // ROWS + 1))
        sheet.save(path, quality=86)
        paths.append(path)
    return paths


def main(argv):
    _c.refuse_unknown(argv, valued=("page", "video"), switches=("check",), usage=_USAGE)
    page, video = _c.argflag(argv, "page", None), _c.argflag(argv, "video", None)
    args = [a for a in argv if not a.startswith("--") and a not in (page, video)]
    if len(args) != 1 or not os.path.isfile(os.path.join(args[0], "timeline.json")) or (page and video):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    lines = json.load(open(os.path.join(d, "timeline.json"), encoding="utf-8")).get("lines") or []
    lp = os.path.join(d, "design", "line_ledger.json")
    old = json.load(open(lp, encoding="utf-8")) if os.path.isfile(lp) else None
    if "--check" in argv:
        if old is None:
            print("[line_sheet] RED  no design/line_ledger.json: run line_sheet.py, then the reviewer fills it")
            return 1
        probs, notes = check(old, lines)
        import made_from
        late = made_from.changed(d, old.get("from"))
        if late:
            probs.insert(0, "%s changed since these pictures were taken: run line_sheet.py again (the verdict of a line whose "
                         "picture is the same is kept)" % made_from._some(late))
        for n in notes:
            print("NOTE   " + n)
        for p in probs:
            print("ERROR  " + p)
        print("[line_sheet] %s  %d line(s), %d problem(s), %d partly / not shown" % (
            "RED" if probs else "OK", len(lines), len(probs), len(notes)))
        return 1 if probs else 0
    if video and not os.path.isabs(video):
        video = os.path.join(d, video)
    if not page:
        video = video or os.path.join(d, "final.mp4")
        if not os.path.isfile(video):
            print("line_sheet: no video at %s (give --page film.html for the blocking)" % video, file=sys.stderr)
            return 2
    items = line_times(lines)
    out_dir = os.path.join(d, "design", "lines")
    os.makedirs(out_dir, exist_ok=True)
    import shutil
    import tempfile
    import made_from
    from film_deliver import picture_moved
    with tempfile.TemporaryDirectory(prefix="lines_") as new:
        if page:
            src = _page_frames(d, page, items, new)
        else:
            _video_frames(video, items, new)
            src = {os.path.relpath(video, d): made_from.stamp(video)}
        judged = {e.get("id") for e in (old or {}).get("lines") or []}
        moved = set()
        for lid, _t, _x in items:
            a, b = os.path.join(out_dir, lid + ".jpg"), os.path.join(new, lid + ".jpg")
            if lid in judged and (not os.path.isfile(a) or picture_moved(a, b)):
                moved.add(lid)
            shutil.copyfile(b, a)
    paths = sheets(items, out_dir)
    entries = merge(old, items, moved)
    with open(lp, "w", encoding="utf-8") as f:
        json.dump({"source": page or os.path.relpath(video, d), "from": src, "verdicts": list(VERDICTS), "lines": entries}, f,
                  ensure_ascii=False, indent=1)
    todo = sum(1 for e in entries if not e["verdict"])
    print("[line_sheet] %d line(s) on %d sheet(s): %s" % (len(items), len(paths), ", ".join(os.path.relpath(p, d) for p in paths)))
    print("[line_sheet] the reviewer fills %s (%d without a verdict): SHOWS / PARTLY / NOT-SHOWN / CONTRADICTS + why; "
          "then line_sheet.py <film_dir> --check" % (os.path.relpath(lp, d), todo))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
