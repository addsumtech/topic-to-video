"""gpt-image-2 image generation + deterministic cache. Mirrors tts._openai (lazy requests,
OPENAI_API_KEY, graceful fallback). Generation is non-deterministic, so we cache each PNG by
a sha1 of (model,size,quality,prompt) -> re-renders are free and offline."""
import argparse, base64, hashlib, json, os, re, shutil, subprocess, sys
import storyboard as sb

API_URL = "https://api.openai.com/v1/images/generations"
EDITS_URL = "https://api.openai.com/v1/images/edits"     # the same model, conditioned on reference image(s)
DEFAULT_MODEL = "gpt-image-2"
# rough per-image USD by quality at landscape — for the confirm step, NOT a list price.
_COST = {"low": 0.01, "medium": 0.04, "high": 0.17}
# gpt-image-2's per-token USD as third-party summaries gave OpenAI's prices on 2026-12-18 (an ESTIMATE, not read from
# OpenAI's page; the record keeps the raw usage so the bill can be re-checked). A 2048x1152 high image measured 5650
# output tokens = $0.17; a reference added ~1500 image input tokens.
RATE = {"image_out": 30e-6, "image_in": 8e-6, "text_in": 5e-6}
API_SIZE = "2048x1152"        # the API's default: wider than the 1080p frame (Codex: ~1672 x 941); 1152x2048 vertical
LEDGER = "imagegen_spend.jsonl"                                 # in <film_dir>/.assets: every paid call, its USD
FILM_MARKS = ("brief.json", "storyboard.json")                  # a folder holding one of these is a film's root

def _cache_key(prompt, model, size, quality):
    return hashlib.sha1(f"{model}|{size}|{quality}|{prompt}".encode("utf-8")).hexdigest()[:16]

def _cache_path(out_dir, prompt, model, size, quality):
    return os.path.join(out_dir, ".assets", _cache_key(prompt, model, size, quality) + ".png")

def cost_estimate(n, quality="medium", size="1536x1024"):
    return round(n * _COST.get(quality, 0.04), 3)

def generate(prompt, out_path, key, size="1536x1024", quality="medium", model=DEFAULT_MODEL, refs=()):
    """Generate ONE image via gpt-image-2 and write a PNG to out_path; with `refs` (image files) through the edits
    endpoint, which keeps their subject. Returns the API's `usage` ({} when it reports none).
    Raises RuntimeError if no key; raises on HTTP error (caller catches for fallback)."""
    if not key:
        raise RuntimeError("no OPENAI_API_KEY")
    import requests
    hdr = {"Authorization": f"Bearer {key}"}
    if refs:
        files = [("image[]", (os.path.basename(p), open(p, "rb"), "image/png" if p.lower().endswith(".png")
                              else "image/jpeg")) for p in refs]
        r = requests.post(EDITS_URL, headers=hdr, files=files, timeout=600,
                          data={"model": model, "prompt": prompt, "size": size, "quality": quality, "n": "1"})
    else:
        r = requests.post(API_URL, headers=hdr, timeout=180,
                          json={"model": model, "prompt": prompt, "size": size, "quality": quality, "n": 1})
    r.raise_for_status()
    j = r.json()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(j["data"][0]["b64_json"]))
    return j.get("usage") or {}


def api_usd(usage):
    """Estimated USD of one paid call from the usage it returned (RATE is an estimate, see above)."""
    det = usage.get("input_tokens_details") or {}
    img_in = det.get("image_tokens", 0)
    txt_in = det.get("text_tokens", usage.get("input_tokens", 0) - img_in)
    return usage.get("output_tokens", 0) * RATE["image_out"] + img_in * RATE["image_in"] + txt_in * RATE["text_in"]


def _api_ceiling(size, quality, n_refs):
    """A conservative USD for a call not yet made, checked against the budget: the quality's rough price scaled by
    area from 1536x1024, plus $0.02 a reference (2048x1152 high: $0.26 here, $0.17 measured)."""
    w, h = (int(v) for v in size.split("x"))
    return _COST.get(quality, 0.17) * max(1.0, w * h / (1536 * 1024)) + 0.02 * n_refs

def _codex_available():
    """True if the Codex CLI is on PATH (it generates images natively, no API key)."""
    return shutil.which("codex") is not None

def _codex_failure(text):
    """One line saying why Codex drew nothing, read from its own output: a plan limit with the time it resets (2026-12-18
    the director saw only a CalledProcessError traceback for "You've hit your usage limit ... try again at Jan 11th"),
    else its ERROR line, else its last line."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    errs = [ln for ln in lines if ln.upper().startswith("ERROR")] or lines[-1:]
    for ln in errs:
        if re.search(r"usage limit|rate limit|quota|upgrade to", ln, re.I):
            m = re.search(r"try again (?:at|in) (.+?)\.?$", ln)
            return ("Codex image generation is unavailable on this plan now (%s)%s — the paid API only with the user's "
                    "consent and a budget (--key, --budget)" % (ln.split(".")[0].replace("ERROR: ", ""),
                                                                 ", resets %s" % m.group(1) if m else ""))
    return "Codex failed: %s" % (errs[0][:240] if errs else "no output")


def _generate_codex(prompt, out_path, size="1536x1024", quality="medium", refs=()):
    """Generate ONE image via the installed Codex CLI's native image-gen — NO API key. `refs` are attached to the
    prompt (`codex exec -i`) as the image(s) to keep the subject of.
    Raises RuntimeError if codex is missing or no valid image is produced (caller falls back)."""
    codex = shutil.which("codex")
    if not codex:
        raise RuntimeError("codex CLI not found")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    work = os.path.dirname(out_path)
    instr = (f"Generate a {size} cinematic image: {prompt}. "
             + ("Keep the subject of the attached reference image(s). " if refs else "")
             + f"Use your image-generation tool (do NOT draw it with code or PIL). "
             f"Save the resulting PNG to {out_path}. Output nothing else.")
    att = [a for p in refs for a in ("-i", os.path.abspath(p))]
    try:
        subprocess.run([codex, "exec", "--skip-git-repo-check", "-s", "workspace-write", "-C", work, *att, "--",
                        instr], check=True, capture_output=True, timeout=600)
    except subprocess.CalledProcessError as e:
        raise RuntimeError(_codex_failure(b"\n".join(x or b"" for x in (e.stdout, e.stderr)).decode(errors="replace")))
    if not os.path.exists(out_path):
        raise RuntimeError(f"codex produced no image at {out_path}")
    from PIL import Image
    Image.open(out_path).verify()             # raises if the file is not a valid image

def _pixels(path, label="image", frame_w=1920):
    """[w, h] of the image as delivered, and a note when it is narrower than the frame. The size ASKED for is not the
    size received: Codex's image tool takes no size (it reads the prompt's words) and returns ~1.57 MP — of 416 images
    on this machine the commonest was 1672 x 941, so a full-bleed 1080p plate is magnified 1.15x before any camera
    move (the resolution gate warns past 1.08). Plan the move from these pixels."""
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
    if w < frame_w:
        print(f"[imagegen] NOTE {label}: {w}x{h} px — full-bleed at {frame_w} px wide it is magnified "
              f"{frame_w / w:.2f}x before any push; frame it smaller or plan no push (media_res_qa judges it)")
    return [w, h]


# ── A GENERATED MEDIUM for a film's drawing style (meta.style.surface.source: "generated") ─────────────────────────
# The style engine's surface is procedural noise unless the spec asks for a generated one: a real paper's fibres, a
# canvas weave, a brush's drag. Generation goes through the Codex subscription ONLY — the metered API is never called
# from here — and when Codex cannot draw it (not installed; on a plan with no image tool, as on 2026-10-03), the film
# keeps the procedural medium and the spec RECORDS the shortfall, which the sample sheet prints. Never content: no
# text, no objects, a texture and nothing else.
TEXTURE_DIR = "style"


def texture_prompt(kind):
    return ("A seamless, evenly lit, top-down macro photograph of plain %s texture filling the whole frame: only the "
            "material's own grain and fibres, neutral and nearly colourless, flat and uniform from edge to edge. No text, "
            "no letters, no objects, no marks, no shadows, no vignette, no border, no perspective." % kind)


def _style_shortfall(out_dir, why):
    path = os.path.join(out_dir, "storyboard.json")
    board = json.load(open(path, encoding="utf-8"))
    spec = (board.get("meta") or {}).get("style") or {}
    sf = [x for x in spec.get("shortfalls") or [] if x.get("axis") != "surface.source"]
    sf.append({"axis": "surface.source", "wanted": "generated", "got": "procedural", "why": why})
    spec["shortfalls"] = sf
    board["meta"]["style"] = spec
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(board, fh, ensure_ascii=False, indent=2)


def _tiles_from(raw_png, light_png, dark_png, strength):
    """A seamless light tile (grain below white, MULTIPLIED in) and dark tile (grain above black, SCREENED in) from a
    generated photograph: its own fibres, its tone removed — the medium is grain, not a colour (style_qa TONE_MAX)."""
    import numpy as np
    from PIL import Image
    g = np.asarray(Image.open(raw_png).convert("L").resize((512, 512))).astype(float)
    lo, med, hi = np.percentile(g, 2), np.median(g), np.percentile(g, 98)
    d = (med - g) / max(1.0, hi - lo)                     # >0 where the material is darker than its own middle
    amt = 0.35 * max(0.0, min(1.0, float(strength)))
    light = 255.0 * (1.0 - np.clip(d, 0, 1) * 2 * amt)
    dark = 255.0 * np.clip(-d, 0, 1) * 2 * amt * 0.3
    for arr, out in ((light, light_png), (dark, dark_png)):
        t = np.concatenate([arr, arr[:, ::-1]], axis=1)  # mirrored: opposite edges match, so it tiles without a seam
        t = np.concatenate([t, t[::-1]], axis=0)
        Image.fromarray(t.clip(0, 255).astype(np.uint8)).convert("RGB").save(out)


def texture(out_dir, kind, strength):
    """{"light", "dark"} tile paths relative to `out_dir`, generated once through Codex and cached; None when Codex
    cannot draw it — then the film keeps the procedural medium and meta.style.shortfalls says why."""
    rel = {k: os.path.join(TEXTURE_DIR, "surface-%s-%s.png" % (kind, k)) for k in ("light", "dark")}
    if all(os.path.isfile(os.path.join(out_dir, p)) for p in rel.values()):
        return rel
    if not _codex_available():
        _style_shortfall(out_dir, "the Codex CLI is not installed — the procedural %s is drawn instead" % kind)
        return None
    raw = os.path.join(out_dir, TEXTURE_DIR, "surface-%s-raw.png" % kind)
    os.makedirs(os.path.dirname(raw), exist_ok=True)
    try:
        _generate_codex(texture_prompt(kind), raw, size="1024x1024", quality="medium")
    except Exception as e:                                 # noqa: BLE001 — any failure is the same shortfall, with its reason
        _style_shortfall(out_dir, "Codex could not generate it (%s) — the procedural %s is drawn instead"
                         % (str(e)[:160], kind))
        return None
    _tiles_from(raw, os.path.join(out_dir, rel["light"]), os.path.join(out_dir, rel["dark"]), strength)
    return rel


def _read_key_file():
    try:
        return (open(os.path.expanduser("~/.openai_key")).read().strip() or None)
    except OSError:
        return None


def _apply_style(prompt, meta):
    """Weave the deck's ONE visual style into a b-roll prompt at the single choke point every image passes:
    SUBJECT first (the topic leads), STYLE in the middle, a HARD FAITHFULNESS TAIL always last — so the whole
    deck is stylistically coherent AND the style can never leak into the data (it's structurally sandwiched
    before the negatives). No `meta.style_preamble` → returns the prompt unchanged (backward-compatible)."""
    pre = (meta.get("style_preamble") or "").strip()
    # the FAITHFULNESS TAIL is not the style's: without a preamble a prompt went out with no "no text" clause at all,
    # and a generator letters what it is not told to leave blank (audit 2026-11-15, step 8)
    tail = ("Generic atmospheric b-roll only — no text, no letters, no numbers, no logos, no readable signage, no "
            "real-world named specifics; the style treats the atmosphere, never the data.")
    if not pre:
        return f"{prompt}. {tail}"
    return f"{prompt}. Rendered in the visual style of {pre}. {tail}"


def _styled_cached(out_dir, raw, meta, model, size, quality):
    """(prompt, cache path) for a raw prompt: the styled prompt's — unless the film has no preamble and an image already
    sits under the raw prompt's key (made before the tail was added there), which is kept rather than redrawn."""
    prompt = _apply_style(raw, meta)
    cp = _cache_path(out_dir, prompt, model, size, quality)
    if not os.path.exists(cp) and not (meta.get("style_preamble") or "").strip():
        old = _cache_path(out_dir, raw, model, size, quality)
        if os.path.exists(old):
            return raw, old
    return prompt, cp

def _board_paid(prompt, cp, key, size, quality, out_dir, meta):
    """A storyboard's paid image: only under `meta.image_budget`, the USD the user approved (the key alone is not
    consent: the key file is read on its own), through the same ledger as `one`."""
    if meta.get("image_budget") is None:
        raise RuntimeError("the paid API needs meta.image_budget (the USD the user approved) — ask the user first")
    _paid(prompt, cp, key, size, quality, [], os.path.join(out_dir, os.path.basename(cp)), float(meta["image_budget"]),
          os.path.join(_film_dir(cp) or out_dir, ".assets", LEDGER))      # the board's folder is a film


def _record(cp, fields):
    """Write an image's record, keeping what the paid call already put there (its usage and USD)."""
    path = cp[:-4] + ".json"
    rec = json.load(open(path)) if os.path.exists(path) else {}
    rec.update(fields)
    with open(path, "w") as f:
        json.dump(rec, f, indent=2)


def synthesize_soft_textures(out_dir, data, key, provider, size, quality, date=""):
    """Generate a SMALL reusable set (<=3) of on-topic soft background textures for the AI look
    (from meta.soft_texture_prompts) into meta.soft_textures — atmospheric b-roll the design-director
    rotates behind CONTENT pages at low opacity so they aren't flat. sha1-cached like the per-scene
    images (re-renders are free). No-ops with a note when the deck declares no soft_texture_prompts."""
    meta = data["meta"]
    prompts = [p for p in (meta.get("soft_texture_prompts") or []) if (p or "").strip()][:3]
    meta.setdefault("soft_textures", [])              # distinguish 'attempted, none' from 'not attempted' downstream
    if not prompts:
        print("[imagegen] AI look but no meta.soft_texture_prompts — content pages will be flat; "
              "have the design-director emit 2-3 on-topic texture prompts")
        return 0
    model = "codex" if provider == "codex" else DEFAULT_MODEL
    rels, made, cached, failed = [], 0, 0, 0
    for _raw in prompts:
        prompt, cp = _styled_cached(out_dir, _raw, meta, model, size, quality)   # the per-scene images' style
        rel = os.path.relpath(cp, out_dir)
        if os.path.exists(cp):
            rels.append(rel); cached += 1; continue
        try:
            if provider == "codex":
                _generate_codex(prompt, cp, size, quality)
            else:
                _board_paid(prompt, cp, key, size, quality, out_dir, meta)
            _record(cp, {"prompt": prompt, "provider": provider, "model": model, "size": size,
                         "quality": quality, "tag": "broll", "kind": "soft_texture",
                         "visual_style": meta.get("visual_style"), "date": date})
            rels.append(rel); made += 1
        except Exception as e:
            print(f"[imagegen] soft texture failed ({e}); skipping")
            failed += 1
    meta["soft_textures"] = rels
    print(f"[imagegen] soft textures: generated {made}, cache-hit {cached}, fallback {failed} "
          f"→ meta.soft_textures[{len(rels)}]")
    return made


def _image_slots(data):
    """Every place a GENERATED image attaches, yielded uniformly as (owner_dict, dest_field, label, tag):
    a scene's flat `image` (scene `image_prompt` → `image`) AND — on the CINEMATIC tier — each depth-plane
    (`layers`), true-3D plane (`planes`), and shot-stage element (`stage.elements`) that carries its OWN
    `image_prompt` (→ its `src`). This is what makes "use a gen image where code can't draw the texture"
    turn-key: a cinematic beat authors a FAR `kind:"image"` plane with an `image_prompt` (+ `treatment:
    "atmosphere"`), and it is filled by the SAME cache+style path as a scene image — no separate pipeline,
    and re-runs stay free (sha1 cache). Only UNFILLED slots (no existing image/src) are yielded."""
    for s in data.get("slides", []):
        if (s.get("image_prompt") or "").strip() and not (s.get("image") or "").strip():
            yield s, "image", "scene %s" % s.get("index"), s.get("image_tag", "broll")
        props = s.get("props") or {}
        for coll_key in ("layers", "planes"):
            coll = s.get(coll_key) or props.get(coll_key)
            for k, ly in enumerate(coll if isinstance(coll, list) else []):
                if isinstance(ly, dict) and (ly.get("image_prompt") or "").strip() and not (ly.get("src") or "").strip():
                    yield ly, "src", "scene %s %s[%d]" % (s.get("index"), coll_key, k), ly.get("image_tag", "backplane")
        stage = s.get("stage") or props.get("stage")
        els = stage.get("elements") if isinstance(stage, dict) else None
        for k, el in enumerate(els if isinstance(els, list) else []):
            if isinstance(el, dict) and (el.get("image_prompt") or "").strip() and not (el.get("src") or "").strip():
                yield el, "src", "scene %s element %s" % (s.get("index"), el.get("id", k)), el.get("image_tag", "backplane")


def synthesize_images(out_dir, key=None, date=""):
    path = os.path.join(out_dir, "storyboard.json")
    data = sb.load(path)
    meta = data["meta"]
    if meta.get("image_source") != "openai":
        return data                                    # free tier — nothing to generate
    provider = (meta.get("image_provider") or "auto").lower()
    if provider == "auto":
        provider = "codex" if _codex_available() else "openai"
    # Default the generated-image size from the deck aspect so a 9:16 deck gets
    # portrait imagery (1024x1536) instead of landscape; an explicit meta.image_size wins.
    _aspect_default = "1024x1536" if str(meta.get("aspect", "16:9")) == "9:16" else "1536x1024"
    size = meta.get("image_size", _aspect_default)
    quality = meta.get("image_quality", "medium")
    model = "codex" if provider == "codex" else DEFAULT_MODEL
    if provider != "codex":
        key = key or os.environ.get("OPENAI_API_KEY") or _read_key_file()
    made = cached = failed = 0
    for owner, dest, label, tag in _image_slots(data):
        prompt, cp = _styled_cached(out_dir, owner["image_prompt"], meta, model, size, quality)   # hashed + generated
        rel = os.path.relpath(cp, out_dir)
        if os.path.exists(cp):
            owner[dest] = rel; cached += 1; continue
        try:
            if provider == "codex":
                _generate_codex(prompt, cp, size, quality)
            else:
                _board_paid(prompt, cp, key, size, quality, out_dir, meta)
            px = _pixels(cp, label)
            _record(cp, {"prompt": prompt, "provider": provider, "model": model, "size": size, "pixels": px,
                         "quality": quality, "tag": tag, "visual_style": meta.get("visual_style"), "date": date})
            owner[dest] = rel; made += 1
        except Exception as e:
            print(f"[imagegen] {label} failed ({e}); leaving for free-tier fallback")
            failed += 1
    smade = synthesize_soft_textures(out_dir, data, key, provider, size, quality, date)
    sb.save(data, path)
    cost = "via Codex plan (no key)" if provider == "codex" else f"est ${cost_estimate(made + smade, quality, size)}"
    print(f"[imagegen] provider={provider}: generated {made}, cache-hit {cached}, fallback {failed}; {cost}")
    return data

def _film_dir(out_path):
    """The film folder an output belongs to: the nearest folder above it holding brief.json or storyboard.json, else
    None (never the output's own folder: that gave every stray folder a fresh $0 ledger)."""
    d = os.path.dirname(os.path.abspath(out_path))
    while True:
        if any(os.path.isfile(os.path.join(d, m)) for m in FILM_MARKS):
            return d
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def _paid(styled, cp, key, size, quality, refs, out_path, budget, ledger=None):
    """ONE paid API image under the budget the user approved: refused before the call when the film's ledger plus this
    call's ceiling would pass `budget`; the usage and estimated USD go into the image's record and the ledger. The
    approval is per FILM, so the ledger is `ledger` when given, else <film root>/.assets/LEDGER (the nearest folder
    above the output with brief.json or storyboard.json); with neither, the call is refused before it is made."""
    import fcntl
    from PIL import Image
    if ledger is None:
        film = _film_dir(out_path)
        if film is None:
            raise RuntimeError("REFUSED: no film root above %s (no %s) and no --ledger: the approved budget is per film; "
                               "save inside the film folder or pass --ledger <film>/.assets/%s"
                               % (out_path, " / ".join(FILM_MARKS), LEDGER))
        ledger = os.path.join(film, ".assets", LEDGER)
    os.makedirs(os.path.dirname(os.path.abspath(ledger)), exist_ok=True)
    with open(ledger + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)                     # parallel calls cannot both pass the check
        rows = [json.loads(ln) for ln in open(ledger) if ln.strip()] if os.path.exists(ledger) else []
        # the ceiling is rough: never below the dearest call this film already paid for
        spent = sum(r["usd"] for r in rows)
        est = max([_api_ceiling(size, quality, len(refs))] + [r["usd"] for r in rows])
        if spent + est > budget:
            raise RuntimeError("REFUSED: this call (up to ~$%.2f) would pass the approved budget $%.2f ($%.3f spent, %s)"
                               " — ask the user before spending more" % (est, budget, spent, ledger))
        usage = generate(styled, cp, key, size=size, quality=quality, refs=refs)
        usd = round(api_usd(usage) if usage else est, 4)   # no usage reported: book the ceiling
        rec = {"prompt": styled, "provider": "openai", "model": DEFAULT_MODEL, "size": size, "quality": quality,
               "pixels": list(Image.open(cp).size), "refs": [os.path.abspath(r) for r in refs], "usage": usage,
               "usd": usd, "usd_note": "estimate: third-party per-token rates (imagegen.RATE)"}
        with open(cp[:-4] + ".json", "w") as f:
            json.dump(rec, f, indent=2)
        with open(ledger, "a") as f:
            f.write(json.dumps({"out": os.path.abspath(out_path), "record": cp[:-4] + ".json", "usd": usd}) + "\n")
    print("[imagegen] paid API: $%.3f (est.); $%.3f of the approved $%.2f spent" % (usd, spent + usd, budget))


def one(prompt, out_path, key=None, size=None, quality="medium", refs=(), budget=None, ledger=None):
    """ONE image from ONE prompt, with no storyboard (the director path): the faithfulness tail added (no text, no
    invented facts), Codex first (no API key, the subscription), the metered API only when `key` is given — which the
    caller passes only after the user agreed to pay, with that amount as `budget`. `refs`: image(s) whose subject to
    keep. Cached by prompt (and references) next to the output. A later paid provider (Google) is another branch here
    with its own rates, behind the same budget and ledger. A paid call books against the film's ledger (`_paid`): an
    output outside the film folder needs `ledger`, the film's, or it is refused."""
    styled = _apply_style(prompt, {})
    size = size or (API_SIZE if key else "1536x1024")     # Codex ignores the size asked (see _pixels)
    tag = styled + "".join("|ref:" + hashlib.sha1(open(r, "rb").read()).hexdigest() for r in refs)
    cp = _cache_path(os.path.dirname(os.path.abspath(out_path)), tag, DEFAULT_MODEL, size, quality)
    os.makedirs(os.path.dirname(cp), exist_ok=True)       # .assets/ — neither engine may be relied on to make it
    if not os.path.exists(cp):
        if key:
            if budget is None:
                raise RuntimeError("the paid API needs --budget USD: the amount the user approved")
            _paid(styled, cp, key, size, quality, list(refs), out_path, budget, ledger)
        else:
            _generate_codex(styled, cp, size=size, quality=quality, refs=refs)
    if os.path.abspath(cp) != os.path.abspath(out_path):
        shutil.copyfile(cp, out_path)
    return out_path


def main():
    ap = argparse.ArgumentParser(description="generated images: a storyboard's slots (out_dir), or one --prompt")
    ap.add_argument("out_dir", nargs="?")
    ap.add_argument("--key", default=None, help="OpenAI key: the PAID API — only with the user's permission")
    ap.add_argument("--budget", type=float, help="USD the user approved for this film's paid images (needs --key)")
    ap.add_argument("--ledger", help="the film's spend ledger (<film>/.assets/%s) for an --out outside the film "
                                     "folder; inside it, found from brief.json" % LEDGER)
    ap.add_argument("--prompt", help="one image from this prompt (director path); needs --out")
    ap.add_argument("--out")
    ap.add_argument("--ref", action="append", default=[], help="an image whose subject to keep (repeatable)")
    ap.add_argument("--size", default=None, help="default: 2048x1152 on the API (1152x2048 for a vertical film), "
                                                 "Codex as before")
    ap.add_argument("--quality", default="medium", choices=["low", "medium", "high"])
    a = ap.parse_args()
    if a.prompt:
        if not a.out:
            ap.error("--prompt needs --out <file.png>")
        if a.key and a.budget is None:
            ap.error("--key (the paid API) needs --budget USD: the amount the user approved")
        try:
            print("[imagegen] %s" % one(a.prompt, a.out, a.key, size=a.size, quality=a.quality, refs=a.ref,
                                        budget=a.budget, ledger=a.ledger))
        except RuntimeError as e:
            sys.exit("[imagegen] %s" % e)
        return
    if not a.out_dir:
        ap.error("give a storyboard out_dir, or --prompt with --out")
    synthesize_images(a.out_dir, a.key)

if __name__ == "__main__":
    main()
