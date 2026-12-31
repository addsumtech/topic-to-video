#!/usr/bin/env python3
"""animatic — the film's boards cut to its real voice, before anything is built: rhythm, cuts and what is on screen
under each line, judged for seconds of work instead of a full render.

    python3 scripts/animatic.py <film_dir> [--out design/animatic.mp4] [--fps 12] [--width N] [--page film.html]

The cut has the FILM's shape (the page's film-size, else the first board's), its short side 720 px unless --width says: a
9:16 film was shown to its user as a sliver in the middle of a 16:9 frame (two films, found 2026-12-26).

Reads `shot_plan.json` (shots: id, start, end, technique, hero), `timeline.json` (the voice clock: lines with start,
end, text, clip, trim) and the boards: `design/boards/<shot id>.png|jpg` for any shot (a rough blocking frame or a
sketch), else the hero keyframes `design/keyframes/*.png` in hero order for the `hero: true` shots, else a GREY CARD
drawn from the shot's paragraph in `design/treatment.md` and marked BOARD MISSING — so a shot nobody has pictured is
visible as such. Each frame carries the shot id and time (top left; it is a working cut) and the spoken line as a
caption. The voice: `audio/voice.wav` when the film has one, else every line's clip placed at its start.
`--page film.html`: the BLOCKING cut — every shot without its own board is captured from the film's page itself at
20 / 50 / 85 % of its span (scripts/_filmpage.py; the page's own captions hidden) and shown as three steps, so the
animatic is the real composition on the real clock, rough as it is; an own board still wins, a hero keyframe does not
(it is a still: pasted over a hero shot, the reviewer judged the film's best moments as frozen frames, Claude film
2026-12-04).

THE CAPTION AT ITS HOME. With --page, the captions are the page's own: its `[data-caption]` element read through the
film (the cues film_deliver's .srt uses) and drawn by the page alone, so each shows in the film's colour, face, size
and place. Without a page caption, each chunk of the classic chunker is drawn ON the picture at the film's one
caption home (caption_spots.home: bottom centre; above the feed's own words on a 9:16 film), at 56 px of the short side's 1080. A hero keyframe is a finished frame that carries
its own caption: nothing is drawn over it (the slide-maker intro showed two, 2026-12-02); a board in design/boards
is a caption-free blocking frame. The user approves the animatic with the captions where the film will have them.
On 2026-11-26 the Apollo animatic showed the line only under the picture. Re-framing every shot for a fixed caption
after approval cost a full re-render.

THE LAYOUT CHECKS (with --page), before the user sees the cut: every capture's caption home must be quiet ground
(caption_spots.ground), plus page_overlap_qa (words colliding, a readable line cut by the frame's edge; ~80 s for a
2-minute film) on the blocking page, plus the 3D stage's contacts at every capture (st.contacts(): a thing cutting
through another or sunk into the floor, one inside another, a body in front of a screen's words; ~0.1 s a capture).
The Claude film's error card met its turned terminal at its own angle and the NEW badge did not turn with Clawd from
the first blocking on; nobody saw it until the user did, after the build (2026-12-04). The full stage_contacts_qa sweep
(every 1/15 s: 29 min on Apollo), the placeholder check and the polish checks wait for the build's one film_qc: the
blocking is rough by design. On Apollo (2026-11-26) a bar ran out past its panel and lines
were cut at the edge. Those were found only after the full build, and each fix cost a re-render. Found here, they
cost an edit to the blocking.

WHY. A film with three hero keyframes went straight to the full build; its pacing faults (a 1.5 s pull from close to
wide, a scribble standing in for "router", six shots of one framing) were found only after it was built, each fix a
re-render (Grok Bot 2026-11-18). The industry's order is boards -> animatic -> build; the user approves this.
THE OBJECTS (2026-11-27). `shot_plan.json` lists the film's recurring objects: `"objects": [{"name", "reference",
"render"}]`, the reference a real photo or plan in the film folder and the render the model the film draws, at a
comparable angle. The animatic writes `design/objects.jpg`, each reference beside its render, which is shown to the
user at the design checkpoint with the keyframes. `--objects` writes that sheet ALONE (no timeline, no voice), at the
keyframes: the designer builds each hero beside its reference and the keyframe reviewer judges the pair (2026-12-19:
the rail bench modelled its rail and clips from memory, references still "TO_FETCH_...", and no reviewer saw one
before the animatic). Each render's surface_qa CLAY share is printed beside it (a lit surface with no texture). A film with no recurring physical object says why in
`"objects_note"`. WHY: the Titanic film's hero, the ship, was a box-built stand-in from its first blocking to its
build, seen from 0:13 on. The keyframes never showed it whole, so nobody compared it with the ship. The user: "this
shouldn't be your mistake; make every object as refined and beautiful as possible".

THE PHYSICS (2026-11-27). A film that shows a physical process (water flooding a hull, light bending, a gear train,
air through a wing) lists it: `"physics": [{"phenomenon", "behaviour", "basis", "shots"}]`: how it really happens
(direction, what drives it, levels and rates, what it never does), the source passage or first principle it rests on,
and the shots that show it. Every shot showing it is built and reviewed against that line. A film with none says so
in `"physics_note"`. WHY: the Titanic film showed the sea spraying OUT of the hull where it was pushed in, a boiler
room half full when the inquiry says water was only coming up from under its floor, and the moment the sea reached the
top of the bulkhead (the inquiry's own turning point) never shown. Nobody had written down how the flooding behaves,
so the build improvised it. The user: details must be accurate and true to life, "符合实际".

THE REGISTER (2026-12-10). The content plan's `subject` and the plan's `register` + `register_why` must be written,
and a `real` subject (a real place, person or history) must show its real, sourced pictures over most of the film,
measured at these same captures (scripts/register_qa.py). WHY: the Shenzhen film told a real city as a clay diorama.

THE MOTION PREVIEW: `--motion` draws the page itself at 15 frames a second (into work/preview), lays the film's sound under it
(audio/mix.wav, else the voice) and writes `design/motion_preview.mp4` at the film's own size: what the blind viewer and the user
watch. Where the page is quick to draw (a film acted by drawn figures) it is the animatic itself. It needs no shot_plan.json, and says how long the
full render will take, from what these frames took. (Until 2026-12-31 every film wrote its own ffmpeg line for this.)

THE LEDGER. Each run is counted in <film_dir>/_renders.jsonl (scripts/render_ledger.py): its page captures as rendered
frames, the pasted animatic frames apart (`composited`); film_status reads the last run as the approved cut.

Exit 0 written (prints how many shots lack a board), 1 written but a layout check or the objects list found something
to fix first (listed), 2 usage error or missing plan/timeline.
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = ("usage: animatic.py <film_dir> [--out design/animatic.mp4] [--fps 12] [--width N] [--page film.html]\n"
          "       animatic.py <film_dir> --motion [--fps 15] [--page film.html] [--out design/motion_preview.mp4]      (the page itself, moving)\n"
          "       animatic.py <film_dir> --objects      (design/objects.jpg alone, at the keyframes)\n"
          "       animatic.py <film_dir> --keyframes    (the script's own captions onto design/keyframes/clean/*.png)")
STEPS = (0.2, 0.5, 0.85)


ONLY_CAPTION = ("(() => { const s = document.createElement('style'); s.id = '__only_caption'; s.textContent ="
                " '* { visibility: hidden !important } [data-caption], [data-caption] * { visibility: visible !important }"
                " html, body { background: transparent !important }'; document.head.appendChild(s); })()")


def page_caption_layers(p, total, td):
    """[(t0, t1, text, png)] the page's own captions (film_deliver.page_cues), each drawn by the page alone on a
    transparent frame at its cue's middle: its colour, face, size, outline and place, one layer per cue. [] when the
    page marks no `[data-caption]` or never shows one. WHY: the slide-maker intro's animatic (2026-12-02) drew every
    caption white with a black outline, wrapped, chunked by the classic rule: a caption the film would not use."""
    import film_deliver as fdl
    cues = fdl.page_cues(p, total) or []
    if not cues:
        return []
    out = []
    p.cmd("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}}, p.sid)
    p.ev(ONLY_CAPTION)
    try:
        for k, (a, b, text) in enumerate(cues):
            path = os.path.join(td, "cap_%04d.png" % k)
            p.seek((a + b) / 2)
            p.shot(path, "png")
            out.append((a, b, text, path))
    finally:
        p.ev("document.getElementById('__only_caption').remove()")
        p.cmd("Emulation.setDefaultBackgroundColorOverride", {}, p.sid)
    return out


def page_boards(d, page, shots, have, td, total=None):
    """({shot id: [3 capture paths]} for shots not in `have`, drawn by the film's own page at 20/50/85 % of each,
    page_caption_layers when `total` is given, [(shot id, step %, contact)] the 3D stage's contacts at each capture,
    {shot id: [{picture url: share of the frame}]} what register_qa reads at each capture, [pictures that are not there])."""
    import _filmpage as _fp
    import register_qa
    from stage_contacts_qa import _PROBE
    port, srv = _fp.serve(d)
    out, caps, touch, seen = {}, [], [], {}
    try:
        p = _fp.FilmPage(port, page)
        from film_deliver import CAPTION_SELECTORS
        if total:
            caps = page_caption_layers(p, total, td)
        hide = ("document.querySelectorAll(%s).forEach(e => e.style.setProperty('visibility', 'hidden', 'important'))"
                % json.dumps(CAPTION_SELECTORS))
        try:
            for s in shots:
                if have.get(s["id"]):
                    continue
                a, b = float(s["start"]), float(s["end"])
                out[s["id"]], seen[s["id"]] = [], []
                for k, u in enumerate(STEPS):
                    path = os.path.join(td, "pg_%s_%d.jpg" % (s["id"], k))
                    p.seek(a + (b - a) * u)
                    p.ev(hide)
                    p.ev("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))", True)
                    p.shot(path, "jpeg", 92)
                    out[s["id"]].append(path)
                    touch += [(s["id"], int(u * 100), c) for c in (p.ev(_PROBE) or [])]
                    seen[s["id"]].append(p.ev(register_qa.PROBE) or {})
        finally:
            p.close()
    finally:
        srv.shutdown()
    return out, caps, touch, seen, srv.missing


def treatment_lines(path):
    """{shot id: its paragraph} from design/treatment.md ("**s03 · ... .** what we see ...")."""
    out = {}
    if not os.path.isfile(path):
        return out
    text = open(path, encoding="utf-8").read()
    for m in re.finditer(r"\*\*(s\d+)\b(.*?)\*\*(.*?)(?=\n\s*\n|\n\*\*s\d+\b|\Z)", text, re.S):
        out[m.group(1)] = re.sub(r"\s+", " ", (m.group(2).strip(" ·.") + ". " + m.group(3)).strip())
    return out


def boards(d, shots):
    """{shot id: image path or None} — own board, else the hero keyframes in order, else None."""
    own = {}
    for p in glob.glob(os.path.join(d, "design", "boards", "*")):
        sid = os.path.splitext(os.path.basename(p))[0]
        if p.lower().endswith((".png", ".jpg", ".jpeg")):
            own[sid] = p
    keys = sorted(glob.glob(os.path.join(d, "design", "keyframes", "*.png")))
    heroes = [s["id"] for s in shots if s.get("hero")]
    out = {}
    for s in shots:
        if s["id"] in own:
            out[s["id"]] = own[s["id"]]
        elif s["id"] in heroes and heroes.index(s["id"]) < len(keys):
            out[s["id"]] = keys[heroes.index(s["id"])]
        else:
            out[s["id"]] = None
    return out


def _font(size, bold=False):
    """A face that has CJK glyphs (an animatic's caption may be Chinese): a full system CJK font first, the skill's
    bundled Noto SC subset next, DejaVu last (Latin only). The first version fell to DejaVu and drew Chinese as boxes."""
    from PIL import ImageFont
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts")
    for p, idx in (("/System/Library/Fonts/Hiragino Sans GB.ttc", 1 if bold else 0),
                   ("/System/Library/Fonts/STHeiti Medium.ttc" if bold else "/System/Library/Fonts/STHeiti Light.ttc", 0),
                   ("/System/Library/Fonts/PingFang.ttc", 0),
                   ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
                   (os.path.join(here, "NotoSansSC-Subset.ttf"), 0),
                   (os.path.join(here, "DejaVuSans.ttf"), 0)):
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size, index=idx)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap(text, font, width):
    """Lines no wider than `width` px in `font`: words break at spaces, CJK at any character (a character-count wrap
    tuned for Latin let a Chinese line run off the frame)."""
    import re as _re
    toks = _re.findall(r"[\u2e80-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]|[^\s\u2e80-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]+|\s+", text or "")
    lines, cur = [], ""
    for t in toks:
        nxt = cur + t
        closing = t in "，。、；：！？）」』”’》〉,.;:!?)"           # never starts a line (it stays on the one before)
        if cur and font.getlength(nxt.rstrip()) > width and not t.isspace() and not closing:
            lines.append(cur.rstrip())
            cur = t.lstrip()
        else:
            cur = nxt
    if cur.strip():
        lines.append(cur.strip())
    return lines


def _card(W, H, shot, para):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), (58, 60, 66))
    g = ImageDraw.Draw(im)
    g.rectangle((int(W * 0.04), int(H * 0.06), int(W * 0.96), int(H * 0.78)), outline=(120, 124, 132), width=3)
    g.text((int(W * 0.07), int(H * 0.10)), "BOARD MISSING", fill=(255, 170, 90), font=_font(int(min(W, H) * 0.04), True))
    g.text((int(W * 0.07), int(H * 0.17)), shot.get("technique") or shot["id"], fill=(240, 240, 244), font=_font(int(min(W, H) * 0.05), True))
    body = wrap(para or "(no treatment line)", _font(int(min(W, H) * 0.032)), int(W * 0.86))[:9]
    for i, ln in enumerate(body):
        g.text((int(W * 0.07), int(H * (0.27 + i * 0.05))), ln, fill=(200, 202, 208), font=_font(int(min(W, H) * 0.032)))
    return im


def _fit(path, W, H, mode="RGB"):
    """The picture fitted into W x H (centred); mode "RGBA" keeps its transparency around it."""
    from PIL import Image
    src = Image.open(path).convert(mode)
    k = min(W / src.width, H / src.height)
    src = src.resize((max(1, int(src.width * k)), max(1, int(src.height * k))), Image.LANCZOS)
    im = Image.new(mode, (W, H), (0, 0, 0, 0) if mode == "RGBA" else (0, 0, 0))
    im.paste(src, ((W - src.width) // 2, (H - src.height) // 2))
    return im


def _voice(d, lines, total, out):
    va = os.path.join(d, "audio", "voice.wav")
    if os.path.isfile(va):
        return va
    ins, chain, labs = [], [], []
    for k, ln in enumerate(l for l in lines if l.get("clip") and os.path.isfile(os.path.join(d, l["clip"]))):
        a, b = (ln.get("trim") or [0, None])[:2]
        ins += ["-i", os.path.join(d, ln["clip"])]
        trim = "atrim=%.3f%s," % (a, (":%.3f" % b) if b else "")
        chain.append("[%d:a]%sasetpts=PTS-STARTPTS,adelay=%d:all=1[a%d]" % (k, trim, int(ln["start"] * 1000), k))
        labs.append("[a%d]" % k)
    if not labs:
        return None
    chain.append("%samix=inputs=%d:normalize=0,apad=whole_dur=%.3f[out]" % ("".join(labs), len(labs), total))
    subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(chain), "-map", "[out]",
                    "-ar", "48000", "-ac", "1", out], check=True)
    return out


def caption_chunks(lines):
    """[(t0, t1, text)] the film's burned captions: each line chunked as film_deliver's .srt chunks it."""
    import render
    out = []
    for ln in lines:
        a, b = float(ln["start"]), float(ln["end"])
        words = [{"w": w["w"], "t": float(w["t"]) - a} for w in ln.get("words") or []]
        for c in render._captions_for({"narration": ln["text"], "duration": max(0.1, b - a)}, words or None):
            out.append((a + c["start"], a + c["end"], c["text"]))
    return out


def caption_box(text, w, h, face=None):
    """(lines, font, box) of a caption at the home in a w x h frame: 56 px of the short side's 1080, wrapped to 70 % of
    the width (to the feed's safe area on a 9:16 film), the last line on the home, earlier lines stacked above it; box
    (x0, y0, x1, y1) with caption_spots' margin. face: the film's own font file."""
    import caption_spots as cs
    size = round(56 * min(w, h) / 1080)
    from PIL import ImageFont
    font = ImageFont.truetype(face, size) if face else _font(size, True)
    (cx, cy), safe, lh = cs.home(w, h), cs.feed_safe(w, h), size * 1.25
    lines = wrap(text, font, min(0.7 * w, 2 * (min(cx - safe[0], safe[2] - cx) - cs.MARGIN)) if safe else 0.7 * w)
    half = max(font.getlength(ln) for ln in lines) / 2 + cs.MARGIN
    box = (int(cx - half), int(cy - (len(lines) - 1) * lh - size * 0.8), int(cx + half), int(cy + size * 0.8))
    return lines, font, box


def draw_caption(im, text, ink="white", edge="black", face=None):
    """Draw a caption at the film's home on im, at the size the film has it; edge None: no outline."""
    from PIL import ImageDraw
    lines, font, (x0, _y0, x1, y1) = caption_box(text, *im.size, face)
    g, thick = ImageDraw.Draw(im), max(1, round(min(im.size) / 360)) if edge else 0
    for i, ln in enumerate(lines):
        g.text(((x0 + x1) / 2, y1 - font.size * 0.8 - (len(lines) - 1 - i) * font.size * 1.25), ln, fill=ink, font=font,
               anchor="mm", stroke_width=thick, stroke_fill=edge)


def keyframes(d):
    """--keyframes: put the script's captions on the hero moments, where and as big as the film will have them.

    The designer renders each moment WITHOUT a caption into design/keyframes/clean/<name>.png and names the line it is
    under in design/keyframes/captions.json, {"<name>": "<line id of timeline.json>", or null when nothing is said there}
    (and "font": a .ttf/.otf/.ttc of the film, when it has its own). The line's widest caption is drawn onto the moment,
    in the ink its ground asks for, and design/keyframes/<name>.png and design/keyframes.jpg are the result. Exit 1 when a caption
    would not stand on quiet ground, or a moment has no line. WHY: the Bly film's designer set the captions itself, at 41 px where the film has 56:
    every shot was composed around a caption smaller than the real one, and 11 of 28 had to be framed again when the rough
    cut showed it (2026-12-28). A caption the designer cannot size cannot be the wrong size."""
    import numpy as np
    from PIL import Image
    import caption_spots as cs
    kf = os.path.join(d, "design", "keyframes")
    names = {os.path.splitext(os.path.basename(p))[0]: p for p in sorted(glob.glob(os.path.join(kf, "clean", "*.png")))}
    cj, tp = os.path.join(kf, "captions.json"), os.path.join(d, "timeline.json")
    if not (names and os.path.isfile(cj) and os.path.isfile(tp)):
        print("animatic --keyframes: needs timeline.json, each hero moment without its caption in design/keyframes/clean/<name>.png, and "
              'design/keyframes/captions.json {"<name>": "<line id>" or null}', file=sys.stderr)
        return 2
    under = json.load(open(cj, encoding="utf-8"))
    lines = {ln["id"]: ln for ln in json.load(open(tp, encoding="utf-8")).get("lines") or []}
    face = under.pop("font", None)
    face = os.path.join(d, face) if face else None
    reds = ["%s: in captions.json, but there is no clean/%s.png" % (n, n) for n in under if n not in names]
    for n, p in names.items():
        im = Image.open(p).convert("RGB")
        if n not in under or under[n] and under[n] not in lines:
            reds.append("%s: %s" % (n, "no line in timeline.json is called %s" % under[n] if n in under else
                                    "name its line in captions.json (null: nothing is said there)"))
        elif not under[n]:
            print("[animatic] %s: no caption, nothing is said there" % n)
        else:
            boxes = {c[2]: caption_box(c[2], *im.size, face)[2] for c in caption_chunks([lines[under[n]]])}
            text = max(boxes, key=lambda c: (boxes[c][2] - boxes[c][0]) * (boxes[c][3] - boxes[c][1]))
            x0, y0, x1, y1 = boxes[text]
            tone = cs.ground([np.asarray(im)[max(0, y0):y1, max(0, x0):x1]])
            draw_caption(im, text, "#141414" if tone == "light" else "white", None if tone else "black", face)
            if not tone:
                reds.append('%s: its caption ("%s") does not stand on quiet ground: move the camera, the light or the thing, never '
                            "the caption, nor its size" % (n, text))
        im.save(os.path.join(kf, n + ".png"))
    import contact_sheet
    contact_sheet.tile([os.path.join(kf, n + ".png") for n in names], os.path.join(d, "design", "keyframes.jpg"))
    for r in reds:
        print("KEYFRAME  " + r)
    return 1 if reds else 0


def home_blocked(steps, shots, chunks):
    """[(shot id, step %, caption)] where the caption home is not one clear ground on a page capture, for any caption
    spoken in the shot, on the steps it is on screen (the nearest one when it falls between two). A page's own caption
    layer (a 4th item) is judged where the page draws it."""
    import numpy as np
    from PIL import Image
    import caption_spots as cs
    out = []
    for s in shots:
        caps = [c for c in chunks if min(c[1], float(s["end"])) - max(c[0], float(s["start"])) > 0.1]   # less: a cue's own rounding
        if not steps.get(s["id"]) or not caps:
            continue
        s0, span = float(s["start"]), float(s["end"]) - float(s["start"])
        at = [s0 + STEPS[k] * span for k in range(len(steps[s["id"]]))]
        for k, path in enumerate(steps[s["id"]]):
            a = np.asarray(Image.open(path).convert("RGB"))
            h, w = a.shape[:2]
            for c in caps:
                on = [i for i, t in enumerate(at) if c[0] <= t < c[1]]
                if k not in (on or [min(range(len(at)), key=lambda i: abs(at[i] - (c[0] + c[1]) / 2))]):
                    continue            # it is not on screen in this step: the picture under it then is another one
                text = c[2]
                if len(c) > 3:
                    bb = Image.open(c[3]).getchannel("A").getbbox()
                    if not bb:
                        continue
                    sc = w / Image.open(c[3]).width
                    x0, y0, x1, y1 = (max(0, int(bb[0] * sc) - cs.MARGIN), max(0, int(bb[1] * sc) - cs.MARGIN),
                                      min(w, int(bb[2] * sc) + cs.MARGIN), min(h, int(bb[3] * sc) + cs.MARGIN))
                else:
                    x0, y0, x1, y1 = caption_box(text, w, h)[2]
                if x0 < 0 or y0 < 0 or x1 > w or y1 > h or not cs.ground([a[y0:y1, x0:x1]]):
                    out.append((s["id"], int(STEPS[k] * 100), text))
                    break
    return out


def under_the_feed(chunks):
    """[(caption, its box, the frame's size)] of a page's own captions that a vertical feed would draw its words or
    buttons over (caption_spots.FEED_SAFE)."""
    from PIL import Image
    import caption_spots as cs
    out = []
    for c in chunks:
        if len(c) > 3:
            im = Image.open(c[3])
            bb = im.getchannel("A").getbbox()
            if bb and cs.outside_feed(bb, *im.size):
                out.append((c[2], bb, im.size))
    return out


def film_shape(d, page, bd):
    """(w, h) of the film being cut: its page's own size, else its first board's, else 16:9."""
    if page:
        import _filmpage as _fp
        return _fp.page_size(os.path.join(d, page))
    from PIL import Image
    first = next((p for p in bd.values() if p), None)
    return Image.open(first).size if first else (1920, 1080)


def object_sheet(d, plan):
    """(problems, sheet path or None): every listed object's reference beside its render in design/objects.jpg."""
    from PIL import Image, ImageDraw
    objs = plan.get("objects") if isinstance(plan, dict) else None
    if objs is None:
        if isinstance(plan, dict) and str(plan.get("objects_note") or "").strip():
            return [], None
        return ["shot_plan.json lists no `objects`: name each recurring object with its real `reference` (a photo or "
                "plan in the film folder) and a `render` of the model the film draws, or say why there is none in "
                "`objects_note`"], None
    probs, rows = [], []
    for o in objs:
        name = o.get("name") or "?"
        ref, ren = (os.path.join(d, o.get(k) or "") for k in ("reference", "render"))
        miss = [k for k, p in (("reference", ref), ("render", ren)) if not o.get(k) or not os.path.isfile(p)]
        if miss:
            probs.append("object %r: no %s file" % (name, " / ".join(miss)))
        else:
            rows.append((name, ref, ren))
    if not rows:
        return probs or ["`objects` is empty: list them, or replace it with `objects_note`"], None
    W, H = 960, 540
    sheet = Image.new("RGB", (2 * W, len(rows) * (H + 48)), (14, 15, 17))
    g = ImageDraw.Draw(sheet)
    for i, (name, ref, ren) in enumerate(rows):
        y = i * (H + 48)
        g.text((12, y + 10), "%s — reference (left) and the film's model (right)" % name, fill=(255, 220, 120),
               font=_font(26, True))
        for k, p in enumerate((ref, ren)):
            sheet.paste(_fit(p, W, H), (k * W, y + 48))
    out = os.path.join(d, "design", "objects.jpg")
    sheet.save(out, quality=88)
    import numpy as np
    import surface_qa
    for name, _ref, ren in rows:
        c = surface_qa.clay_stats(np.asarray(Image.open(ren).convert("RGB"), dtype="float32"))["clay"]
        if c >= surface_qa.CLAY_SHARE:
            print("CLAY  object %r: its render %s has %.2f of the frame in lit surfaces with no texture (surface_qa "
                  "--stills): give it its material (Stage3D.surface, a scan, a real model)" % (name, os.path.relpath(ren, d), c))
    return probs, out


def physics_list(plan, shots):
    """(problems, entries): every physical process the film shows, with how it really behaves, its basis and shots."""
    ph = plan.get("physics") if isinstance(plan, dict) else None
    if ph is None:
        if isinstance(plan, dict) and str(plan.get("physics_note") or "").strip():
            return [], []
        return ["shot_plan.json lists no `physics`: for each physical process the film shows, write how it really "
                "behaves, its `basis` (a source passage or first principle) and its `shots`; or say why there is none "
                "in `physics_note`"], []
    ids = {s.get("id") for s in shots}
    probs = []
    for e in ph:
        name = e.get("phenomenon") or "?"
        miss = [k for k in ("phenomenon", "behaviour", "basis") if not str(e.get(k) or "").strip()]
        if miss:
            probs.append("physics %r: no %s" % (name, " / ".join(miss)))
        bad = [x for x in (e.get("shots") or []) if x not in ids]
        if not e.get("shots") or bad:
            probs.append("physics %r: %s" % (name, "names no shots" if not e.get("shots")
                                                 else "names shots not in the plan: " + ", ".join(map(str, bad))))
    if not ph:
        probs.append("`physics` is empty: list the processes, or replace it with `physics_note`")
    return probs, ph


def caption_share(layers):
    """The page's own captions' ink height as a share of the frame, read from their layers the way caption_size_qa
    reads the finished film (the median over the cues), or None when no layer has a caption. WHY: the Gemini 4
    explainer (2026-12-11) learned its 44 px captions were under film_qc's floor only at the finished film, and the
    fix cost a second full render; the layers already hold the captions at the film's own size here."""
    import numpy as np
    from PIL import Image
    import caption_size_qa as csq
    heights, h = [], None
    for _a, _b, _text, path in layers:
        alpha = np.asarray(Image.open(path).convert("RGBA"))[:, :, 3]
        h = min(alpha.shape)                        # the short side: what a phone shows across (caption_size_qa)
        v = csq.line_height(alpha, (0.0, 1.0))      # a layer holds only the caption: wherever the page puts it
        if v:
            heights.append(v)
    return float(np.median(heights)) / h if heights else None


def page_checks(d, page):
    """{name: findings text} of the page's fast layout checks that are not clean."""
    here = os.path.dirname(os.path.abspath(__file__))
    r = subprocess.run([sys.executable, os.path.join(here, "page_overlap_qa.py"), d, "--page", page],
                       capture_output=True, text=True)
    return {"overlaps": (r.stdout + r.stderr).strip()} if r.returncode != 0 else {}


def objects_only(d):
    """--objects: design/objects.jpg alone. Exit 0 written, 1 a listed object has no reference or render file."""
    sp = os.path.join(d, "shot_plan.json")
    if not os.path.isfile(sp):
        print("animatic --objects: needs shot_plan.json in %s" % d, file=sys.stderr)
        return 2
    os.makedirs(os.path.join(d, "design"), exist_ok=True)
    probs, sheet = object_sheet(d, json.load(open(sp, encoding="utf-8")))
    if sheet:
        print("[animatic] objects: %s (each reference beside the film's model; the keyframe reviewer gets it)"
              % os.path.relpath(sheet, d))
    for p in probs:
        print("OBJECTS  " + p)
    return 1 if probs else 0


def motion(d, page="film.html", fps=15.0, out=None, workers=4):
    """--motion: the page drawn at `fps`, with the film's sound: design/motion_preview.mp4. 0, or 2 with the reason said."""
    import shutil
    import time
    import film_frames
    import made_from
    import render_ledger
    import _filmpage as _fp
    tp = os.path.join(d, "timeline.json")
    if not (os.path.isfile(os.path.join(d, page)) and os.path.isfile(tp)):
        print("animatic --motion: needs %s and timeline.json in %s" % (page, d), file=sys.stderr)
        return 2
    tl, full = json.load(open(tp, encoding="utf-8")), _c.plan_fps(d)
    n = _fp.film_frames_count(d, fps)
    if not n:
        print("animatic --motion: timeline.json has no duration", file=sys.stderr)
        return 2
    n, folder = int(n), os.path.join(d, "work", "preview")
    out = os.path.join(d, out or os.path.join("design", "motion_preview.mp4"))
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    port, srv = _fp.serve(d)
    t0 = time.time()
    try:
        film_frames.draw(d, port, page, list(range(n)), fps, folder, workers, 90)
    except _fp.PageError as e:
        print("animatic --motion: %s" % e, file=sys.stderr)
        return 2
    finally:
        srv.shutdown()
    took = time.time() - t0
    with tempfile.TemporaryDirectory(prefix="animatic_") as td:
        mix = os.path.join(d, "audio", "mix.wav")
        sound = mix if os.path.isfile(mix) else _voice(d, tl.get("lines") or [], n / fps, os.path.join(td, "voice.wav"))
        cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", os.path.join(folder, "f_%05d.jpg")]
        cmd += ["-i", sound, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k"] if sound else []
        subprocess.run(cmd + ["-vf", _c.BT709_VF, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "21", "-t", "%.3f" % (n / fps),
                              "-movflags", "+faststart", out], check=True)
    render_ledger.log(d, render_ledger.ANIMATIC_TOOL, n, _fp.page_size(os.path.join(d, page)), "motion preview at %g fps" % fps, seconds=round(took, 1))
    made_from.note(d, os.path.relpath(out, d), {"timeline.json": made_from.stamp(tp)})
    print("[animatic] %s  %.1f s at %g fps, drawn in %.0f min; its frames stay in work/preview%s" % (
        os.path.relpath(out, d), n / fps, fps, took / 60, "" if sound else "  — NO SOUND (audio/mix.wav, audio/voice.wav or line clips)"))
    print("[animatic] at this pace the full render (%d frames at %g fps) takes about %.0f min" % (round(n / fps * full), full, took * full / fps / 60))
    return 0


def main(argv):
    if "--motion" in argv:
        rest = [a for a in argv if a != "--motion"]
        _c.refuse_unknown(rest, valued=("out", "fps", "page", "workers"), usage=_USAGE)
        vals = {k: _c.argflag(rest, k, None) for k in ("out", "fps", "page", "workers")}
        args = [a for a in rest if not a.startswith("--") and a not in vals.values()]
        if len(args) != 1 or not os.path.isdir(args[0]):
            print(_USAGE, file=sys.stderr)
            return 2
        return motion(os.path.abspath(args[0]), vals["page"] or "film.html", float(vals["fps"] or 15), vals["out"], int(vals["workers"] or 4))
    alone = {"--objects": objects_only, "--keyframes": keyframes}
    verb = next((a for a in argv if a in alone), None)
    if verb:
        args = [a for a in argv if a != verb]
        if len(args) != 1 or not os.path.isdir(args[0]):
            print(_USAGE, file=sys.stderr)
            return 2
        return alone[verb](os.path.abspath(args[0]))
    _c.refuse_unknown(argv, valued=("out", "fps", "width", "page"), usage=_USAGE)
    vals = {k: _c.argflag(argv, k, None) for k in ("out", "fps", "width", "page")}
    args = [a for a in argv if not a.startswith("--") and a not in vals.values()]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    sp, tp = os.path.join(d, "shot_plan.json"), os.path.join(d, "timeline.json")
    if not (os.path.isfile(sp) and os.path.isfile(tp)):
        print("animatic: needs shot_plan.json and timeline.json in %s" % d, file=sys.stderr)
        return 2
    plan = json.load(open(sp, encoding="utf-8"))
    shots = plan.get("shots") if isinstance(plan, dict) else plan
    tl = json.load(open(tp, encoding="utf-8"))
    lines = tl.get("lines") or []
    total = float(tl.get("duration") or max(float(s["end"]) for s in shots))
    fps = float(vals["fps"] or 12)
    out = os.path.join(d, vals["out"] or os.path.join("design", "animatic.mp4"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    para = treatment_lines(os.path.join(d, "design", "treatment.md"))
    bd = boards(d, shots)
    if vals["page"]:   # the page itself, moving, over a hero keyframe's still (an own board in design/boards still wins)
        kf = os.path.join(d, "design", "keyframes")
        bd = {k: (v if v and os.path.dirname(v) != kf else None) for k, v in bd.items()}
    if vals["page"] and not os.path.isfile(os.path.join(d, vals["page"])):
        print("animatic: no page at %s" % os.path.join(d, vals["page"]), file=sys.stderr)
        return 2
    fw, fh = film_shape(d, vals["page"], bd)
    W = int(vals["width"] or round(720 * fw / min(fw, fh))) // 2 * 2
    H = round(W * fh / fw) // 2 * 2
    S = min(W, H)                          # type is sized by the short side, whatever the shape
    rows = 2 if W > H else 4               # a line of the script takes more rows on a narrow frame
    SH = int(S * (0.08 + 0.045 * rows)) // 2 * 2          # the strip under the picture (even, for yuv420p)
    chunks = caption_chunks(lines)
    from PIL import ImageDraw
    cache = {}
    with tempfile.TemporaryDirectory(prefix="animatic_") as td:
        steps, touch, seen, cap_share, gone = {}, [], None, None, []
        if vals["page"]:
            import _filmpage as _fp
            try:
                steps, layers, touch, seen, gone = page_boards(d, vals["page"], shots, bd, td, total)
                chunks = layers or chunks          # the page's own captions, as the film draws them
                cap_share = caption_share(layers) if layers else None
            except _fp.PageError as e:
                print("animatic: %s" % e, file=sys.stderr)
                return 2
        n = int(round(total * fps))
        for f in range(n):
            t = f / fps
            shot = next((s for s in shots if float(s["start"]) <= t < float(s["end"])), shots[-1] if t >= float(shots[-1]["start"]) else shots[0])
            key = shot["id"]
            if steps.get(shot["id"]):
                a, b = float(shot["start"]), float(shot["end"])
                u = (t - a) / max(1e-6, b - a)
                k = 0 if u < 0.35 else (1 if u < 0.68 else 2)
                key = "%s#%d" % (shot["id"], k)
                if key not in cache:
                    cache[key] = _fit(steps[shot["id"]][k], W, H)
            elif key not in cache:
                cache[key] = _fit(bd[shot["id"]], W, H) if bd[shot["id"]] else _card(W, H, shot, para.get(shot["id"]))
            # the picture whole, untouched; the working labels and the spoken line in a strip BELOW it (a caption
            # over the picture hid the cards and characters at the bottom of the frame)
            from PIL import Image
            im = Image.new("RGB", (W, H + SH), (0, 0, 0))
            im.paste(cache[key], (0, 0))
            g = ImageDraw.Draw(im)
            ch = next((c for c in chunks if c[0] <= t < c[1]), None)
            if ch and bd[shot["id"]] and os.path.dirname(bd[shot["id"]]) == os.path.join(d, "design", "keyframes"):
                ch = None                   # a hero keyframe is a finished frame: it carries its own caption
            if ch and len(ch) > 3:          # the page's own caption, drawn by the page
                if ch[3] not in cache:
                    cache[ch[3]] = _fit(ch[3], W, H, "RGBA")
                im.paste(cache[ch[3]], (0, 0), cache[ch[3]])
            elif ch:                        # no page caption: the burned caption, at the film's home
                pic = cache[key].copy()
                draw_caption(pic, ch[2])
                im.paste(pic, (0, 0))
            tag = "%s  %05.2fs  %s" % (shot["id"], t, "HERO" if shot.get("hero") else "")
            g.text((int(W * 0.012), H + int(S * 0.014)), tag, fill=(255, 220, 120), font=_font(int(S * 0.03), True))
            ln = next((l for l in lines if float(l["start"]) <= t <= float(l["end"])), None)
            if ln:
                cap = wrap(ln["text"], _font(int(S * 0.036)), int(W * 0.97))[:rows]
                for i, c in enumerate(cap):
                    g.text((int(W * 0.012), H + int(S * 0.061) + i * int(S * 0.045)), c, fill=(255, 255, 255),
                           font=_font(int(S * 0.036)))
            im.save(os.path.join(td, "f_%05d.jpg" % f), quality=88)
        voice = _voice(d, lines, total, os.path.join(td, "voice.wav"))
        cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", os.path.join(td, "f_%05d.jpg")]
        if voice:
            cmd += ["-i", voice, "-shortest"]
        cmd += ["-vf", _c.BT709_VF, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-movflags", "+faststart", out]
        subprocess.run(cmd, check=True)
        blocked = home_blocked(steps, shots, chunks) if steps else []
        under = under_the_feed(chunks)
    import render_ledger
    caps = sum(len(v) for v in steps.values())
    render_ledger.log(d, render_ledger.ANIMATIC_TOOL, caps,
                      _fp.page_size(os.path.join(d, vals["page"])) if vals["page"] else (W, H),
                      "animatic: %d page capture(s) of %d shot(s), %d frames pasted at %g fps" % (caps, len(steps), n, fps),
                      composited=n)
    found = page_checks(d, vals["page"]) if vals["page"] else {}
    import caption_size_qa as _csq
    if cap_share is not None and cap_share < _csq.FLOOR:
        found["captions"] = ("the page's captions are %.1f %% of the frame high (ink), under film_qc's %.1f %% floor "
                             "(caption_size_qa: about a 54 px font at 1080p) - set the caption size now: found at the "
                             "finished film it costs a full re-render" % (cap_share * 100, _csq.FLOOR * 100))
    if under:
        import caption_spots as cs
        text, bb, (fw, fh) = under[0]
        found["feed"] = ("%d of %d captions sit where a vertical feed draws its own words and buttons, e.g. \"%s\" at "
                         "x %d-%d, y %d-%d of %dx%d: keep words inside x %d-%d, y %d-%d (caption_spots.FEED_SAFE)"
                         % ((len(under), len(chunks), text, bb[0], bb[2], bb[1], bb[3], fw, fh)
                            + tuple(cs.feed_safe(fw, fh)[i] for i in (0, 2, 1, 3))))
    if gone:
        found["missing pictures"] = "\n".join("%s: the page shows it and there is no such file" % p for p in gone)
    if touch:
        what = {"crosses": "cuts through", "inside": "is inside", "covers": "stands in front of the words of", "label-on": "sits on", "click-miss": "lands on bare ground of", "pointer-unchecked": "is drawn without", "penetrates": "is sunk into",
                "stacked": "is stacked on", "corners": "shows its square backing behind"}
        found["contacts"] = "\n".join("%s at %d%%: %s %s %s (st.mount puts a thing ON a surface; userData.contactOk for a deliberate touch)"
                                      % (sid, pct, c["a"], what.get(c["kind"], c["kind"]), c["b"]) for sid, pct, c in touch)
    obj_probs, obj_sheet = object_sheet(d, plan)
    ph_probs, ph = physics_list(plan, shots)
    import register_qa
    reg_probs, share, _per = register_qa.check(d, plan, shots, seen)
    import photo_print
    pasted = photo_print.check_page(d, vals["page"]) if vals["page"] else []     # a person cut out onto a made scene
    if pasted:
        found["photographs"] = "\n".join("%s %s: %s" % x for x in pasted)
    missing = [s["id"] for s in shots if not bd[s["id"]] and not steps.get(s["id"])]
    import made_from                     # the clock it was cut to: film_status says so when the voice has moved since
    made_from.note(d, os.path.relpath(out, d), {"timeline.json": made_from.stamp(tp)})
    print("[animatic] %s  %.1f s, %d shots (%d with a board, %d BOARD MISSING%s)%s" % (
        os.path.relpath(out, d), total, len(shots), len(shots) - len(missing), len(missing),
        (": " + ", ".join(missing)) if missing else "", "" if voice else "  — NO VOICE found (audio/voice.wav or line clips)"))
    for sid, pct, text in blocked:
        print("CAPTION HOME  %s at %d %%: the caption home is not clear ground (\"%s\") — reframe the shot,"
              " never move the caption" % (sid, pct, text))
    for name, text in found.items():
        print("%s\n%s" % (name.upper(), "\n".join("     " + l for l in text.splitlines()[-12:])))
    if obj_sheet:
        print("[animatic] objects: %s (each reference beside the film's model; show it with the keyframes)"
              % os.path.relpath(obj_sheet, d))
    for p in obj_probs:
        print("OBJECTS  " + p)
    for e in ph:
        print("[animatic] physics: %s (%s) — %s" % (e.get("phenomenon"), ", ".join(map(str, e.get("shots") or [])),
                                                    e.get("behaviour")))
    for p in ph_probs:
        print("PHYSICS  " + p)
    print("[animatic] register: %s, real pictures in %s of the film" % (
        plan.get("register"), "?" if share is None else "%d %%" % round(share * 100)))
    for p in reg_probs:
        print("REGISTER  " + p)
    if blocked or found or obj_probs or ph_probs or reg_probs:
        print("[animatic] FIX the blocking before showing it: %d caption-home problem(s)%s%s%s%s" % (
            len(blocked), "".join(", %s red" % n for n in found),
            ", %d object problem(s)" % len(obj_probs) if obj_probs else "",
            ", %d physics problem(s)" % len(ph_probs) if ph_probs else "",
            ", %d register problem(s)" % len(reg_probs) if reg_probs else ""))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
