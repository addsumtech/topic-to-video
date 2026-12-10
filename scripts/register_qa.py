#!/usr/bin/env python3
"""register_qa — does the film's visual register belong to its subject? A real place, person, event or history is told
through its real photographs, maps and records; that is measured on the film's own page, not taken on its word.

    python3 scripts/register_qa.py <film_dir> [--page film.html]

Reads `content_plan.json` `subject` (the content planner's: real | mechanism | product | tutorial | data | maths |
story; `real` when the film's truth is what a real place, person or history looked like and did, which cameras and
records caught; `mechanism` when it is how something works inside, even inside a real event: Apollo 11's computer
overloading, the Titanic's compartments filling) and `shot_plan.json` `register` + `register_why` (the designer's, agents/film-designer.md 1b). With `--page` it
seeks the page to 20 / 50 / 85 % of every shot (no screenshots) and asks it which pictures are on screen and how much
of the frame each covers: `<img>`, `<video>` and CSS background pictures by their box cut to the frame and to every
clipping ancestor (opacity >= 0.5 up the tree), and a 3D stage's textured meshes by a grid of rays from its camera.
A picture is REAL when imagefetch.provenance says it is sourced (its record), derived from a sourced file
(images_ok.json `from`), or the user's own material (input/). A capture SHOWS THE REAL when one real picture covers at
least MIN_COVER of the frame; the film's real share is each shot's duration times the share of its captures that do.

RED: no `subject` in the content plan, or one not in SUBJECTS; no `register` or no `register_why` in the plan;
a `real` subject whose film's real share is under MIN_SHARE ("told through its real material" means most of it).
`animatic.py --page` runs this on the same captures it takes, so it reds before the user sees the cut.

WHY. The Shenzhen film (2026-11-20) told a real city's forty years as a clay planning model with pawn crowds; it
DID carry three real, credited photographs (s11, the end of s19, the close), so a check for "any real picture" passes
it. Measured with this probe it shows a real picture over a quarter of the frame in 6 % of its time; its documentary
rebuild (Landsat years, an ISS night photograph, seven credited photographs) in 66 %. The
user: "风格这个对于一个视频的制作很重要，要很好的决定一个适配的风格再继续进行高级新颖的设计".
BLIND SPOTS: a picture drawn into a 2D canvas, or a photo inside a page's own WebGL that is not a Stage3D stage, is not
seen (the share reads low: look at the frames before overriding); z-order is ignored (a photo under an opaque layer
counts). Exit 0 clean, 1 red, 2 usage / missing plan.
"""
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = "usage: register_qa.py <film_dir> [--page film.html]"
SUBJECTS = ("real", "mechanism", "product", "tutorial", "data", "maths", "story")
STEPS = (0.2, 0.5, 0.85)
MIN_COVER = 0.25          # of the frame: a picture this size is the shot's subject, not an inset
MIN_SHARE = 0.5           # of the film's time, for a real subject
GEO_MAP = "geo:map"       # the probe's key for a geo.js map

# {picture url: largest share of the frame it covers} at the current seek
PROBE = r"""
(() => { const W = innerWidth, H = innerHeight, out = {};
  const alpha = (el) => { let a = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden') return 0; a *= parseFloat(cs.opacity); } return a; };
  const cover = (el, r) => { let L = Math.max(0, r.left), T = Math.max(0, r.top), R = Math.min(W, r.right), B = Math.min(H, r.bottom);
    for (let a = el.parentElement; a && a.nodeType === 1; a = a.parentElement) { if (getComputedStyle(a).overflow === 'visible') continue;
      const b = a.getBoundingClientRect(); L = Math.max(L, b.left); T = Math.max(T, b.top); R = Math.min(R, b.right); B = Math.min(B, b.bottom); }
    return Math.max(0, R - L) * Math.max(0, B - T) / (W * H); };
  const add = (src, f) => { if (src && f > 0.005) out[src] = Math.max(out[src] || 0, f); };
  for (const e of document.querySelectorAll('img, video')) if (alpha(e) >= 0.5) add(e.currentSrc || e.src, cover(e, e.getBoundingClientRect()));
  for (const e of document.querySelectorAll('body *')) { const bg = getComputedStyle(e).backgroundImage, m = bg && bg.match(/url\(["']?([^"')]+)/);
    if (m && alpha(e) >= 0.5) add(new URL(m[1], location.href).href, cover(e, e.getBoundingClientRect())); }
  // a real map drawn by geo.js (Geo.svg: one path per feature, data-name + pathLength=1, from geo.py's recorded data)
  for (const e of document.querySelectorAll('svg')) if (e.querySelector('path[data-name][pathLength="1"]') && alpha(e) >= 0.5) add('geo:map', cover(e, e.getBoundingClientRect()));
  for (const st of ((window.Stage3D && window.Stage3D.stages) || [])) { const cv = st.renderer.domElement; if (alpha(cv) < 0.5) continue;
    const canvasShare = cover(cv, cv.getBoundingClientRect()); if (!canvasShare) continue;
    st.scene.updateMatrixWorld(true); st.camera.updateMatrixWorld();
    const rc = new st.THREE.Raycaster(), hits = {}, N = 12, M = 7;
    for (let i = 0; i < N; i++) for (let j = 0; j < M; j++) {
      rc.setFromCamera(new st.THREE.Vector2(-1 + (2 * i + 1) / N, 1 - (2 * j + 1) / M), st.camera);
      const h = rc.intersectObject(st.scene, true).find((x) => { for (let e = x.object; e; e = e.parent) if (!e.visible) return false;
        const mt = x.object.material; return mt && !Array.isArray(mt) && !(mt.transparent && mt.opacity < 0.5); });
      const im = h && h.object.material.map && h.object.material.map.image, src = im && (im.currentSrc || im.src);
      if (src) hits[src] = (hits[src] || 0) + 1; }
    for (const s in hits) add(s, hits[s] / (N * M) * canvasShare); }
  return out; })()
"""


def rel_path(url):
    """The film-relative path of a picture url the page served (http://127.0.0.1:<port>/img/a.jpg -> img/a.jpg)."""
    if url == GEO_MAP:
        return url
    p = urllib.parse.urlparse(url)
    return os.path.normpath(urllib.parse.unquote(p.path).lstrip("/")) if p.scheme in ("http", "https") else None


def is_real(d, rel, decl):
    """True for a sourced picture, a crop/treatment of one, the user's own material, or a geo.js map."""
    import imagefetch
    if rel == GEO_MAP:
        return True
    kind, meta, prob = imagefetch.provenance(d, rel, decl)
    return not prob and (kind in ("sourced", "input") or (kind == "derived" and meta is not None))


def real_share(shots, seen, real):
    """Share of the probed shots' time showing a real picture at >= MIN_COVER, or None when no shot was probed:
    `seen` {shot id: [{url: cover} per capture]} (a shot with its own board is not captured), `real` url -> bool."""
    total = on = 0.0
    for s in shots:
        caps = seen.get(s["id"]) or []
        if caps:
            dur = float(s["end"]) - float(s["start"])
            total += dur
            on += dur * sum(1 for c in caps if any(f >= MIN_COVER and real(u) for u, f in c.items())) / len(caps)
    return on / total if total else None


def evaluate(content_plan, plan, share=None):
    """[problem] — `share` is the measured real share (None: not measured)."""
    probs = []
    subject = (content_plan or {}).get("subject")
    if subject not in SUBJECTS:
        probs.append("content_plan.json `subject` is %r: say what the film is about, one of %s (`real`: what a real "
                     "place, person or history looked like and did; `mechanism`: how something works inside, even in "
                     "a real event)" % (subject, " | ".join(SUBJECTS)))
    if not str(plan.get("register") or "").strip() or not str(plan.get("register_why") or "").strip():
        probs.append("shot_plan.json needs `register` (where the film's truth lives: documentary, designed and "
                     "simulated, the product's own world, ...) and `register_why`, one line (agents/film-designer.md 1b)")
    if subject == "real" and share is not None and share < MIN_SHARE:
        probs.append("a real subject told through its real material: real, sourced pictures (photographs, maps, "
                     "records; imagefetch / geo / input) cover >= %d %% of the frame in only %d %% of the film's time "
                     "(needs %d %%). A real place, person or history drawn as a model or a toy reads as one (Shenzhen, "
                     "2026-11-20): stage its real photographs, maps and records" % (MIN_COVER * 100, round(share * 100),
                                                                                      MIN_SHARE * 100))
    return probs


def probe_page(d, page, shots):
    """{shot id: [{url: cover} at 20/50/85 %]} read off the film's page (no screenshots)."""
    import _filmpage as _fp
    port, srv = _fp.serve(d)
    out = {}
    try:
        p = _fp.FilmPage(port, page)
        try:
            for s in shots:
                a, b = float(s["start"]), float(s["end"])
                out[s["id"]] = []
                for u in STEPS:
                    p.seek(a + (b - a) * u)
                    out[s["id"]].append(p.ev(PROBE) or {})
        finally:
            p.close()
    finally:
        srv.shutdown()
    return out


def check(d, plan, shots, seen=None):
    """(problems, share or None, {shot id: real captures/captures}) for a film whose page was probed into `seen`."""
    try:
        cp = json.load(open(os.path.join(d, "content_plan.json"), encoding="utf-8"))
    except (OSError, ValueError):
        cp = {}
    share, per = None, {}
    if seen is not None:
        import imagefetch
        decl, memo = imagefetch._declared(d), {}

        def real(url):
            if url not in memo:
                rel = rel_path(url)
                memo[url] = bool(rel) and (rel == GEO_MAP or os.path.isfile(os.path.join(d, rel))) and is_real(d, rel, decl)
            return memo[url]
        share = real_share(shots, seen, real)
        per = {sid: "%d/%d" % (sum(1 for c in caps if any(f >= MIN_COVER and real(u) for u, f in c.items())), len(caps))
               for sid, caps in seen.items()}
    return evaluate(cp, plan, share), share, per


def main(argv):
    _c.refuse_unknown(argv, valued=("page",), usage=_USAGE)
    page = _c.argflag(argv, "page", None)
    args = [a for a in argv if not a.startswith("--") and a != page]
    if len(args) != 1 or not os.path.isfile(os.path.join(args[0], "shot_plan.json")):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    plan = json.load(open(os.path.join(d, "shot_plan.json"), encoding="utf-8"))
    shots = plan.get("shots") or []
    seen = probe_page(d, page, shots) if page else None
    probs, share, per = check(d, plan, shots, seen)
    if per:
        print("[register_qa] captures showing a real picture: " + "  ".join("%s %s" % kv for kv in per.items()))
    print("[register_qa] %s  subject %s, register %s, real share %s" % (
        "RED" if probs else "OK", _cp_subject(d), plan.get("register"),
        "unmeasured (no --page)" if share is None else "%d %%" % round(share * 100)))
    for p in probs:
        print("REGISTER  " + p)
    return 1 if probs else 0


def _cp_subject(d):
    try:
        return json.load(open(os.path.join(d, "content_plan.json"), encoding="utf-8")).get("subject")
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
