#!/usr/bin/env python3
"""blur_qa — a real picture held out of focus on a director-path film page.

    python3 scripts/blur_qa.py <film_dir> [--page film.html] [--frames A-B] [--json]

Steps window.seek(t) through the film every STEP seconds and, at each step, finds every visible picture (an <img>, a
<video>, an svg <image>, an element painted with a background-image url) and the CSS blur it is under (its own
`filter: blur()` plus every ancestor's). A picture blurred by BLUR_PX or more for longer than MAX_RUN seconds is RED.

WHY (2026-11-25). The Airbnb film blurred two phones in its opening row "for depth", opened a chat phone out of focus
for 1.2 s and laid blurred review screenshots under a title. The user saw blurry pictures, not depth: "你的模糊特效不要随便
就加，不知道的以为是原始图片太糊了" (don't add blur casually: a viewer thinks the original picture is that blurry). Push a picture
back by size, dimming or overlap instead.

What passes: motion blur inside a whip or a quick hand-off (MAX_RUN, 0.5 s: the same film's whips blurred a screen for
0.32 s and 0.40 s); MOTION BLUR ON A FAST MOVE, measured, however long: a picture blurred while it moves FAST px a frame
or more (at 1080p) by no more than it moves in a frame — a DOM picture's speed is read from its box one frame later, a
3D stage's pictures come with their own (Stage3D.stages[i].blurs(): the stage's motion blur streaks a picture only
while it moves fast, and its depth of field blurs one only with userData.blurOk); a blurred element that holds no
picture (a soft shadow, a glow); a <canvas> that is not a stage (its drawing is not a photograph this can recognise). A blur the film truly means — a picture whose softness IS the point, said so — is
marked on the element or an ancestor with `data-blur-ok="<why>"`; it is listed, never red; an empty reason is red.
A CG RENDER is not a real picture: a picture whose file is a Blender clip the film rendered (blender_clip.py's
clips/<name>/ with the runner's run.json, or its clips/<name>.mp4) may carry motion blur and depth of field, on the
page as in its frames, and is never judged (the astra trial, 2026-12-13: its shots blur and defocus on purpose).
Exit 0 none, 1 a held blur or a blur-ok without a reason, 2 usage error or the page failed to load.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402

_USAGE = "usage: blur_qa.py <film_dir> [--page film.html] [--frames A-B] [--json]"
STEP = 0.1
BLUR_PX = 1.0
MAX_RUN = 0.5
FAST = 6.0      # px a frame at 1080p: the stage holds a picture exactly sharp below it (assets/html/stage3d/blur.js HOLD / 2)

_BLURRED = r"""
(() => { const out = [], W = innerWidth, H = innerHeight;
  const px = (f) => { let s = 0; for (const m of (f || '').matchAll(/blur\(([\d.]+)px\)/g)) s += parseFloat(m[1]); return s; };
  const name = (el) => el.id ? '#' + el.id : (el.getAttribute('src') ? el.tagName.toLowerCase() + '[' +
      el.getAttribute('src').split('/').pop() + ']' : el.tagName.toLowerCase() + '.' + (el.className.baseVal ?? el.className));
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el), tag = el.tagName;
    if (!(tag === 'IMG' || tag === 'VIDEO' || tag === 'image' || /url\(/.test(cs.backgroundImage))) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 8 || r.height < 8 || r.right < 0 || r.bottom < 0 || r.left > W || r.top > H) continue;
    let blur = 0, op = 1, ok = null, shown = true;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const c = getComputedStyle(e);
      if (c.display === 'none' || c.visibility === 'hidden') { shown = false; break; }
      op *= parseFloat(c.opacity); blur += px(c.filter);
      if (ok === null && e.hasAttribute('data-blur-ok')) ok = e.getAttribute('data-blur-ok');
    }
    const u = tag === 'image' ? el.href.baseVal : (el.currentSrc || el.src || (/url\(["']?([^"')]+)/.exec(cs.backgroundImage) || [])[1]);
    if (shown && op >= 0.05 && blur >= %(BLUR)s) out.push({el: name(el), blur: +blur.toFixed(2), ok, i: [...document.querySelectorAll('body *')].indexOf(el),
      at: [r.left + r.width / 2, r.top + r.height / 2], k: 1080 / H, src: u ? new URL(u, location.href).pathname : null});
  }
  for (const s of (window.Stage3D && Stage3D.stages) || []) for (const b of (s.blurs ? s.blurs() : []))
    if (b.blur >= %(BLUR)s) out.push(b);
  return out; })()
""" % {"BLUR": BLUR_PX}
# where those DOM pictures are one frame later (their centres), for their speed
_AT = r"""(ix) => { const all = document.querySelectorAll('body *');
  return ix.map((i) => { const r = all[i] && all[i].getBoundingClientRect(); return r ? [r.left + r.width / 2, r.top + r.height / 2] : null; }); }"""


def cg_render(d, src):
    """True when the page path `src` is a frame or the preview of a Blender clip this film rendered (blender_clip.py:
    clips/<name>/rgba/NNNN.png and clips/<name>.mp4, beside the runner's clips/<name>/run.json)."""
    from urllib.parse import unquote
    parts = unquote(src or "").lstrip("/").split("/")
    if len(parts) < 2 or parts[0] != "clips":
        return False
    run = os.path.join(d, "clips", parts[1][:-4] if len(parts) == 2 and parts[1].endswith(".mp4") else parts[1], "run.json")
    try:
        return "blender" in json.load(open(run, encoding="utf-8"))
    except (OSError, ValueError):
        return False


def moving(h):
    """A blur that is motion blur on a fast move: the picture moves FAST px a frame (at 1080p) or more and is blurred
    by no more than it moves in a frame. Speed and blur arrive at 1080p (a stage's), or in CSS px with `k` to scale."""
    k = h.get("k", 1.0)
    return h.get("speed") is not None and h["speed"] >= FAST and h["blur"] * k <= h["speed"]


def runs(samples, step=STEP):
    """samples: [(t, [{el, blur, ok}])] in time order -> held blurs [{el, from, to, seconds, max_blur, ok}]."""
    open_, out = {}, []
    for t, hits in samples:
        now = {h["el"]: h for h in hits}
        for el in list(open_):
            if el not in now:
                out.append(open_.pop(el))
        for el, h in now.items():
            r = open_.setdefault(el, {"el": el, "from": t, "to": t, "max_blur": 0.0, "ok": h["ok"]})
            r["to"], r["max_blur"] = t, max(r["max_blur"], h["blur"])
    out += open_.values()
    for r in out:
        r["seconds"] = round(r["to"] - r["from"] + step, 2)
    return sorted(out, key=lambda r: r["from"])


def judge(found):
    """(red, declared): held longer than MAX_RUN without a reason, and those declared with one."""
    held = [r for r in found if r["seconds"] > MAX_RUN]
    declared = [r for r in held if isinstance(r["ok"], str) and r["ok"].strip()]
    return [r for r in held if r not in declared], declared


def main(argv):
    _c.refuse_unknown(argv, valued=("page", "frames"), switches=("json",), usage=_USAGE)
    span = _c.frame_span(argv)
    page = _c.argflag(argv, "page", None) or "film.html"
    args = [a for a in argv if not a.startswith("--") and a not in (page, _c.argflag(argv, "frames", None))]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    if not os.path.isfile(os.path.join(d, page)):
        print("blur_qa: no page at %s" % os.path.join(d, page), file=sys.stderr)
        return 2
    fps = _c.plan_fps(d)
    n = _fp.film_frames_count(d, fps)
    if not n:
        print("blur_qa: no _plan.json \"frames\" or timeline.json \"duration\"", file=sys.stderr)
        return 2
    port, srv = _fp.serve(d)
    samples, motion = [], []
    try:
        p = _fp.FilmPage(port, page)
        try:
            t, t_end = (span[0] / fps, min(n, span[1]) / fps) if span else (0.0, n / fps)
            while t < t_end:
                p.seek(t)
                hits = [h for h in p.ev(_BLURRED) or [] if not cg_render(d, h.get("src"))]
                dom = [h for h in hits if "i" in h]
                if dom:     # a blurred DOM picture: where is it one frame later
                    p.seek(t + 1.0 / fps)
                    for h, b in zip(dom, p.ev("(%s)(%s)" % (_AT, json.dumps([h["i"] for h in dom]))) or []):
                        h["speed"] = None if b is None else ((b[0] - h["at"][0]) ** 2 + (b[1] - h["at"][1]) ** 2) ** 0.5 * h["k"]
                samples.append((round(t, 2), [h for h in hits if not moving(h)]))
                motion += [(round(t, 2), [h for h in hits if moving(h)])]
                t += STEP
        finally:
            p.close()
    except _fp.PageError as e:
        print("blur_qa: %s" % e, file=sys.stderr)
        return 2
    finally:
        srv.shutdown()
    red, declared = judge(runs(samples))
    fast = runs(motion)
    if "--json" in argv:
        print(json.dumps({"red": red, "declared": declared, "motion": fast}, ensure_ascii=False))
    else:
        for r in fast:
            print("MOTION    %.1f-%.1f s  %s  blurred up to %.1f px while moving fast" % (r["from"], r["to"] + STEP, r["el"], r["max_blur"]))
        for r in red:
            print("BLURRED   %.1f-%.1f s (%.1f s)  %s  up to %.1f px%s" % (
                r["from"], r["to"] + STEP, r["seconds"], r["el"], r["max_blur"],
                "  (data-blur-ok has no reason)" if r["ok"] is not None else ""))
        for r in declared:
            print("DECLARED  %.1f-%.1f s  %s: %s" % (r["from"], r["to"] + STEP, r["el"], r["ok"]))
        print("[blur_qa] %s  %d picture(s) held out of focus over %.1f s%s" % (
            "OK" if not red else "RED", len(red), MAX_RUN,
            "" if not red else " — a viewer reads a blurred picture as a blurry original: push it back by size, "
                               "dimming or overlap, or mark a blur that IS the point data-blur-ok=\"<why>\""))
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
