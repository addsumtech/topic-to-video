"""page_overlap_qa — do words or controls collide on a film page? Read from the page itself, over time.

    python3 scripts/page_overlap_qa.py <film_dir> [--page film.html] [--every 0.25] [--frames A-B] [--json]

A director-path film is one page whose every frame is `window.seek(t)` (SKILL.md step 6). This loads that page in
headless Chrome, steps t through the film (`_plan.json` frames / fps, else timeline.json's duration), and at each step collects the VISIBLE text and
controls — elements with their own text, buttons, inputs, [role=button], typeset equations ([data-math]) — with their
on-screen boxes. Two of them COLLIDE when neither contains the other and their boxes overlap by more than a quarter
of the smaller one. A collision that lasts at least MIN_S is reported with both elements' text and the time span.

Also WORDS CUT BY THE FRAME'S EDGE (EDGE-CUT): a line of readable text (20 px or taller, at 60 % strength or more)
whose glyphs, cut to every clipping ancestor, cross the picture's edge for EDGE_MIN_S or more. A camera following
typing left "…for topic-to-video itself, th" running off the right edge for over a second (topic-to-video launch
film, 2026-11-19; no check saw it). A deliberate bleed (giant type running off the frame) is marked `data-bleed-ok`.

Also WORDS TOO SMALL TO READ (SMALL): every visible line of the page's own words (DOM text, SVG text, and strings the
page draws into a 2D canvas of its own during the seek) at half strength or more whose FONT SIZE, as rendered, is
under LABEL_PX at a 1080 short side (scaled with the short side) for MIN_S or more: the same unit as the skill's rule
and the Looks' --look-label-size, and as caption_size_qa's floor, which converts the ink it reads back to a font size.
The report also gives the glyph height a reader sees (capitals and digits ~0.7 of the font in a cased script, an
ideograph's body ~0.9); every scale above it counts
(transforms, zoom, an SVG's CTM, a canvas's own transform and CSS size). Labels a page places at projected 3D points are
DOM text and are measured where they land. EXEMPT: captions (`[data-caption]`: caption_size_qa reads them from the
pixels), declared texture (`[data-small="why"]`, a canvas with `data-copy="texture"`), the `.credit` licence line, and
type dimmed under half strength (texture, not words). WHY: the LLM bench film (2026-12-18) set its source labels in a
28 px font and film_qc --frames was clean: no check in it measured any text but the captions.

WHY. A Grok Bot film (2026-11-17) laid buttons over one another; the user saw it and no check had. Pixels cannot tell
an overlap from a design, the page can: it knows which boxes are words and controls.
EXEMPT: anything inside an element marked `data-overlap-ok` (a deliberate stack, a pile of cards). Images and canvases
are not judged (type over a picture is a design choice). Boxes are axis-aligned, so a strongly rotated element is
judged by its bounding box (it can over-report there; mark it if it is intended).
Exit 0 clean, 1 on a collision, a cut line or a small label, 2 on a usage error, a missing page, or a page without window.seek.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

MIN_S = 0.5
EDGE_MIN_S = 0.75     # a line passing the edge in a push or a slide is gone sooner; one held there is cut
SHARE = 0.25
LABEL_PX = 32         # a label's glyphs (capitals and digits, an ideograph's body) at a 1080 short side: SKILL.md's floor
                      # (judged to the half pixel: anti-aliased ink is measured no finer)
_USAGE = "usage: page_overlap_qa.py <film_dir> [--page film.html] [--every 0.25] [--frames A-B] [--json]"

_JS = r"""
(async (times) => {
  if (typeof window.seek !== 'function') return {error: 'no window.seek'};
  const vis = (el) => {
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.35) return false;
      if (e.hasAttribute('data-overlap-ok')) return false;
    }
    return true;
  };
  const ownText = (el) => Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim().length > 0);
  const isCtl = (el) => /^(BUTTON|INPUT|SELECT|TEXTAREA)$/.test(el.tagName) || el.getAttribute('role') === 'button';
  const out = [], edges = [], small = [];
  // WORDS TOO SMALL TO READ: the height a reader sees, not the font-size — a cased script's (Latin, Greek, Cyrillic)
  // capitals and digits, an ideograph's body (国), any other letters' own ink; the smallest of those in the line,
  // times every scale above it (transforms, zoom, an SVG's CTM; a canvas's own transform and its CSS size)
  const meas = document.createElement('canvas').getContext('2d'), memo = new Map();
  const CASED = /[\p{Script=Latin}\p{Script=Greek}\p{Script=Cyrillic}\p{N}]/u, IDEO = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]/u;
  const ink = (font, s) => { const k = font + '\u0000' + s; if (!memo.has(k)) { meas.font = font; const m = meas.measureText(s);
    memo.set(k, m.actualBoundingBoxAscent + m.actualBoundingBoxDescent); } return memo.get(k); };
  const glyphs = (font, txt) => { let h = Infinity, other = '';     // px at the font's own size, or null (no letters)
    for (const ch of txt) { if (CASED.test(ch)) h = Math.min(h, ink(font, 'H')); else if (IDEO.test(ch)) h = Math.min(h, ink(font, '国'));
      else if (/\p{L}/u.test(ch)) other += ch; }
    if (other) h = Math.min(h, ink(font, other));
    return h === Infinity ? null : h; };
  const up = (e) => e.parentElement || (e.parentNode && e.parentNode.host) || null;
  // el's middle in a's own box, from a's transform origin (a perspective's scale differs from place to place)
  const middle = (el, a, o) => { const [ox, oy] = o.split(' ').map(parseFloat); let x = el.offsetWidth / 2, y = el.offsetHeight / 2, e = el;
    while (e && e !== a) { x += e.offsetLeft; y += e.offsetTop; e = e.offsetParent; }
    if (e !== a) { x = a.offsetWidth / 2; y = a.offsetHeight / 2; } return isFinite(x) && isFinite(y) ? [x - ox, y - oy] : [0, 0]; };
  const det = (cs, el, a) => { const tf = cs.transform; if (!tf || tf === 'none') return 1; const m = tf.match(/matrix(3d)?\(([^)]+)\)/); if (!m) return 1;
    const v = m[2].split(',').map(parseFloat); if (!m[1]) return Math.sqrt(Math.abs(v[0] * v[3] - v[1] * v[2]));
    // the plane's homography H = [v0 v4 v12; v1 v5 v13; v3 v7 v15]: its area scale at (x, y) is det H / w^3
    const [x, y] = middle(el, a, cs.transformOrigin), w = v[3] * x + v[7] * y + v[15];
    const H = v[0] * (v[5] * v[15] - v[13] * v[7]) - v[4] * (v[1] * v[15] - v[13] * v[3]) + v[12] * (v[1] * v[7] - v[5] * v[3]);
    return Math.sqrt(Math.abs(H / (w * w * w))); };
  const scaleOf = (el) => { if (typeof el.getScreenCTM === 'function') { const M = el.getScreenCTM(); if (M) return Math.sqrt(Math.abs(M.a * M.d - M.b * M.c)); }
    let s = 1; for (let a = el; a; a = up(a)) { const c = getComputedStyle(a); s *= det(c, el, a); const z = parseFloat(c.zoom || '1'); if (z > 0 && isFinite(z)) s *= z; }
    return s; };
  const strength = (el) => { let o = 1; for (let e = el; e && e.nodeType === 1; e = up(e)) { const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden') return 0; o *= parseFloat(cs.opacity); } return o; };
  const onScreen = (b) => b.width >= 1 && b.height >= 1 && b.right > 0 && b.bottom > 0 && b.left < innerWidth && b.top < innerHeight;
  const exempt = (el) => el.closest('[data-caption],[data-small],.credit');
  const drawn = window.__labelCanvasText || [];
  for (const t of times) {
    drawn.length = 0;
    const r = window.seek(t); if (r && r.then) await r;
    for (const el of document.body.querySelectorAll('*')) {
      if (/^(SCRIPT|STYLE|NOSCRIPT|TITLE)$/.test(el.tagName)) continue;
      const tn = Array.from(el.childNodes).filter(n => n.nodeType === 3 && /[\p{L}\p{N}]/u.test(n.textContent));
      if (!tn.length || exempt(el) || strength(el) < 0.5) continue;
      if (!tn.some(n => { const rg = document.createRange(); rg.selectNodeContents(n); return Array.from(rg.getClientRects()).some(onScreen); })) continue;
      const cs = getComputedStyle(el), fs = parseFloat(cs.fontSize) || 0; if (!(fs > 0)) continue;
      const txt = tn.map(n => n.textContent).join(' ').replace(/\s+/g, ' ').trim();
      const g = glyphs(cs.fontStyle + ' ' + cs.fontWeight + ' ' + fs + 'px ' + cs.fontFamily, txt); if (g == null) continue;
      small.push({t, a: txt.slice(0, 40), h: g * scaleOf(el), fs: fs * scaleOf(el)});
    }
    // and words drawn into a canvas on the page (not a texture: data-copy="texture" declares one) during this seek
    for (const d of drawn) { const c = d.c; if (!c.isConnected || (c.dataset && c.dataset.copy === 'texture') || exempt(c)) continue;
      const b = c.getBoundingClientRect(); if (!onScreen(b) || !(c.height > 0) || d.alpha * strength(c) < 0.5) continue;
      const g = glyphs(d.font, d.text); if (g == null) continue;
      const k = d.k * b.height / c.height; small.push({t, a: d.text.trim().slice(0, 40), h: g * k, fs: parseFloat((d.font.match(/([\d.]+)px/) || [0, 0])[1]) * k}); }
    const items = [];
    for (const el of document.body.querySelectorAll('*')) {
      const math = el.getAttribute('data-math');    // a typeset equation (assets/html/math.js): glyph paths, no text
      if (!(ownText(el) || isCtl(el) || math)) continue;
      if (!vis(el)) continue;
      // per LINE fragment: a highlight that wraps has one box per line; its overall box would span both lines
      // and "overlap" its neighbour on the next line (a false collision measured on a real film)
      const frags = Array.from(el.getClientRects()).filter(b => b.width * b.height >= 40 && b.right > 0 && b.bottom > 0
                                                             && b.left < innerWidth && b.top < innerHeight);
      if (!frags.length) continue;
      items.push({el, frags, label: (math || el.innerText || el.value || el.tagName).trim().slice(0, 40)});
    }
    // words cut by the FRAME's edge: a text line whose glyphs (trailing spaces left out), cut to every clipping
    // ancestor, still cross the edge of the picture, read at a readable size and strength
    for (const el of document.body.querySelectorAll('*')) {
      const tn = Array.from(el.childNodes).filter(n => n.nodeType === 3 && n.textContent.trim());
      if (!tn.length || !vis(el) || el.closest('[data-bleed-ok]')) continue;
      if (!tn.some(n => /[\p{L}\p{N}]/u.test(n.textContent))) continue;   // words, not a rule of box-drawing marks
      let op = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) op *= parseFloat(getComputedStyle(e).opacity);
      if (op < 0.6) continue;
      let clip = {left: -1e9, top: -1e9, right: 1e9, bottom: 1e9};
      for (let e = el.parentElement; e && e !== document.body; e = e.parentElement) {
        const cs = getComputedStyle(e);
        if (cs.overflow !== 'visible' || cs.overflowX !== 'visible' || cs.overflowY !== 'visible' || cs.clipPath !== 'none') {
          const r = e.getBoundingClientRect();
          clip = {left: Math.max(clip.left, r.left), top: Math.max(clip.top, r.top), right: Math.min(clip.right, r.right), bottom: Math.min(clip.bottom, r.bottom)};
        }
      }
      for (const n of tn) {
        const txt = n.textContent, a = txt.search(/\S/), b = txt.length - (txt.length - txt.trimEnd().length);
        const rg = document.createRange(); rg.setStart(n, a); rg.setEnd(n, b);
        for (const q of rg.getClientRects()) {
          if (q.height < 20) continue;
          // what shows: the glyphs cut to the clipping ancestors and the picture. They are cut BY THE FRAME where a
          // side of what shows lies on the picture's edge (a shot's own frame-sized clip box counts as the frame)
          const v = {left: Math.max(q.left, clip.left, 0), top: Math.max(q.top, clip.top, 0),
                     right: Math.min(q.right, clip.right, innerWidth), bottom: Math.min(q.bottom, clip.bottom, innerHeight)};
          if (v.right - v.left < 4 || v.bottom - v.top < 4) continue;
          const cut = (q.left < v.left - 2 && v.left <= 2) || (q.right > v.right + 2 && v.right >= innerWidth - 2)
                   || (q.top < v.top - 2 && v.top <= 2) || (q.bottom > v.bottom + 2 && v.bottom >= innerHeight - 2);
          if (cut) { edges.push({t, a: txt.trim().slice(0, 40)}); break; }
        }
      }
    }
    for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
      const A = items[i], B = items[j];
      if (A.el.contains(B.el) || B.el.contains(A.el)) continue;
      let hit = false;
      for (const a of A.frags) { for (const b of B.frags) {
        const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
        const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (w > 0 && h > 0 && w * h > %SHARE% * Math.min(a.width * a.height, b.width * b.height)) { hit = true; break; }
      } if (hit) break; }
      if (hit) out.push({t, a: A.label, b: B.label});
    }
  }
  return {hits: out, edges, small: small.filter(x => x.fs < %FLOOR% - 0.5).map(x => ({t: x.t, a: x.a, h: +x.h.toFixed(1), fs: +x.fs.toFixed(1)}))};
})(%TIMES%)
"""

# every string the page draws into a canvas of its own (fillText / strokeText), with the font, the drawing transform's
# scale and alpha, for the small-words probe above; recorded from the first script on, emptied before each seek
CANVAS_TEXT = r"""
(() => { const log = window.__labelCanvasText = []; const C = window.CanvasRenderingContext2D; if (!C) return;
  for (const m of ['fillText', 'strokeText']) { const f = C.prototype[m];
    C.prototype[m] = function (txt) { try { const T = this.getTransform();
        if (this.canvas && this.canvas.isConnected && log.length < 5000)
          log.push({c: this.canvas, text: String(txt), font: this.font, k: Math.sqrt(Math.abs(T.a * T.d - T.b * T.c)), alpha: this.globalAlpha});
      } catch (e) {} return f.apply(this, arguments); }; } })();
"""


def label_floor(W, H):
    """The label floor in px of glyph height for a W x H frame: LABEL_PX at a 1080 short side, scaled with it."""
    return LABEL_PX * min(W, H) / 1080.0


def _key(text):
    """A label's identity over time: its words with the numbers taken out (a counter ticking "spent 2", "spent 4"...
    is one label, and pages often rebuild their labels every seek)."""
    import re
    return re.sub(r"\d+([.,]\d+)*", "#", text)


def spans(hits, every, min_s=MIN_S):
    """[(a, b, start, end)] for each pair that collides over consecutive samples for at least min_s."""
    by = {}
    for h in hits:
        by.setdefault((h["a"], h["b"]), []).append(h["t"])
    out = []
    for (a, b), ts in by.items():
        ts.sort()
        s = prev = ts[0]
        for t in ts[1:] + [None]:
            if t is not None and t - prev <= every * 1.5:
                prev = t
                continue
            if prev - s + every >= min_s:
                out.append((a, b, round(s, 2), round(prev + every, 2)))
            if t is not None:
                s = prev = t
    return sorted(out, key=lambda x: x[2])


def main(argv):
    _c.refuse_unknown(argv, valued=("page", "every", "frames"), switches=("json",), usage=_USAGE)
    span = _c.frame_span(argv)
    args = [a for a in argv if not a.startswith("--") and a not in (_c.argflag(argv, "page", None), _c.argflag(argv, "every", None),
                                                                        _c.argflag(argv, "frames", None))]
    if len(args) != 1:
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    page = os.path.join(d, _c.argflag(argv, "page", "film.html"))
    every = float(_c.argflag(argv, "every", 0.25))
    if not os.path.isfile(page):
        print("page_overlap_qa: no page at %s" % page, file=sys.stderr)
        return 2
    plan = os.path.join(d, "_plan.json")
    dur, fps = 60.0, _c.plan_fps(d)
    if os.path.isfile(plan):
        p = json.load(open(plan, encoding="utf-8"))
        dur = float(p.get("frames", 0)) / fps or dur
    else:                                        # the blocking page, before the build: the voice's clock
        import _filmpage
        dur = (_filmpage.film_frames_count(d, fps) or dur * fps) / fps
    times = [round(i * every, 3) for i in range(int(dur / every))]
    if span:                                     # one builder's stretch only (film_qc --frames)
        times = [t for t in times if span[0] / fps <= t < span[1] / fps]
    # served over http and loaded as film_frames loads it (fonts, window.filmReady): from file:// a page with absolute
    # script paths never defined window.seek, and the check failed on both 2026-11-18 films instead of looking
    import _filmpage as _fp
    W, H = _fp.page_size(page)
    floor = label_floor(W, H)
    port, srv = _fp.serve(d)
    hits, edge_hits, small = [], [], []
    try:
        pg = _fp.FilmPage(port, os.path.relpath(page, d), init_script=CANVAS_TEXT)
        try:
            for k in range(0, len(times), 40):
                js = (_JS.replace("%TIMES%", json.dumps(times[k:k + 40])).replace("%SHARE%", str(SHARE))
                      .replace("%FLOOR%", "%.2f" % floor))
                val = pg.ev(js, True) or {}
                if val.get("error"):
                    print("page_overlap_qa: %s — the page must expose window.seek(t)" % val["error"], file=sys.stderr)
                    return 2
                hits += val.get("hits", [])
                edge_hits += [dict(h, b="the frame's edge") for h in val.get("edges", [])]
                small += val.get("small", [])
        finally:
            pg.close()
    except _fp.PageError as e:
        print("page_overlap_qa: %s" % e, file=sys.stderr)
        return 2
    finally:
        srv.shutdown()
    found = spans(hits, every)
    cut = spans(edge_hits, every, EDGE_MIN_S)
    seen = {}                                    # per label: its last text and its smallest glyph height
    for x in small:
        k = _key(x["a"])
        if k not in seen or x["h"] <= seen[k]["h"]:
            seen[k] = x
    tiny = [(seen[a], s, e) for a, _b, s, e in spans([dict(x, a=_key(x["a"]), b="") for x in small], every)]
    if "--json" in argv:
        print(json.dumps({"collisions": [{"a": a, "b": b, "start": s, "end": e} for a, b, s, e in found],
                          "cut_by_edge": [{"a": a, "start": s, "end": e} for a, _b, s, e in cut],
                          "small": [{"a": x["a"], "glyph_px": x["h"], "font_px": x["fs"], "floor_px": round(floor, 1),
                                     "start": s, "end": e} for x, s, e in tiny]}, ensure_ascii=False))
    else:
        for a, b, s, e in found:
            print("COLLIDE  %.2f-%.2fs  %r over %r" % (s, e, a, b))
        for a, _b, s, e in cut:
            print("EDGE-CUT %.2f-%.2fs  %r runs off the frame's edge (reframe, wrap, or mark a deliberate bleed data-bleed-ok)" % (s, e, a))
        for x, s, e in tiny:
            print("SMALL    %.2f-%.2fs  %r: a %.0f px font as rendered (glyphs %.0f px tall), under the %.0f px label "
                  "floor at %dx%d — set it larger, or dim it under half "
                  "strength / mark it data-small=\"why\" if it is texture, not words to read" % (s, e, x["a"], x["fs"], x["h"], floor, W, H))
        print("[page_overlap_qa] %s  %d collision(s), %d line(s) cut by the frame's edge, %d label(s) too small to read over "
              "%.0f s sampled every %.2f s" % ("OK" if not (found or cut or tiny) else "RED", len(found), len(cut), len(tiny), dur, every))
    return 1 if (found or cut or tiny) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
