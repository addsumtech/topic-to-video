#!/usr/bin/env python3
"""stage_contacts_qa — does anything in a film's 3D stage pass through anything else? Read from the stage, over time.

    python3 scripts/stage_contacts_qa.py <film_dir> [--page film.html] [--every 0.0667] [--frames A-B] [--json]

For a film page built on assets/html/stage3d.js: steps window.seek(t) through the film and asks every visible stage
(`Stage3D.stages`) for `contacts()` — a panel's face or a character's surface INSIDE a character's body (a carried card
sunk into a head, a card swung through a Bot, two Bots merged), or two panels STACKED in one place and orientation
(they flicker through each other), any two bodies in view CROSSING (the floor and bodies the page builds itself included:
a card landing on a turned terminal at its own angle, a badge on a character that does not turn with it, a screen sunk
into the floor) or one wholly INSIDE another, a body standing in front of a screen's words for half a second or more
(COVERS: a mascot over the last line of a terminal) or a page label sitting on a body (LABEL-ON, 0.2 s or more: a
station name drawn over the mascot crossing it; each instance of an opaque InstancedMesh is a body where its matrix puts
it — the LLM film's label over its lifted sort, 2026-12-18; a panel, card or screen may carry a label on its bare
ground but not over its ink, what it shows; captions and data-overlap-ok are not judged), a pointer pressing on bare ground
(CLICK-MISS: every UIKit.pointer press must land ON something in the picture under its hot spot; POINTER-UNCHECKED: a
pointer drawn without UIKit.pointer, whose presses nothing can check; CLICK-UNSEEN: a click in the film's sound cues,
audio/*.cues.json from sfx.py, with no press on screen within two frames of it), a rounded picture on a SQUARE backing (CORNERS: grey corners past a rounded card), and
inside every app screen shown (Stage3D.screen, laid out as HTML): ink overlapping ink (SCREEN-OVERLAP: a bar drawn over
its legend), text cut off (SCREEN-CLIPPED) or past the screen's edge (SCREEN-OFF-SCREEN), and a line that jumps back and forth with
the same words over time (SCREEN-JITTER: a blinking caret re-flowing its line, job-hunt film 2026-11-19), and a
terminal program's screen drawn by hand instead of captured (SCREEN-IMITATED-TERMINAL; scripts/term_capture.py), and
a system's drawn LOOKALIKE where this Mac's own icons / wallpaper belong (SCREEN-LOOKALIKE; scripts/macos_icons.py).
The page's own words over the stage are followed the same way (PAGE-JITTER; `data-motion-ok` on a deliberate wobble). Exact bodies, not bounding boxes. A contact that lasts two samples or more is
reported with both objects' names (`name:` in panel()/inflate(), else the image's file name) and the time span.

WHY. The Claude film (2026-12-04): the error card met the turned terminal at its own angle, the NEW badge stayed
square to the camera while Clawd turned, screens sank 0.15 into the floor, Clawd covered a terminal's last line twice;
none of it was a character's body, so no check saw it. Fix at the source: st.mount (a thing ON a surface takes the
surface's pose and follows it). The Grok Bot film (2026-11-18): a relay card sank into a Bot, the approval card swung through the Bot and its
email, three action cards parked in one place; the user saw each, no check did (page_overlap_qa sees only the DOM).
EXEMPT: an object with userData.contactOk = true (a deliberate hug, a card held against a body).
GROUND: an object with userData.ground = true (a Look's floor or closed cyclorama, a wall labels are pinned to) is the
room the subjects stand in: nothing is reported as INSIDE it, and a page label sitting on it is not LABEL-ON (words may
sit on the ground). Its surface is still a body: anything CROSSING it (a screen sunk into the floor) is reported.
Exit 0 clean, 1 contacts found, 2 usage error or the page failed to load (a page with no stage3d stage is checked for its page text only).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402

_USAGE = "usage: stage_contacts_qa.py <film_dir> [--page film.html] [--every 0.0667] [--frames A-B] [--json]"

_PROBE = r"""
(() => { const S = (window.Stage3D && window.Stage3D.stages) || []; if (!S.length) return null; const out = [];
  const seen = (el) => { for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05) return false; } return true; };
  S.forEach((st, k) => { if (!seen(st.renderer.domElement)) return; for (const c of st.contacts()) out.push(Object.assign({stage: k}, c)); });
  // presses: a pointer is judged by the stage whose picture is under its hot spot; on no picture at all, it is a miss
  const press = new Map();
  S.forEach((st) => { if (!seen(st.renderer.domElement) || !st.clicks) return; for (const c of st.clicks()) { const p = press.get(c.id); if (!p || (!p.name && c.name)) press.set(c.id, c); } });
  for (const c of press.values()) if (!c.on) out.push({kind: 'click-miss', a: c.name ? 'press at ' + c.at.join(',') : 'press', b: c.name || 'no picture under it', share: 1});
  // a pointer the page draws itself (this Mac's pointer art without UIKit.pointer): its presses cannot be checked
  for (const el of document.querySelectorAll('img[src*="cursors/"]:not([data-pointer])')) if (seen(el)) { out.push({kind: 'pointer-unchecked', a: el.getAttribute('src'), b: 'UIKit.pointer', share: 1}); break; }
  return out; })()
"""

# the page's own words (labels, marks, captions over the stage), by element: where each one's first line sits
_PAGE_LINES = r"""
(() => { const out = []; const ok = (el) => { for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
    if (e.hasAttribute('data-motion-ok')) return false; const cs = getComputedStyle(e);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05) return false; } return true; };
  for (const el of document.body.querySelectorAll('*')) {
    if (/^(SCRIPT|STYLE|CANVAS)$/.test(el.tagName)) continue; let first = null;
    for (const n of el.childNodes) if (n.nodeType === 3 && n.textContent.trim()) { first = n; break; }
    if (!first || !ok(el)) continue; const r = document.createRange(); r.selectNodeContents(first); const rs = r.getClientRects(); if (!rs.length) continue;
    let path = ''; for (let e = el; e && e !== document.body; e = e.parentElement) path = e.tagName + Array.prototype.indexOf.call(e.parentElement.children, e) + '/' + path;
    out.push({p: path, t: el.textContent.trim().replace(/\s+/g, ' ').slice(0, 40), x: +rs[0].left.toFixed(2), y: +rs[0].top.toFixed(2)}); }
  return out; })()
"""


# s a body must stay in front of a screen's words to be reported (a fly-by is a move), and a page label on a body (any
# longer than a blur: the Claude film's "act" sat on Clawd for the last 0.3 s of s22, the frame the cut leaves on)
_HOLD = {"covers": 0.5, "label-on": 0.2}
_INSTANT = {"click-miss", "click-unseen"}   # a press lasts a few frames: one sample is enough
# a press seen: a pointer marked pressed, or the closed hand of a drag (its button is down all the way to the drop, the
# moment its click is heard: the Claude film's tile landing at 25.5 s)
_PRESSED = r"""[...document.querySelectorAll('[data-pointer][data-press], [data-pointer=closedhand]')].some((el) => { for (let e = el; e && e.nodeType === 1;
  e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden' || parseFloat(c.opacity) < 0.05)
  return false; } return true; })"""


def clicks_heard(d):
    """[seconds] of every click in the film's sound cues (audio/*.cues.json, written by sfx.py --cues beside its track)."""
    import glob
    out = []
    for f in glob.glob(os.path.join(d, "audio", "*.cues.json")):
        out += [float(c["t"]) for c in json.load(open(f, encoding="utf-8")) if c.get("cue") == "click"]
    return sorted(out)


def spans(samples, every):
    """samples: [(t, [contact...])] -> [(kind, a, b, t0, t1, max_share)] for contacts seen in >= 2 consecutive samples."""
    runs, out = {}, []
    for t, cs in samples:
        now = {(c["kind"], c["a"], c["b"]): c.get("share", 0) for c in cs}
        for k, sh in now.items():
            r = runs.get(k)
            if r and t - r[1] <= every * 1.5:
                r[1], r[2], r[3] = t, max(r[2], sh), r[3] + 1
            else:
                if r and (r[3] >= 2 or k[0] in _INSTANT):
                    out.append((k[0], k[1], k[2], r[0], r[1] + every, r[2]))
                runs[k] = [t, t, sh, 1]
    for k, r in runs.items():
        if r[3] >= 2 or k[0] in _INSTANT:
            out.append((k[0], k[1], k[2], r[0], r[1] + every, r[2]))
    return sorted(out, key=lambda x: x[3])


def jitters(lines, every, tol=0.25, flips=2):
    """lines: [(t, {(screen, place): (x, y, words)})] -> SCREEN-JITTER spans: a line of an app screen that moves to a
    place and BACK again, over and over (>= `flips` returns), while its words stay the same or only grow (typing): the
    layout re-flows under it, most often a caret that joins the line box as it blinks. One move, or a move and one
    return, is a layout change (a row pushed down by an inserted line), not jitter. Other words in the same place are
    another line (siblings shifted by an inserted element): the track starts again."""
    track, out = {}, []
    for t, now in lines:
        for k, (x, y, words) in now.items():
            tr = track.get(k)
            same = tr and (words == tr["words"] or words.startswith(tr["words"]) or tr["words"].startswith(words))
            if not tr or t - tr["t"] > every * 1.5 or not same:
                tr = track[k] = {"t0": t, "t": t, "pos": [(x, y)], "back": [], "amp": 0.0, "words": words}
            else:
                tr["words"] = words
                last = tr["pos"][-1]
                if abs(x - last[0]) > tol or abs(y - last[1]) > tol:
                    # a return: back to where it was two places ago
                    if len(tr["pos"]) >= 2 and abs(x - tr["pos"][-2][0]) <= tol and abs(y - tr["pos"][-2][1]) <= tol:
                        tr["back"].append(t)
                        tr["amp"] = max(tr["amp"], abs(x - last[0]), abs(y - last[1]))
                    tr["pos"].append((x, y))
                tr["t"] = t
    for (screen, _), tr in track.items():
        if len(tr["back"]) >= flips:
            out.append(("page-jitter" if screen == "page" else "screen-jitter", "%s: %s" % (screen, tr["words"]), "%.1f px" % tr["amp"],
                        tr["back"][0] - every, tr["back"][-1], 1))
    return out


def main(argv):
    _c.refuse_unknown(argv, valued=("page", "every", "frames"), switches=("json",), usage=_USAGE)
    span = _c.frame_span(argv)
    vals = {k: _c.argflag(argv, k, None) for k in ("page", "every", "frames")}
    args = [a for a in argv if not a.startswith("--") and a not in vals.values()]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    page = vals["page"] or "film.html"
    if not os.path.isfile(os.path.join(d, page)):
        print("stage_contacts_qa: no page at %s" % os.path.join(d, page), file=sys.stderr)
        return 2
    every = float(vals["every"] or 1 / 15)
    fps = _c.plan_fps(d)
    n = _fp.film_frames_count(d, fps)
    if not n:
        print("stage_contacts_qa: no _plan.json \"frames\" or timeline.json \"duration\"", file=sys.stderr)
        return 2
    port, srv = _fp.serve(d)
    samples, lines, staged, pointers = [], [], False, False
    try:
        p = _fp.FilmPage(port, page)
        try:
            t0, t_end = (span[0] / fps, min(n, span[1]) / fps) if span else (0.0, n / fps)
            t, k = t0, 0
            while t < t_end:
                p.seek(t)
                cs = p.ev(_PROBE)   # None: no stage at this moment (a stage can come later, or never: page lines are still checked)
                staged = staged or cs is not None
                pointers = pointers or bool(p.ev("document.querySelectorAll('[data-pointer]').length"))
                cs = cs or []
                # inside the app screens shown right now (Stage3D.screen): ink overlapping ink, text cut off or off the screen
                where = {}
                for r in p.ev("(window.Stage3D && Stage3D.lintScreens) ? Stage3D.lintScreens() : []", True) or []:
                    for i in r["issues"]:
                        cs.append({"kind": "screen-" + i["kind"], "a": "%s: %s" % (r["screen"], i["a"]), "b": i.get("b", ""), "share": 1})
                    for ln in r.get("lines", []):
                        where[(r["screen"], ln.get("p") or ln["t"])] = (ln["x"], ln["y"], ln["t"])
                for ln in p.ev(_PAGE_LINES) or []:
                    where[("page", ln["p"])] = (ln["x"], ln["y"], ln["t"])
                samples.append((round(t, 4), cs))
                lines.append((round(t, 4), where))
                k += 1
                t = t0 + k * every
            # every click HEARD lands on a press SEEN (UIKit.pointer marks its presses): the Claude film's click at
            # 36.2 s sounded while the pointer was a button's width away (2026-12-04). Only a page that draws its
            # pointers with UIKit.pointer is held to it.
            if pointers:
                for tc in clicks_heard(d):
                    if t0 <= tc < t_end and not any(p.seek(max(0.0, tc + k / fps)) or p.ev(_PRESSED) for k in (0, -1, 1, -2, 2)):
                        samples.append((round(tc, 4), [{"kind": "click-unseen", "a": "click at %.2f s" % tc, "b": "no press on screen", "share": 1}]))
                samples.sort(key=lambda x: x[0])
        finally:
            p.close()
    except _fp.PageError as e:
        print("stage_contacts_qa: %s" % e, file=sys.stderr)
        return 2
    finally:
        srv.shutdown()
    # a body passing in front of words for a moment is a move, not a covering: it has to stay half a second
    found = [c for c in spans(samples, every) if c[4] - c[3] >= _HOLD.get(c[0], 0)]
    found = sorted(found + jitters(lines, every), key=lambda x: x[3])
    if "--json" in argv:
        print(json.dumps({"contacts": [{"kind": k, "a": a, "b": b, "start": round(s, 2), "end": round(e, 2), "share": sh}
                                       for k, a, b, s, e, sh in found]}))
    else:
        for k, a, b, s, e, sh in found:
            what = {"crosses": "cuts through", "inside": "is wholly inside", "covers": "stands in front of the words of", "label-on": "sits on",
                    "click-miss": "lands on bare ground of (aim at a point measured in the picture)", "click-unseen": "has", "pointer-unchecked": "is drawn without",
                    "penetrates": "into", "stacked": "stacked on", "corners": "shows its square backing", "screen-overlap": "overlaps",
                    "screen-jitter": "moves back and forth", "page-jitter": "moves back and forth", "screen-imitated-terminal": "is a terminal drawn by hand (capture it: scripts/term_capture.py)",
                    "screen-lookalike": "is a drawn lookalike, not this Mac's own icons / wallpaper (scripts/macos_icons.py, then MacOS.load())"}.get(k, "")
            how = ("by %.0f mm (mount it: st.mount)" % (sh * 1000) if k == "crosses" else "(%.0f%% of its words)" % (sh * 100) if k == "covers" else "(%.0f%% of the label)" % (sh * 100) if k == "label-on"
                   else "(%.0f%% of its points)" % (sh * 100))
            print("%-10s %6.2f-%6.2fs  %r %s %r  %s" % (k.upper(), s, e, a, what, b, how))
        print("[stage_contacts_qa] %s  %d contact(s) over %.0f s sampled every %.3f s%s"
              % ("OK" if not found else "RED", len(found), n / fps, every, "" if staged else " (no stage3d stage at any moment: page text only)"))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
