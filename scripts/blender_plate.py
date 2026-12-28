#!/usr/bin/env python3
"""A beat's Blender plate: a 3D render a workshop shot draws under its own overlay.

    python3 scripts/blender_plate.py <out_dir> [--only ID] [--still F] [--yes]

Blender draws what 3D physicality is the content of — a real place or object, a material, a physical process, an
optical effect, a space to move through — and nothing else: words, captions, timing, data and layout stay in
Remotion (docs/superpowers/specs/2026-11-04-blender-plates-design.md, references/blender-plates.md). A plate is
`media/blender/<id>/`: plate.webm (VP9 with alpha), anchors.json, boxes.json, camera.json, plate.json.
"""
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MIN_BLENDER = (5, 0)            # 5.0 renamed EEVEE's engine id to BLENDER_EEVEE and dropped scene.node_tree
_APP_PATHS = ("/Applications/Blender.app/Contents/MacOS/Blender",)


class PlateError(Exception):
    pass


def _runnable(p):
    return bool(p) and os.path.isfile(p) and os.access(p, os.X_OK)


def blender_bin(meta=None):
    """The Blender binary: meta.blender, then $TTV_BLENDER, then the macOS app, then `blender` on PATH; None if none."""
    for p in ((meta or {}).get("blender"), os.environ.get("TTV_BLENDER"), *_APP_PATHS):
        if _runnable(p):
            return p
    return shutil.which("blender")


_VERSION_LINES = {}


def _version_line(binary):
    """`blender --version`'s first line, once per binary per process (keyed by its file's mtime and size, so an
    upgraded Blender is asked again): validate spawned it nine times for a three-plate film, ~0.7 s each."""
    try:
        st = os.stat(os.path.realpath(binary))
        key = (os.path.realpath(binary), st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key in _VERSION_LINES:
        return _VERSION_LINES[key]
    r = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=60)
    line = (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else ""
    if key is not None and line:
        _VERSION_LINES[key] = line
    return line


def blender_version(binary):
    """(major, minor, patch, is_release_candidate) from `blender --version`."""
    line = _version_line(binary)
    m = re.search(r"Blender\s+(\d+)\.(\d+)(?:\.(\d+))?", line)
    if not m:
        raise PlateError("%s --version printed no version line (%r)" % (binary, line[:80]))
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), "release candidate" in line.lower()


def require_blender(meta=None):
    """The binary to run, or PlateError saying why there is none. A release candidate runs, with a WARN."""
    b = blender_bin(meta)
    if not b:
        raise PlateError("Blender not found — install Blender >= %d.%d (blender.org) or set TTV_BLENDER / "
                         "meta.blender to its binary" % MIN_BLENDER)
    v = blender_version(b)
    if v[:2] < MIN_BLENDER:
        raise PlateError("Blender %d.%d.%d at %s is older than %d.%d" % (v[0], v[1], v[2], b, *MIN_BLENDER))
    if v[3]:
        print("[blender_plate] WARN Blender %d.%d.%d is a release candidate — pin a release for delivery" % v[:3])
    return b


# ── the board contract: slide.blender ─────────────────────────────────────────────────────────────────────────
import hashlib  # noqa: E402
import json  # noqa: E402

# What a built plate CONTAINS. Raise it whenever the build writes something new a reader depends on: a plate made by an
# older build is then stale, not "fresh" without it (format 2 kept the ID pass, which plate_qa now reads).
PLATE_FORMAT = 3
BLENDER_WHY = ("real-world", "material", "physics", "optics", "space", "device")
MODES = ("rgba", "env")
ENGINES = ("eevee", "cycles")
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT_DIR = os.path.join(SKILL_ROOT, "blender")
KIT_SCENES = os.path.join(KIT_DIR, "kit", "scenes")
SCREEN_PX = (256, 8192)        # a device's screen picture: wide enough to be read, small enough to render
SCREEN_MAG = 1.25              # the lens may draw a screen pixel across this many frame pixels (media_res_qa's bound)


KIT_SCENE_MODELS = {"laptop_screen": "macbook-air-13"}     # the deviceSpec model each kit device scene builds


def _device_model_ids():
    try:
        spec = json.load(open(os.path.join(SKILL_ROOT, "remotion", "src", "runtime", "deviceSpec.json"),
                              encoding="utf-8"))
        return sorted(spec.get("models") or {}, key=len, reverse=True)
    except (OSError, ValueError):
        return []


KIT_MODEL_IMPORT = re.compile(r"from\s+blender\.kit\s+import\s+[^\n]*\bmacbook\b|import\s+blender\.kit\.macbook")


def _drawn_by(scene, out_dir):
    """Which MODEL draws a plate's device: the kit's MacBook (a kit scene, or a film scene that builds
    blender.kit.macbook) or the scene's own."""
    if scene.startswith("kit:"):
        return "kit:macbook" if scene[4:] in KIT_SCENE_MODELS else scene
    if out_dir:
        try:
            if KIT_MODEL_IMPORT.search(open(os.path.join(out_dir, scene), encoding="utf-8").read()):
                return "kit:macbook"
        except OSError:
            pass
    return scene


def device_model_lints(board, out_dir=None):
    """A device the film shows in two plates is drawn by ONE model. The WorkBuddy film's beat 4 kept the film's own
    slab laptop (blender/laptop.py) after beat 6 moved to the kit's MacBook — the user: 20秒左右的笔记本还是很糙.
    The model a plate depicts: its kit scene's, else a deviceSpec model id its shot's fidelity record names."""
    ids = _device_model_ids()
    fid = {e.get("id"): json.dumps((e.get("fidelity") or {}).get("subject") or "")
           for e in ((board.get("meta") or {}).get("build_list") or []) if isinstance(e, dict)}
    seen = {}
    for i, sl in enumerate(board.get("slides") or []):
        b = sl.get("blender")
        if not isinstance(b, dict) or not isinstance(b.get("scene"), str):
            continue
        scene = b["scene"]
        model = KIT_SCENE_MODELS.get(scene[4:]) if scene.startswith("kit:") else None
        if model is None:
            model = next((m for m in ids if m in fid.get(sl.get("shot"), "")), None)
        if model:
            seen.setdefault(model, {}).setdefault(_drawn_by(scene, out_dir), []).append(sl.get("index", i + 1))
    out = []
    for model, scenes in sorted(seen.items()):
        if len(scenes) > 1:
            kit = ["kit:laptop_screen or a scene built from blender.kit.macbook"] if "kit:macbook" in scenes else []
            out.append("one device, two models: %s is drawn by %s — draw it with one model%s" % (
                model, "; ".join("%s (beat %s)" % (sc, ", ".join(str(x) for x in bs)) for sc, bs in scenes.items()),
                " (the kit's: %s)" % kit[0] if kit else ""))
    return out


def kit_scenes():
    return sorted(f[:-3] for f in os.listdir(KIT_SCENES) if f.endswith(".py") and not f.startswith("_")) \
        if os.path.isdir(KIT_SCENES) else []


def scene_path(out_dir, scene):
    """The scene script a spec names: `kit:<name>` is the kit's own (blender/kit/scenes/<name>.py), anything else a
    file under the film's blender/."""
    if isinstance(scene, str) and scene.startswith("kit:"):
        return os.path.join(KIT_SCENES, scene[4:] + ".py")
    return os.path.join(out_dir, scene)


def _inside(root, rel):
    p = os.path.realpath(os.path.join(root, rel))
    return p if p.startswith(os.path.realpath(root) + os.sep) else None


def _strings(v):
    return isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v)


def spec_of(slide, out_dir):
    """The beat's normalised Blender spec, or None when it has none; PlateError listing EVERY problem."""
    b = slide.get("blender")
    if b is None:
        return None
    if not isinstance(b, dict):
        raise PlateError("blender: must be an object {id, scene, why, ...}")
    import workshop as _ws
    bad = []
    pid = b.get("id")
    if not isinstance(pid, str) or not _ID.match(pid):
        bad.append("id %r: lower-case letters, digits and - (up to 40)" % (pid,))
    scene = b.get("scene")
    if isinstance(scene, str) and scene.startswith("kit:"):
        if scene[4:] not in kit_scenes():
            bad.append("kit scene %r: the kit has %s" % (scene, ", ".join("kit:" + n for n in kit_scenes()) or "none"))
    else:
        sp = _inside(os.path.join(out_dir, "blender"), os.path.relpath(os.path.join(out_dir, scene), os.path.join(out_dir, "blender"))) \
            if isinstance(scene, str) and scene.endswith(".py") else None
        if not sp or not os.path.isfile(sp):
            bad.append("scene %r: a .py file under <out_dir>/blender/ that exists, or a kit scene (%s)"
                       % (scene, ", ".join("kit:" + n for n in kit_scenes())))
    if b.get("why") not in BLENDER_WHY:
        bad.append("why %r: one of %s — what 3D physicality IS this beat's content?" % (b.get("why"), ", ".join(BLENDER_WHY)))
    mode, engine = b.get("mode", "rgba"), b.get("engine", "eevee")
    if mode not in MODES:
        bad.append("mode %r: one of %s" % (mode, ", ".join(MODES)))
    if engine not in ENGINES:
        bad.append("engine %r: one of %s" % (engine, ", ".join(ENGINES)))
    lists = {}
    for k in ("cues", "anchors", "objects", "assets"):
        v = b.get(k, [])
        if not _strings(v) and v != []:
            bad.append("%s: a list of non-empty strings" % k)
        lists[k] = list(v) if isinstance(v, list) else []
    for a in lists["assets"] if _strings(lists["assets"]) else []:
        p = _inside(out_dir, a)
        side = (p or "") + ".json"
        if not p or not os.path.isfile(p):
            bad.append("asset %r: a file inside the film" % a)
            continue
        try:
            meta = json.load(open(side, encoding="utf-8"))
        except (OSError, ValueError):
            meta = None
        if not isinstance(meta, dict) or not meta.get("license") or not meta.get("source"):
            bad.append("asset %r has no licence sidecar (%s with license + source)" % (a, os.path.basename(side)))
    if slide.get("shot") not in _ws.shot_names(out_dir):
        bad.append("shot %r: a Blender plate is drawn by a workshop shot (the film's own overlay code)" % slide.get("shot"))
    screen = _screen_of(b, out_dir, bad)
    params = b.get("params", {})
    if not isinstance(params, dict):
        bad.append("params %r: an object (the kit scene's settings)" % (params,))
        params = {}
    if bad:
        raise PlateError("blender (beat %s): %s" % (slide.get("index", "?"), "; ".join(bad)))
    out = {"id": pid, "scene": scene, "why": b["why"], "mode": mode, "engine": engine, **lists}
    if screen is not None:
        out["screen"] = screen
    if screen is not None or b.get("params") is not None:
        out["params"] = params
    return out


def _screen_of(b, out_dir, bad):
    """slide.blender.screen {shot, props, px}: the picture a device's screen plays — the beat's own interface, drawn
    by a shot (the film's workshop or the library) at the screen's pixels. `why: device` needs one."""
    sc = b.get("screen")
    if sc is None:
        if b.get("why") == "device":
            bad.append("why 'device' needs a screen {shot, props, px}: the interface the device shows, drawn by a shot")
        return None
    if not isinstance(sc, dict):
        bad.append("screen %r: an object {shot, props, px}" % (sc,))
        return None
    import workshop as _ws
    shot = sc.get("shot")
    known = set(_ws.shot_names(out_dir)) | _library_shots()
    if not isinstance(shot, str) or shot not in known:
        bad.append("screen.shot %r: a workshop shot of this film or a library register" % (shot,))
    props = sc.get("props", {})
    if not isinstance(props, dict):
        bad.append("screen.props %r: an object (the shot's props)" % (props,))
        props = {}
    px = sc.get("px")
    lo, hi = SCREEN_PX
    if not (isinstance(px, list) and len(px) == 2 and all(isinstance(v, int) and lo <= v <= hi for v in px)):
        bad.append("screen.px %r: [width, height] in whole pixels, each %d-%d (the device's own, e.g. a MacBook Air "
                   "13's 2560 x 1664)" % (px, lo, hi))
        px = None
    return {"shot": shot, "props": props, "px": px}


def _library_shots():
    try:
        import render_remotion as _rr
        return set(_rr._remotion_shot_ids())
    except Exception:                       # noqa: BLE001 - no library list: only the film's own shots are known
        return set()


def cue_times(out_dir, index, phrases):
    """{phrase: seconds into the beat} from audio/NN.words.json — every phrase must be SPOKEN; none is guessed."""
    if not phrases:
        return {}
    import cues as _cues
    path = os.path.join(out_dir, "audio", "%02d.words.json" % index)
    try:
        words = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        raise PlateError("beat %d has cues %s but no word times (%s) — voice it first (tts.py)" % (index, phrases, path)) from None
    words = words.get("words", words) if isinstance(words, dict) else words
    out, start = {}, 0
    for ph in phrases:
        i = _cues._find(words, ph, start)
        if i < 0:
            i = _cues._find(words, ph, 0)
        if i < 0:
            raise PlateError("cue %r is not spoken in beat %d" % (ph, index))
        out[ph] = round(float(words[i].get("t", 0.0)), 3)
        start = i + 1
    return out


def plate_dir(out_dir, plate_id):
    return os.path.join(out_dir, "media", "blender", plate_id)


def _file_sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _code_sha(p):
    """A .py file's CODE, not its text: comments, docstrings and layout do not change a plate, so editing them must
    not rebuild every plate (a kit docstring edit staled both acceptance plates, 2026-11-04 — 38 GPU minutes).
    A file that does not parse is hashed as bytes (it fails in Blender, loudly, anyway)."""
    import ast
    try:
        tree = ast.parse(open(p, encoding="utf-8").read())
    except (SyntaxError, UnicodeDecodeError, ValueError):
        return _file_sha(p)
    return _tree_sha(tree)


def _tree_sha(tree):
    import ast
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) \
                and isinstance(getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, str):
            node.body = body[1:] or [ast.Pass()]
    return hashlib.sha256(ast.dump(tree, include_attributes=False).encode("utf-8")).hexdigest()


def kit_files():
    """Every Blender-side file a plate is drawn by (blender/**/*.py, and the studio's HDRI), relative to the skill,
    sorted."""
    out = []
    for d, _n, fs in os.walk(KIT_DIR):
        out += [os.path.relpath(os.path.join(d, f), SKILL_ROOT) for f in fs if f.endswith((".py", ".hdr"))]
    return sorted(out)


def screen_code(out_dir, screen):
    """The code a device's screen picture is drawn by: the library code it reaches (remotion_segments.library_code, so
    an edit to a register the screen never draws keeps the plate), the workshop files its shot is built from, and the
    files its props name — remotion_segments keys a beat the same way. NOT the whole workshop: the plate build writes
    workshop/assets/plates.ts, and a key over that file staled the screen it had just rendered."""
    import remotion_segments as _rs
    scene = [{"shot": screen["shot"], "props": screen["props"]}]
    parts = [_rs.library_code(out_dir, scene), _rs.beat_code_hash(out_dir, scene),
             _rs.referenced_files(screen["props"], out_dir)]
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def screen_command(out_dir, spec, frames, dest):
    """(cmd, subprocess kwargs, props) that render the screen's shot to PNGs in `dest`, at its pixels, on the beat's
    clock (holdFrames = the plate's frames)."""
    import workshop as _ws
    import remotion_segments as _rs
    sc = spec["screen"]
    _comp, payload, _dur = _ws.still_plan(out_dir, sc["shot"], dict(sc["props"]))
    props = dict(payload, holdFrames=int(frames))
    pf = dest.rstrip(os.sep) + ".props.json"
    cmd = ["npx", "remotion", "render", "src/index.ts", sc["shot"], dest, "--sequence", "--image-format=png",
           "--width=%d" % sc["px"][0], "--height=%d" % sc["px"][1], "--gl=" + _rs.default_gl(), "--log=error",
           "--props=" + pf, "--public-dir=" + os.path.abspath(out_dir)]
    kw = dict(_ws.run_kwargs(out_dir), cwd=os.path.join(SKILL_ROOT, "remotion"))
    return cmd, kw, props


def _screen_key(spec, frames, code):
    return hashlib.sha256(json.dumps([spec["screen"], int(frames), code], sort_keys=True,
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def _screen_ready(out_dir, spec, frames, pd):
    """The plate's screen pictures for these inputs, rendered once: `<plate>/screen/` with the key it was drawn for."""
    dest = os.path.join(pd, "screen")
    key = _screen_key(spec, frames, screen_code(out_dir, spec["screen"]))
    rec = os.path.join(pd, "screen.json")
    try:
        same = json.load(open(rec, encoding="utf-8")).get("key") == key and \
            len([f for f in os.listdir(dest) if f.endswith(".png")]) == frames
    except (OSError, ValueError):
        same = False
    if not same:
        os.makedirs(pd, exist_ok=True)
        render_screen(out_dir, spec, frames, dest)
        with open(rec, "w", encoding="utf-8") as fh:
            json.dump({"key": key, "shot": spec["screen"]["shot"], "px": spec["screen"]["px"], "frames": frames}, fh)
    return dest


def render_screen(out_dir, spec, frames, dest):
    """The screen's pictures, one per beat frame, in `dest` (rendered whole into a scratch folder, then moved in). The
    scratch folder's name has no extension: Remotion refuses `--sequence screen.part` as a file."""
    part = dest + "_part"
    cmd, kw, props = screen_command(out_dir, spec, frames, part)
    pf = part + ".props.json"
    shutil.rmtree(part, ignore_errors=True)
    with open(pf, "w", encoding="utf-8") as fh:
        json.dump(props, fh, ensure_ascii=False)
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    got = len([f for f in os.listdir(part) if f.endswith(".png")]) if os.path.isdir(part) else 0
    if r.returncode != 0 or got != frames:
        raise PlateError("the screen of plate %r (%s) did not render: %d of %d picture(s); %s" % (
            spec["id"], spec["screen"]["shot"], got, frames, (r.stderr or r.stdout or "").strip()[-600:]))
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(part, dest)
    os.remove(pf)


def scene_imports(scene_path, bdir):
    """The film's own blender/*.py modules a scene reaches by import, transitively, sorted (the scene itself not
    included). A module that does not parse imports nothing we can read — it is hashed, and fails in Blender anyway."""
    import ast
    seen, todo = set(), [scene_path]
    while todo:
        p = todo.pop()
        try:
            tree = ast.parse(open(p, encoding="utf-8").read())
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
            continue
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names.add(node.module.split(".")[0])
        for n in sorted(names):
            q = os.path.join(bdir, n + ".py")
            if os.path.isfile(q) and os.path.realpath(q) != os.path.realpath(scene_path) and q not in seen:
                seen.add(q)
                todo.append(q)
    return sorted(seen)


def plate_key(spec, out_dir, frames, fps, w, h, cue_t, blender_version, folder_wide=False, screen_sig=None):
    """What a plate is a function of: its scene, the kit, its assets, the cue times it uses, its frame and engine.
    `screen_sig` stands in for the screen's code hash (screen_rekey asks: is the screen code the ONLY thing changed?)."""
    h_ = hashlib.sha256()
    def put(*parts):
        for p in parts:
            h_.update(str(p).encode("utf-8"))
            h_.update(b"\0")
    put("scene", spec["scene"], _code_sha(scene_path(out_dir, spec["scene"])))
    if spec.get("screen"):
        put("screen", json.dumps(spec["screen"], sort_keys=True, ensure_ascii=False),
            screen_sig if screen_sig is not None else screen_code(out_dir, spec["screen"]))
    if spec.get("params"):
        put("params", json.dumps(spec["params"], sort_keys=True, ensure_ascii=False))
    # a scene may import helpers beside it (two plates sharing one satellite): the helpers IT imports, transitively —
    # not every .py under blender/ (the ANC film: one edit to explode.py rebuilt all three plates, ~11 min, twice)
    bdir = os.path.join(out_dir, "blender")
    if spec["scene"].startswith("kit:"):
        helpers = []                                      # a kit scene's imports are the kit: keyed below
    elif folder_wide:                                     # the key as it was before 2026-11-05 (key_matches reads it)
        helpers = [os.path.join(d, f) for d, _n, fs in sorted(os.walk(bdir)) for f in sorted(fs) if f.endswith(".py")]
    else:
        helpers = scene_imports(scene_path(out_dir, spec["scene"]), bdir)
    for p in helpers:
        put("scene-dir", os.path.relpath(p, bdir), _code_sha(p))
    for rel in kit_files():
        p = os.path.join(SKILL_ROOT, rel)
        put("kit", rel, _code_sha(p) if rel.endswith(".py") else _file_sha(p))
    for a in spec["assets"]:
        put("asset", a, _file_sha(os.path.join(out_dir, a)))
    for k in sorted(cue_t):
        put("cue", k, "%.3f" % cue_t[k])
    put("frame", frames, fps, w, h, spec["engine"], spec["mode"], "|".join(spec["anchors"]), "|".join(spec["objects"]))
    put("blender", blender_version)
    put("format", PLATE_FORMAT)
    return h_.hexdigest()


def key_matches(stored, spec, out_dir, frames, fps, w, h, cue_t, blender_version, suffix=""):
    """Is a stored key the key of these inputs? Either today's (the scene and what it imports) or the folder-wide key a
    plate built before 2026-11-05 carries — the same plate, so it is not rebuilt for a change in what keys cover."""
    a = (spec, out_dir, frames, fps, w, h, cue_t, blender_version)
    return stored in (plate_key(*a) + suffix, plate_key(*a, folder_wide=True) + suffix)


# THE SCREEN'S RENDER NOISE. The screen render is not bit-deterministic: two renders of the same code differ on ~25 of
# 227 frames by ~26 anti-aliased edge pixels of a 2560x1664 texture (WorkBuddy plan-3d, measured 2026-11-12, both
# between two renders of one tree and between the build and today's code). A re-key accepts pictures within this bound
# of the ones the plate was textured with: the plate draws its screen below the texture's own pixels (SCREEN_MAG), so 64
# texture pixels cannot become a visible change, while any real change to the interface — a glyph, an icon, a moved
# row — moves hundreds.
SCREEN_NOISE_PX = 64


def screen_difference(a_dir, b_dir):
    """(frames that differ, the most pixels any frame differs by) between two folders of screen pictures — None when
    their frames do not pair up."""
    import numpy as np
    from PIL import Image
    fa = sorted(x for x in os.listdir(a_dir) if x.endswith(".png"))
    if not fa or fa != sorted(x for x in os.listdir(b_dir) if x.endswith(".png")):
        return None
    n = worst = 0
    for f in fa:
        if _file_sha(os.path.join(a_dir, f)) == _file_sha(os.path.join(b_dir, f)):
            continue
        a = np.asarray(Image.open(os.path.join(a_dir, f)).convert("RGBA"))
        b = np.asarray(Image.open(os.path.join(b_dir, f)).convert("RGBA"))
        if a.shape != b.shape:
            return None
        px = int((a != b).any(-1).sum())
        if px:
            n, worst = n + 1, max(worst, px)
    return n, worst


def only_screen_code_changed(built, spec, out_dir, frames, fps, w, h, cue_t, blender_version):
    """Is the screen's CODE the only input of this built plate that changed? The screen code is the whole Remotion
    library (remotion_segments.code_hash), so any runtime edit changes it — and a plate costs an hour of Blender
    (WorkBuddy plan-3d, 2026-11-12: 83 min, staled by a runtime line that cannot change its screen's pixels)."""
    sig = (built or {}).get("screen_code")
    if not spec.get("screen") or not sig or built.get("preview") or built.get("layout"):
        return False
    return built.get("key") == plate_key(spec, out_dir, frames, fps, w, h, cue_t, blender_version, screen_sig=sig) \
        and sig != screen_code(out_dir, spec["screen"])


def screen_rekey(out_dir, spec, frames, fps, w, h, cue_t, blender_version):
    """When only the screen's code changed: render the screen's pictures under the code as it is now and, if they match
    the ones the plate was textured with (within SCREEN_NOISE_PX a frame), the plate IS the plate of these inputs —
    re-key it, no Blender. Otherwise False, and the plate is rebuilt as before. (re-keyed?, note)."""
    pd = plate_dir(out_dir, spec["id"])
    pj, have = os.path.join(pd, "plate.json"), os.path.join(pd, "screen")
    try:
        built = json.load(open(pj, encoding="utf-8"))
    except (OSError, ValueError):
        return False, ""
    if not os.path.isdir(have) or not only_screen_code_changed(built, spec, out_dir, frames, fps, w, h, cue_t,
                                                              blender_version):
        return False, ""
    check = os.path.join(pd, "screen_check")
    render_screen(out_dir, spec, frames, check)
    try:
        d = screen_difference(have, check)
    finally:
        shutil.rmtree(check, ignore_errors=True)
    if d is None or d[1] > SCREEN_NOISE_PX:
        return False, ("the screen's pictures changed (%s) — rebuilding" % (
            "frames do not pair up" if d is None else "%d frame(s), up to %d px" % d))
    sc = screen_code(out_dir, spec["screen"])
    with open(os.path.join(pd, "screen.json"), "w", encoding="utf-8") as fh:     # these pictures ARE today's
        json.dump({"key": _screen_key(spec, frames, sc), "shot": spec["screen"]["shot"], "px": spec["screen"]["px"],
                   "frames": frames}, fh)
    built.update(key=plate_key(spec, out_dir, frames, fps, w, h, cue_t, blender_version), screen_code=sc,
                 rekeyed=built.get("rekeyed", 0) + 1)
    with open(pj, "w", encoding="utf-8") as fh:
        json.dump(built, fh, ensure_ascii=False, indent=1)
    return True, "%d frame(s) differ by up to %d px of render noise (bound %d)" % (d[0], d[1], SCREEN_NOISE_PX)


# A STALE KEY IS NOT ALWAYS A CHANGED PICTURE. The key covers the whole kit and the runner, so any kit edit stales every
# plate in every film — ANC's three earbud plates (scenes that import no kit module) went stale for a MacBook's screen
# code (2026-11-12). `--verify` asks the pictures instead: three stills under the code as it is now, against the
# delivered plate's own frames (decoded), within the encoder's noise. Measured on those plates: mean 0.14-0.30 grey
# levels, p99 2, so a real change — a light, a material, a moved camera — is far outside these bounds.
VERIFY_MEAN, VERIFY_P99, VERIFY_HOT, VERIFY_HOT_SHARE = 1.0, 8.0, 24.0, 0.0005


def _plate_frame(pd, n, dest):
    """Frame n (1-based) of a built plate, decoded with its alpha, to `dest` (PNG)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-c:v", "libvpx-vp9", "-i", os.path.join(pd, "plate.webm"),
                        "-vf", "select=eq(n\\,%d)" % (n - 1), "-frames:v", "1", "-pix_fmt", "rgba", dest],
                       capture_output=True, text=True)
    return r.returncode == 0 and os.path.exists(dest)


def picture_difference(a_png, b_png):
    """{mean, p99, hot} of the premultiplied difference of two RGBA pictures (grey levels), or None if they differ in size."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(a_png).convert("RGBA")).astype(np.float64)
    b = np.asarray(Image.open(b_png).convert("RGBA")).astype(np.float64)
    if a.shape != b.shape:
        return None
    d = np.abs(a[..., :3] * a[..., 3:4] / 255 - b[..., :3] * b[..., 3:4] / 255).max(-1)
    d = np.maximum(d, np.abs(a[..., 3] - b[..., 3]))
    return {"mean": round(float(d.mean()), 3), "p99": round(float(np.percentile(d, 99)), 2),
            "hot": round(float((d > VERIFY_HOT).mean()), 6)}


def verify_rekey(out_dir, pid):
    """(re-keyed?, [per-frame differences], note) for one stale plate: three stills under today's code against its
    delivered frames. Re-keys only when every still is within the encoder's noise, recording the evidence."""
    board = json.load(open(os.path.join(out_dir, "storyboard.json"), encoding="utf-8"))
    i = next((i for i, _s, spec in _plates_on(board, out_dir) if spec["id"] == pid), None)
    if i is None:
        raise PlateError("no plate %r on this board" % pid)
    st = plate_state(out_dir, board, i)
    if st == "fresh":
        return False, [], "fresh — nothing to verify"
    if st not in ("stale", "screen-stale"):
        return False, [], "%s — only a built, full plate is verified" % st
    pd = plate_dir(out_dir, pid)
    built = json.load(open(os.path.join(pd, "plate.json"), encoding="utf-8"))
    ka = _key_args(out_dir, board, i)
    if int(built.get("frames") or 0) != ka["frames"] or built.get("cues", {}) != ka["cue_t"]:
        return False, [], "its frame count or cue times changed — the motion is different; rebuild it"
    n = ka["frames"]
    diffs = []
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        for f in sorted({max(1, n // 4), max(1, n // 2), max(1, (3 * n) // 4)}):
            rep = build(out_dir, only=pid, still=f)
            still = rep[0]["path"]
            ref = os.path.join(tmp, "ref_%04d.png" % f)
            if not _plate_frame(pd, f, ref):
                return False, diffs, "could not decode frame %d of the built plate" % f
            d = picture_difference(still, ref)
            diffs.append(dict(d or {}, frame=f))
            if d is None or d["mean"] > VERIFY_MEAN or d["p99"] > VERIFY_P99 or d["hot"] > VERIFY_HOT_SHARE:
                return False, diffs, "frame %d differs (%s) — the picture changed; rebuild it" % (f, d)
    built.update(key=plate_key(**ka), verified=diffs, verified_note="re-keyed by --verify: three stills under the "
                 "current code match the delivered frames within encode noise")
    if ka["spec"].get("screen"):
        built["screen_code"] = screen_code(out_dir, ka["spec"]["screen"])
    with open(os.path.join(pd, "plate.json"), "w", encoding="utf-8") as fh:
        json.dump(built, fh, ensure_ascii=False, indent=1)
    return True, diffs, "re-keyed — three stills match the delivered frames within encode noise"


_FILM_PROPS = {}


def _frame_facts(out_dir, board, i):
    """(frames, fps, w, h) of slide i as the Film renders it: its scene's durF and the film's frame."""
    import render_remotion as rr
    # the Film's props, once per board per process: validate asked once per plate (~1.1 s each)
    bkey = (os.path.abspath(out_dir), hashlib.sha256(json.dumps(board, sort_keys=True, default=str).encode()).hexdigest())
    if bkey not in _FILM_PROPS:
        _FILM_PROPS[bkey] = rr.film_props(out_dir, board)
    props, slides = _FILM_PROPS[bkey]
    k = next(n for n, s in enumerate(slides) if s is board["slides"][i] or s.get("index") == board["slides"][i].get("index"))
    from _caption_band import aspect_table
    w, h = aspect_table().get(str((board.get("meta") or {}).get("aspect") or "16:9"), (1920, 1080))
    return int(props["scenes"][k]["durF"]), int(props.get("fps", 30)), int(w), int(h)


def _blender_version_str(meta, binary=None):
    v = blender_version(binary or require_blender(meta))
    return "%d.%d.%d%s" % (v[0], v[1], v[2], "-rc" if v[3] else "")


def current_key(out_dir, board, i):
    slide = board["slides"][i]
    spec = spec_of(slide, out_dir)
    frames, fps, w, h = _frame_facts(out_dir, board, i)
    cue_t = cue_times(out_dir, slide.get("index", i + 1), spec["cues"])
    return plate_key(spec, out_dir, frames, fps, w, h, cue_t, _blender_version_str(board.get("meta")))


def _key_args(out_dir, board, i):
    slide = board["slides"][i]
    spec = spec_of(slide, out_dir)
    frames, fps, w, h = _frame_facts(out_dir, board, i)
    cue_t = cue_times(out_dir, slide.get("index", i + 1), spec["cues"])
    return dict(spec=spec, out_dir=out_dir, frames=frames, fps=fps, w=w, h=h, cue_t=cue_t,
                blender_version=_blender_version_str(board.get("meta")))


def plate_state(out_dir, board, i):
    """'missing' | 'stale' | 'screen-stale' | 'fresh' | 'preview' | 'layout': is slide i's built plate the one its board,
    scene and voice ask for now? 'screen-stale': only the screen's code changed (build re-keys it if its pictures match)."""
    spec = spec_of(board["slides"][i], out_dir)
    pj = os.path.join(plate_dir(out_dir, spec["id"]), "plate.json")
    try:
        built = json.load(open(pj, encoding="utf-8"))
    except (OSError, ValueError):
        return "missing"
    if built.get("preview"):
        return "preview"
    if built.get("layout"):
        return "layout"
    ka = _key_args(out_dir, board, i)
    if key_matches(built.get("key"), **ka):
        return "fresh"
    return "screen-stale" if only_screen_code_changed(built, **ka) else "stale"


_IMAGE_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".exr", ".hdr", ".webp")
EDGE_DIFF = 40          # mean |difference| (0-255) between an edge column and its neighbour that reads as a line
EDGE_FLAT = 6.0         # ...when the edge column itself is nearly one colour (a border, not the picture)


def asset_warnings(spec, out_dir):
    """Defects a real asset carries that no gate sees on the plate: an equirectangular map (2:1) whose first or last
    column is a flat band unlike its neighbour draws a bright or dark MERIDIAN where the map wraps round a sphere.
    NASA's 24k Blue Marble on Commons has a white last column (measured 2026-11-04) — fix a copy, record it in the
    copy's sidecar (derived_from + change), and point the scene at the copy."""
    from PIL import Image, ImageStat
    Image.MAX_IMAGE_PIXELS = None
    out = []
    for a in spec.get("assets") or []:
        p = os.path.join(out_dir, a)
        if not a.lower().endswith(_IMAGE_EXT) or not os.path.isfile(p):
            continue
        try:
            with Image.open(p) as im:
                w, h = im.size
                if not (1.9 <= w / max(1, h) <= 2.1) or w < 8:
                    continue
                im = im.convert("L")
                for edge, nb in ((0, 1), (w - 1, w - 2)):
                    col = im.crop((edge, 0, edge + 1, h))
                    nxt = im.crop((nb, 0, nb + 1, h))
                    from PIL import ImageChops
                    diff = ImageStat.Stat(ImageChops.difference(col, nxt)).mean[0]
                    if diff >= EDGE_DIFF and ImageStat.Stat(col).stddev[0] <= EDGE_FLAT:
                        out.append("blender: asset %s — column %d is a flat band unlike its neighbour (mean diff %.0f): "
                                   "wrapped round a sphere it draws a line along a meridian; fix a copy (copy the "
                                   "neighbouring column over it) and record the change in that copy's sidecar" % (a, edge, diff))
        except OSError as e:
            out.append("blender: asset %s could not be read as an image (%s)" % (a, e))
    return out


def validate_blender(board, out_dir):
    """(errors, warns) for every beat carrying slide.blender: a valid spec, unique ids, a plate built and fresh."""
    errors, warns, seen = [], [], {}
    for i, slide in enumerate(board.get("slides") or []):
        if "blender" not in slide:
            continue
        try:
            spec = spec_of(slide, out_dir)
            if spec["id"] in seen:
                errors.append("blender: plate id %r is used twice (beats %s and %s)" % (spec["id"], seen[spec["id"]], slide.get("index")))
                continue
            seen[spec["id"]] = slide.get("index")
            st = plate_state(out_dir, board, i)
        except PlateError as e:
            errors.append(str(e))
            continue
        warns.extend(asset_warnings(spec, out_dir))
        if st == "missing":
            errors.append("blender (beat %s): plate %r is not built — run scripts/blender_plate.py %s" % (slide.get("index"), spec["id"], out_dir))
        elif st == "preview":
            errors.append("blender (beat %s): plate %r is a PREVIEW (half size, %d samples) — build it full before delivery: "
                          "scripts/blender_plate.py %s --only %s" % (slide.get("index"), spec["id"], PREVIEW_SAMPLES, out_dir, spec["id"]))
        elif st == "layout":
            errors.append("blender (beat %s): plate %r is a LAYOUT pass (the objects' silhouettes, no picture) — build it "
                          "for delivery: scripts/blender_plate.py %s --only %s" % (slide.get("index"), spec["id"], out_dir, spec["id"]))
        elif st == "screen-stale":
            errors.append("blender (beat %s): plate %r was built under other screen code (only the Remotion code its "
                          "screen is drawn by changed) — scripts/blender_plate.py %s --only %s re-renders the screen and "
                          "re-keys the plate in about a minute if its pictures are unchanged, else rebuilds it"
                          % (slide.get("index"), spec["id"], out_dir, spec["id"]))
        elif st == "stale":
            errors.append("blender (beat %s): plate %r is stale (its scene, kit, assets, cue times or beat length changed) — "
                          "rebuild it: scripts/blender_plate.py %s --only %s (when only code its scene does not use "
                          "changed, add --verify: three stills against its frames, re-keyed if unchanged)"
                          % (slide.get("index"), spec["id"], out_dir, spec["id"]))
    return errors, warns


# ── the build ─────────────────────────────────────────────────────────────────────────────────────────────────
# Measured on an Apple M4 (10-core GPU), 2026-11-04 (spec §8): EEVEE 4.6 s a 1080p frame on the first plate (a
# satellite and a 24k Earth), Cycles 13-19 s on the GPU alone at 64 spp, the ID pass 0.72 s, Blender's start 10 s.
SEC_PER_FRAME = {"eevee": 4.6, "cycles": 16.0}
ID_SEC_PER_FRAME = 0.72
LAYOUT_SEC_PER_FRAME = 0.09  # measured: a layout pass alone (half-size Workbench IDs), orbit-gain 351 f in 22-31 s past start
START_SECONDS = 10.0
DEFAULT_BUDGET_MIN = 60
RUNNER = os.path.join(KIT_DIR, "runner.py")
ID_TOLERANCE = 8
FULL_SAMPLES = 64          # EEVEE TAA samples / Cycles samples of a delivered plate
PREVIEW_SAMPLES = 16       # --preview: half the frame each way, a quarter of the samples (spec §5) — never delivered


class BlenderMissing(PlateError):
    pass


class OverBudget(PlateError):
    pass


PREVIEW_FACTOR = 0.31      # measured: two glass previews (Cycles) ran 0.31 and 0.21 of the full-build model; the slower one


def measured_sec_per_frame(out_dir, spec):
    """Seconds a frame this plate's LAST full build really took (start cost taken off), reuse included — or None
    when there is no full build on record. The ANC film: the whole-frame model said 61 min, the builds took 12.7."""
    def rate(path, engine=None):
        try:
            pj = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if pj.get("preview") or pj.get("layout") or not pj.get("frames") or not pj.get("seconds"):
            return None
        if engine and pj.get("engine", engine) != engine:
            return None
        return max(0.0, float(pj["seconds"]) - START_SECONDS) / float(pj["frames"])
    own = rate(os.path.join(plate_dir(out_dir, spec["id"]), "plate.json"))
    if own is not None:
        return own
    # a plate never built borrows the median rate of this film's other plates on the same engine
    root = os.path.join(out_dir, "media", "blender")
    rates = sorted(r for r in (rate(os.path.join(root, d, "plate.json"), spec.get("engine", "eevee"))
                               for d in (os.listdir(root) if os.path.isdir(root) else []) if d != spec["id"])
                   if r is not None)
    return rates[len(rates) // 2] if rates else None


def estimate_seconds(spec, frames, preview=False, layout=False, measured=None):
    """The cost of a build. With `measured` (measured_sec_per_frame: this plate's own last build, reuse and all) it
    is that rate; without one, the cost of rendering every frame whole — an upper bound, frames that did not change
    are not rendered."""
    if layout:
        return START_SECONDS + frames * LAYOUT_SEC_PER_FRAME
    if measured is not None and not preview:
        return START_SECONDS + frames * measured
    per = SEC_PER_FRAME[spec["engine"]] + (ID_SEC_PER_FRAME if spec.get("objects") else 0.0)
    return START_SECONDS + frames * per * (PREVIEW_FACTOR if preview else 1.0)


def assemble(work, frames_meta, layout=False):
    """rgba/ and ids/ for EVERY frame, from the runner's full frames and patches (run.json `frames`): a copy is the
    last frame again, a patch is pasted over it. A layout pass has no picture: _encode makes its video from ids/."""
    from PIL import Image
    for d, pd_, k in (("rgba", "patch", 1), ("ids", "idpatch", 2)):
        if not os.path.isdir(os.path.join(work, d)) or (d == "rgba" and layout):
            continue
        for i, fm in enumerate(frames_meta, 1):
            dest = os.path.join(work, d, "%04d.png" % i)
            kind = fm["kind"]
            if d == "ids" and fm.get("ids") == "full":
                kind = "full"                            # a patched picture's ID pass is rendered whole
            if kind == "full":
                if not os.path.isfile(dest):
                    if d == "ids" and not os.listdir(os.path.join(work, "ids")):
                        break                                # a plate that names no objects has no ID pass
                    raise PlateError("the runner left no %s frame %04d (a full frame)" % (d, i))
                continue
            if i == 1:
                raise PlateError("frame 1 is a %s, but there is nothing before it" % kind)
            before = os.path.join(work, d, "%04d.png" % (i - 1))
            if kind == "copy":
                shutil.copyfile(before, dest)
                continue
            x0, y0, x1, y1 = [v // k for v in fm["rect"]]
            with Image.open(before) as b, Image.open(os.path.join(work, pd_, "%04d.png" % i)) as p:
                if p.size != (x1 - x0, y1 - y0):
                    raise PlateError("patch %s/%04d is %dx%d, its rectangle %dx%d" % (pd_, i, p.size[0], p.size[1], x1 - x0, y1 - y0))
                im = b.convert("RGBA")
                im.paste(p.convert("RGBA"), (x0, y0))
                im.save(dest)


def boxes_from_ids(ids_dir, colors, frames, scale=2):
    """{object: [[x0, y0, x1, y1] | None per frame]} in FRAME pixels (x1, y1 exclusive) from the half-size ID pass."""
    from PIL import Image, ImageChops
    out = {n: [] for n in colors}
    want = {n: tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for n, c in colors.items()}
    for f in range(1, frames + 1):
        p = os.path.join(ids_dir, "%04d.png" % f)
        if not os.path.isfile(p):
            raise PlateError("the ID pass has no frame %s (%s)" % ("%04d" % f, p))
        im = Image.open(p).convert("RGBA")
        r, g, b, a = im.split()
        solid = a.point(lambda v: 255 if v > 0 else 0)
        for n, (cr, cg, cb) in want.items():
            m = solid
            for ch, c in ((r, cr), (g, cg), (b, cb)):
                m = ImageChops.multiply(m, ch.point(lambda v, c=c: 255 if abs(v - c) <= ID_TOLERANCE else 0))
            bb = m.getbbox()
            out[n].append([bb[0] * scale, bb[1] * scale, bb[2] * scale, bb[3] * scale] if bb else None)
    return out


def _run_blender(cmd, log):
    with open(log, "w", encoding="utf-8") as fh:
        return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode


def _encode(work, dest, fps, mode, layout=False):
    """The plate's VP9 video. A LAYOUT plate's is its half-size ID pass, doubled in the encoder and encoded fast: nobody
    watches it (validate refuses it for delivery), the census only needs it to play, and upscaling 351 PNGs then
    encoding them at delivery quality was 48 s of an 84 s layout pass (orbit-gain, 2026-11-05)."""
    tmp = dest + ".part.webm"
    pix = "yuva420p" if mode == "rgba" else "yuv420p"
    src = os.path.join(work, "ids" if layout else "rgba", "%04d.png")
    how = (["-vf", "scale=iw*2:ih*2:flags=neighbor", "-crf", "40", "-deadline", "realtime", "-cpu-used", "8"] if layout
           else ["-crf", "12"])
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", src, "-c:v", "libvpx-vp9",
                        "-pix_fmt", pix, *how, "-b:v", "0", "-auto-alt-ref", "0", tmp], capture_output=True, text=True)
    if r.returncode != 0:
        raise PlateError("ffmpeg could not encode the plate: %s" % r.stderr.strip()[-300:])
    if mode == "rgba":
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", tmp], capture_output=True, text=True).stdout
        if "alpha_mode=1" not in probe.lower().replace("tag:", ""):
            raise PlateError("the encoded plate lost its alpha (no alpha_mode=1): %s" % tmp)
    os.replace(tmp, dest)


def _plates_on(board, out_dir):
    for i, s in enumerate(board.get("slides") or []):
        if "blender" in s:
            yield i, s, spec_of(s, out_dir)


def write_plates_ts(out_dir):
    """workshop/assets/plates.ts — every built plate on the board, with its file paths quoted IN FULL (the form
    remotion_segments ships and keys a beat on, so a rebuilt plate re-renders the beat that draws it)."""
    board = json.load(open(os.path.join(out_dir, "storyboard.json"), encoding="utf-8"))
    rows = []
    for _i, _s, spec in _plates_on(board, out_dir):
        pd = plate_dir(out_dir, spec["id"])
        try:
            pj = json.load(open(os.path.join(pd, "plate.json"), encoding="utf-8"))
            an = json.load(open(os.path.join(pd, "anchors.json"), encoding="utf-8"))
            bx = json.load(open(os.path.join(pd, "boxes.json"), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        row = {"id": spec["id"], "src": "media/blender/%s/plate.webm" % spec["id"], "w": pj["w"], "h": pj["h"], "fps": pj["fps"],
               "frames": pj["frames"], "mode": pj["mode"], "anchors": an.get("anchors", {}), "boxes": bx}
        rows.append("  %s: %s," % (json.dumps(spec["id"]), json.dumps(row, ensure_ascii=False, separators=(",", ":"))))
    d = os.path.join(out_dir, "workshop", "assets")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "plates.ts")
    text = "\n".join(["// GENERATED by scripts/blender_plate.py — every Blender plate this film's shots draw. Do not edit:",
                      "// rebuild the plate (scripts/blender_plate.py <out_dir>) and this is rewritten.",
                      "import type {Plate} from '@runtime/blenderPlate';",
                      "export const PLATES: Record<string, Plate> = {", *rows, "};", ""])
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def build(out_dir, only=None, yes=False, still=None, preview=False, layout=False, ids=None):
    """Build every stale plate on the board (or the one named `only`); a report per plate. Over the film's budget
    (meta.blender_budget_min, default 60) nothing is built unless `yes` — the agent asks the user first."""
    board = json.load(open(os.path.join(out_dir, "storyboard.json"), encoding="utf-8"))
    meta = board.get("meta") or {}
    try:
        binary = require_blender(meta)
    except PlateError as e:
        raise BlenderMissing(str(e)) from None
    version = _blender_version_str(meta, binary)
    todo, reports = [], []
    for i, slide, spec in _plates_on(board, out_dir):
        if (only and spec["id"] != only) or (ids is not None and spec["id"] not in ids):
            continue
        frames, fps, w, h = _frame_facts(out_dir, board, i)
        if preview:
            w, h = max(2, w // 2 // 2 * 2), max(2, h // 2 // 2 * 2)
        cue_t = cue_times(out_dir, slide.get("index", i + 1), spec["cues"])
        if layout and not spec["objects"]:
            continue                                      # nothing for a layout to judge: no named objects
        key = plate_key(spec, out_dir, frames, fps, w, h, cue_t, version) + ("-preview" if preview else "") \
            + ("-layout" if layout else "")
        pj = os.path.join(plate_dir(out_dir, spec["id"]), "plate.json")
        try:
            fresh = key_matches(json.load(open(pj, encoding="utf-8")).get("key"), spec, out_dir, frames, fps, w, h, cue_t,
                                version, suffix=("-preview" if preview else "") + ("-layout" if layout else ""))
        except (OSError, ValueError):
            fresh = False
        if fresh and still is None:
            reports.append({"id": spec["id"], "state": "fresh"})
            continue
        if still is None and not preview and not layout:
            rk, note = screen_rekey(out_dir, spec, frames, fps, w, h, cue_t, version)
            if rk:
                reports.append({"id": spec["id"], "state": "rekeyed", "note": note})
                continue
            if note:
                print("[blender_plate] %s: %s" % (spec["id"], note))
        todo.append((slide, spec, frames, fps, w, h, cue_t, key))
    est = sum(estimate_seconds(t[1], 1 if still is not None else t[2], preview, layout, measured_sec_per_frame(out_dir, t[1]))
              for t in todo)
    budget = float(meta.get("blender_budget_min", DEFAULT_BUDGET_MIN)) * 60
    if todo and est > budget and not yes:
        raise OverBudget("%d plate(s) to build, estimated %.0f min — over this film's budget of %.0f min "
                         "(meta.blender_budget_min). Ask the user, then re-run with --yes"
                         % (len(todo), est / 60, budget / 60))
    import progress as _pg
    for n_done, (slide, spec, frames, fps, w, h, cue_t, key) in enumerate(todo):
        _pg.write(out_dir, "layout" if layout else "plates", n_done, len(todo), spec["id"])
        pd = plate_dir(out_dir, spec["id"])
        os.makedirs(pd, exist_ok=True)
        work = os.path.join(pd, (".still-" if still is not None else ".work-") + key[:12])
        for d in os.listdir(pd):
            if d.startswith(".work-") and os.path.join(pd, d) != work:
                shutil.rmtree(os.path.join(pd, d), ignore_errors=True)    # a partial of an OLDER key: never mixed in
        os.makedirs(work, exist_ok=True)
        cmd = [binary, "-b", "--factory-startup", "--python-exit-code", "1", "--python", RUNNER, "--",
               "--scene", scene_path(out_dir, spec["scene"]), "--out", work, "--frames", str(frames),
               "--fps", str(fps), "--w", str(w), "--h", str(h), "--engine", spec["engine"], "--mode", spec["mode"],
               "--cues", json.dumps(cue_t, ensure_ascii=False), "--anchors", ",".join(spec["anchors"]),
               "--objects", ",".join(spec["objects"]), "--samples", str(PREVIEW_SAMPLES if preview else FULL_SAMPLES)] \
            + (["--still", str(still)] if still is not None else []) + (["--layout"] if layout else []) \
            + ["--params", json.dumps(spec.get("params") or {}, ensure_ascii=False)]
        scr_code = None
        if spec.get("screen"):
            scr_code = screen_code(out_dir, spec["screen"])
            cmd += ["--screen", _screen_ready(out_dir, spec, frames, pd)]
        import time as _time
        t0 = _time.time()
        log = os.path.join(work, "runner.log")
        rc = _run_blender(cmd, log)
        if rc != 0:
            tail = open(log, encoding="utf-8", errors="replace").read()[-1500:] if os.path.exists(log) else ""
            raise PlateError("Blender failed on plate %r (exit %d); its log %s ends:\n%s" % (spec["id"], rc, log, tail))
        if still is not None:
            reports.append({"id": spec["id"], "state": "still", "path": os.path.join(work, "still_%04d.png" % still)})
            continue
        run = json.load(open(os.path.join(work, "run.json"), encoding="utf-8"))
        mag = (run.get("screen_mag") or {}).get("max") or 0.0
        if spec.get("screen") and not preview and mag > SCREEN_MAG:
            px = spec["screen"]["px"]
            raise PlateError("plate %r draws its screen at %.2fx its own pixels on frame %s (the bound is %.2fx): the "
                             "interface would read soft — render the screen with more pixels (slide.blender.screen.px, "
                             "now %dx%d: at least %dx%d), or end the camera farther away (params end_d)" % (
                                 spec["id"], mag, (run.get("screen_mag") or {}).get("frame"), SCREEN_MAG, px[0], px[1],
                                 int(px[0] * mag / SCREEN_MAG + 1), int(px[1] * mag / SCREEN_MAG + 1)))
        assemble(work, run.get("frames") or [{"kind": "full"}] * frames, layout)
        _encode(work, os.path.join(pd, "plate.webm"), fps, spec["mode"], layout)
        boxes = boxes_from_ids(os.path.join(work, "ids"), run.get("ids") or {}, frames) if spec["objects"] else {}
        with open(os.path.join(pd, "boxes.json"), "w", encoding="utf-8") as fh:
            json.dump(boxes, fh)
        for f in ("anchors.json", "camera.json"):
            shutil.copyfile(os.path.join(work, f), os.path.join(pd, f))
        # the ID pass stays: the objects' SILHOUETTES, which plate_qa judges type against (a box has empty corners)
        shutil.rmtree(os.path.join(pd, "ids"), ignore_errors=True)
        if spec["objects"]:
            shutil.move(os.path.join(work, "ids"), os.path.join(pd, "ids"))
        secs = round(_time.time() - t0, 1)
        with open(os.path.join(pd, "plate.json"), "w", encoding="utf-8") as fh:
            json.dump({"key": key, "frames": frames, "fps": fps, "w": w, "h": h, "mode": spec["mode"],
                       "engine": spec["engine"], "why": spec["why"], "blender": version, "seconds": secs, "ids": run.get("ids") or {},
                       "estimate": round(estimate_seconds(spec, frames, preview, layout), 1), "cues": cue_t, "assets": spec["assets"], "preview": bool(preview),
                       "layout": bool(layout), "reuse": run.get("reuse"), "reuse_off": run.get("reuse_off"),
                       "screen_code": scr_code},
                      fh, ensure_ascii=False, indent=1)
        shutil.rmtree(work, ignore_errors=True)
        reports.append({"id": spec["id"], "state": "built", "seconds": secs, "estimate": round(estimate_seconds(spec, frames, preview, layout), 1),
                        "reuse": run.get("reuse"), "reuse_off": run.get("reuse_off"), "layout": layout})
    if still is None:
        write_plates_ts(out_dir)
    return reports


# ── layout first ──────────────────────────────────────────────────────────────────────────────────────────────
# THE EXPENSIVE PASS RUNS ONCE. The first acceptance plates were built whole three times (106 GPU minutes for 17 s of
# film), and the last rebuild only moved the Earth because plate_qa — which needs the plate — found type over it. The
# layout pass (the ID pass and the anchors, no picture: 0.72 s a frame) is enough for plate_qa, so a full build first
# builds the layout of every plate whose layout has not passed, judges the film, and renders pictures only when the
# layout is clean. A passed layout is recorded against the plate's key (layout.json): the same inputs never pay twice.
LAYOUT_RECORD = "layout.json"


def layout_passed(out_dir, board, i):
    spec = spec_of(board["slides"][i], out_dir)
    try:
        rec = json.load(open(os.path.join(plate_dir(out_dir, spec["id"]), LAYOUT_RECORD), encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return key_matches(rec.get("key"), **_key_args(out_dir, board, i))


def layout_gate(out_dir, only=None, yes=False):
    """(ok, lines): build the layout pass of every stale plate whose layout has not passed, and judge the film with
    plate_qa. Nothing expensive has been rendered when this says no."""
    board = json.load(open(os.path.join(out_dir, "storyboard.json"), encoding="utf-8"))
    need = {}
    for i, _s, spec in _plates_on(board, out_dir):
        if (only and spec["id"] != only) or not spec["objects"]:
            continue
        # the layout (ID pass, anchors) does not see the screen's pictures: a screen-only change needs none
        if plate_state(out_dir, board, i) in ("fresh", "screen-stale") or layout_passed(out_dir, board, i):
            continue
        need[spec["id"]] = i
    if not need:
        return True, []
    t0 = __import__("time").time()
    build(out_dir, yes=yes, layout=True, ids=set(need))
    import plate_qa
    r = plate_qa.scan_film(out_dir)
    word, code = plate_qa.verdict(r)
    lines = ["[blender_plate] layout pass of %s: %.0f s, plate_qa %s" % (", ".join(sorted(need)), __import__("time").time() - t0, word)]
    lines += ["[plate_qa] ERROR " + e for e in r["errors"]] + ["[plate_qa] NOT MEASURED: " + u for u in r["unmeasured"]]
    if code != 0:
        return False, lines + ["[blender_plate] NOT BUILT — fix the layout (move the type, or stage.place the object) "
                               "and re-run; no picture was rendered. --skip-layout builds anyway."]
    for pid, i in need.items():
        with open(os.path.join(plate_dir(out_dir, pid), LAYOUT_RECORD), "w", encoding="utf-8") as fh:
            json.dump({"key": current_key(out_dir, board, i), "plate_qa": word, "warns": r["warns"]}, fh, ensure_ascii=False)
    return True, lines + ["[plate_qa] WARN  " + w for w in r["warns"]]


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Build a film's Blender plates (slide.blender).")
    ap.add_argument("out_dir")
    ap.add_argument("--only", help="build only this plate id")
    ap.add_argument("--still", type=int, help="render one frame of each plate to look at (no plate is written)")
    ap.add_argument("--yes", action="store_true", help="build although the estimate is over meta.blender_budget_min")
    ap.add_argument("--layout", action="store_true", help="the ID pass and anchors only (no picture), to judge "
                    "the layout with plate_qa; validate refuses it for delivery")
    ap.add_argument("--skip-layout", action="store_true", help="build pictures without first passing the layout")
    ap.add_argument("--preview", action="store_true", help="half size, %d samples: to look at motion and layout; "
                    "validate refuses it for delivery" % PREVIEW_SAMPLES)
    ap.add_argument("--verify", action="store_true", help="for a STALE plate (--only): render three stills under the "
                    "code as it is now and re-key the plate if they match its delivered frames within encode noise")
    a = ap.parse_args(argv)
    if a.verify:
        if not a.only:
            ap.error("--verify needs --only <plate id>")
        try:
            ok, diffs, note = verify_rekey(a.out_dir, a.only)
        except (BlenderMissing, PlateError) as e:
            print("[blender_plate] NOT VERIFIED — %s" % e)
            return 1
        for d in diffs:
            print("[blender_plate] %s frame %s: mean %.2f, p99 %.1f, hot %.4f%%" % (a.only, d.get("frame"), d.get("mean", -1),
                                                                                  d.get("p99", -1), 100 * d.get("hot", 0)))
        print("[blender_plate] %s: %s" % (a.only, note))
        return 0 if ok else 5
    # frames count from 1 (blender/runner.py poses frame F at (F - 1) / fps). `--still 0` used to read as "no still" —
    # every check was `if still` — and built the WHOLE plate: 41 minutes of Cycles for a look at one frame (2026-11-12)
    if a.still is not None and a.still < 1:
        ap.error("--still counts frames from 1 (got %d)" % a.still)
    try:
        if not (a.still is not None or a.preview or a.layout or a.skip_layout):
            ok, lines = layout_gate(a.out_dir, only=a.only, yes=a.yes)
            for ln in lines:
                print(ln)
            if not ok:
                return 4
        reps = build(a.out_dir, only=a.only, yes=a.yes, still=a.still, preview=a.preview, layout=a.layout)
    except BlenderMissing as e:
        print("[blender_plate] NOT BUILT — %s" % e)
        return 2
    except OverBudget as e:
        print("[blender_plate] OVER BUDGET — %s" % e)
        return 3
    except PlateError as e:
        print("[blender_plate] FAILED — %s" % e)
        return 1
    for r in reps:
        if r["state"] == "built" and r.get("layout"):
            print("[blender_plate] %s: layout pass in %.0f s (estimated %.0f s): the ID pass only, no picture"
                  % (r["id"], r["seconds"], r["estimate"]))
        elif r["state"] == "built":
            ru = r.get("reuse") or {}
            print("[blender_plate] %s: built in %.0f s (estimated %.0f s rendering every frame whole; %d whole, "
                  "%d copied, %d patched%s)" % (r["id"], r["seconds"], r["estimate"], ru.get("full", 0), ru.get("copy", 0),
                                                 ru.get("patch", 0), "; reuse off: %s" % r["reuse_off"] if r.get("reuse_off") else ""))
        elif r["state"] == "still":
            print("[blender_plate] %s: still -> %s" % (r["id"], r["path"]))
        elif r["state"] == "rekeyed":
            print("[blender_plate] %s: re-keyed — only its screen's code changed, and the screen re-rendered under it "
                  "matches the pictures the plate was built with: %s (no Blender)" % (r["id"], r["note"]))
        else:
            print("[blender_plate] %s: fresh" % r["id"])
    if not reps:
        print("[blender_plate] no beat carries slide.blender%s" % (" with id %r" % a.only if a.only else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
