import os, sys, json, base64, types
import imagegen
import storyboard as sb
from PIL import Image
import pytest

# a 1x1 PNG, base64 (used as the fake API payload)
_PNG_B64 = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR4nGNgYGAAAAAEAAH2FzhV" "AAAAAElFTkSuQmCC")

def test_cache_key_stable_and_varies():
    a = imagegen._cache_key("a rocket", "gpt-image-2", "1536x1024", "medium")
    assert a == imagegen._cache_key("a rocket", "gpt-image-2", "1536x1024", "medium")
    assert a != imagegen._cache_key("a rocket", "gpt-image-2", "1536x1024", "high")
    assert a != imagegen._cache_key("a planet", "gpt-image-2", "1536x1024", "medium")

def test_cache_path_under_assets(tmp_path):
    p = imagegen._cache_path(str(tmp_path), "x", "gpt-image-2", "1536x1024", "medium")
    assert os.path.dirname(p).endswith(".assets") and p.endswith(".png")

def test_cost_estimate_monotonic():
    assert imagegen.cost_estimate(1, "low") < imagegen.cost_estimate(1, "medium") < imagegen.cost_estimate(1, "high")
    assert imagegen.cost_estimate(4, "medium") == round(4 * imagegen.cost_estimate(1, "medium"), 3)

def test_generate_builds_request_and_writes(tmp_path, monkeypatch):
    captured = {}
    class _Resp:
        def raise_for_status(self): pass
        def json(self): return {"data": [{"b64_json": _PNG_B64}]}
    fake = types.ModuleType("requests")
    def post(url, headers=None, json=None, timeout=None):
        captured.update(url=url, headers=headers, body=json); return _Resp()
    fake.post = post
    monkeypatch.setitem(sys.modules, "requests", fake)
    out = str(tmp_path / "img.png")
    imagegen.generate("a generic rocket", out, "sk-test", size="1536x1024", quality="medium")
    assert captured["url"] == imagegen.API_URL
    assert captured["headers"]["Authorization"] == "Bearer sk-test"
    assert captured["body"]["model"] == "gpt-image-2"
    assert captured["body"]["prompt"] == "a generic rocket"
    assert captured["body"]["size"] == "1536x1024" and captured["body"]["quality"] == "medium"
    assert captured["body"]["n"] == 1
    assert os.path.exists(out) and open(out, "rb").read()[:4] == b"\x89PNG"

def test_generate_no_key_raises(tmp_path):
    import pytest
    with pytest.raises(RuntimeError):
        imagegen.generate("x", str(tmp_path / "y.png"), "", )

def _board(tmp_path, source="openai", provider="auto", prompt="a generic rocket"):
    out = tmp_path / "proj"; os.makedirs(out, exist_ok=True)
    meta = {"image_source": source, "image_quality": "medium", "image_size": "1536x1024", "image_budget": 5.0}
    if provider != "auto":  # only add provider if it's not auto
        meta["image_provider"] = provider
    d = sb.new_storyboard(meta)
    s = sb.new_slide(1, None); s["image"] = None; s["image_prompt"] = prompt; s["image_tag"] = "broll"
    s["narration"] = "intro"
    d["slides"] = [s]
    sb.save(d, os.path.join(out, "storyboard.json"))
    return str(out)

def test_synthesize_noop_when_free(tmp_path, monkeypatch):
    out = _board(tmp_path, source="none")
    called = {"n": 0}
    monkeypatch.setattr(imagegen, "generate", lambda *a, **k: called.__setitem__("n", called["n"] + 1))
    imagegen.synthesize_images(out, key="sk-x")
    assert called["n"] == 0          # free tier -> no generation

def test_synthesize_generates_and_fills_image(tmp_path, monkeypatch):
    out = _board(tmp_path, source="openai", provider="openai")
    def fake_gen(prompt, path, key, size, quality, model=None, refs=()):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        from PIL import Image
        Image.new("RGB", (64, 36), (40, 40, 40)).save(path)       # a real (small) PNG: its pixels are read now
    monkeypatch.setattr(imagegen, "generate", fake_gen)
    d = imagegen.synthesize_images(out, key="sk-x", date="2026-06-19")
    s = d["slides"][0]
    assert s["image"] and s["image"].startswith(".assets/") and s["image"].endswith(".png")
    assert os.path.exists(os.path.join(out, s["image"]))

def _board_aspect(tmp_path, aspect, image_size=None):
    out = tmp_path / f"proj_{aspect.replace(':','x')}"; os.makedirs(out, exist_ok=True)
    meta = {"image_source": "openai", "image_provider": "openai", "image_quality": "medium", "aspect": aspect,
            "image_budget": 5.0}
    if image_size is not None:
        meta["image_size"] = image_size
    d = sb.new_storyboard(meta)
    s = sb.new_slide(1, None); s["image"] = None; s["image_prompt"] = "a generic rocket"; s["image_tag"] = "broll"
    s["narration"] = "intro"
    d["slides"] = [s]
    sb.save(d, os.path.join(out, "storyboard.json"))
    return str(out)

def test_image_size_defaults_from_aspect(tmp_path, monkeypatch):
    seen = {}
    def fake_gen(prompt, path, key, size, quality, model=None, refs=()):
        seen["size"] = size
        os.makedirs(os.path.dirname(path), exist_ok=True)
        from PIL import Image
        Image.new("RGB", (64, 36), (40, 40, 40)).save(path)       # a real (small) PNG: its pixels are read now
    monkeypatch.setattr(imagegen, "generate", fake_gen)
    imagegen.synthesize_images(_board_aspect(tmp_path, "9:16"), key="sk-x")   # no explicit size
    assert seen["size"] == "1024x1536"                                        # -> portrait default
    imagegen.synthesize_images(_board_aspect(tmp_path, "16:9"), key="sk-x")
    assert seen["size"] == "1536x1024"                                        # -> landscape default

def test_image_size_explicit_overrides_aspect(tmp_path, monkeypatch):
    seen = {}
    def fake_gen(prompt, path, key, size, quality, model=None, refs=()):
        seen["size"] = size
        os.makedirs(os.path.dirname(path), exist_ok=True)
        from PIL import Image
        Image.new("RGB", (64, 36), (40, 40, 40)).save(path)       # a real (small) PNG: its pixels are read now
    monkeypatch.setattr(imagegen, "generate", fake_gen)
    imagegen.synthesize_images(_board_aspect(tmp_path, "9:16", image_size="1024x1024"), key="sk-x")
    assert seen["size"] == "1024x1024"                                        # explicit wins over aspect

def _soft_board(tmp_path, prompts=None):
    out = tmp_path / "proj_soft"; os.makedirs(out, exist_ok=True)
    meta = {"image_source": "openai", "image_provider": "openai", "image_quality": "medium", "image_size": "1536x1024",
            "image_budget": 5.0}
    if prompts is not None:
        meta["soft_texture_prompts"] = prompts
    d = sb.new_storyboard(meta)
    s = sb.new_slide(1, None); s["image"] = None; s["narration"] = "intro"
    d["slides"] = [s]
    sb.save(d, os.path.join(out, "storyboard.json"))
    return str(out)

def test_soft_textures_populate_meta_and_cache(tmp_path, monkeypatch):
    calls = {"n": 0}
    def fake_gen(prompt, path, key, size, quality, model=None, refs=()):
        calls["n"] += 1
        os.makedirs(os.path.dirname(path), exist_ok=True)
        from PIL import Image
        Image.new("RGB", (64, 36), (40, 40, 40)).save(path)       # a real (small) PNG: its pixels are read now
    monkeypatch.setattr(imagegen, "generate", fake_gen)
    out = _soft_board(tmp_path, prompts=["a foggy skyline", "frost on glass"])
    d = imagegen.synthesize_images(out, key="sk-x")
    assert len(d["meta"]["soft_textures"]) == 2 and calls["n"] == 2
    for rel in d["meta"]["soft_textures"]:
        assert os.path.exists(os.path.join(out, rel))
    d2 = imagegen.synthesize_images(out, key="sk-x")           # idempotent — cache hit, no new calls
    assert calls["n"] == 2 and len(d2["meta"]["soft_textures"]) == 2

def test_soft_textures_absent_prompts_noop(tmp_path, monkeypatch):
    calls = {"n": 0}
    monkeypatch.setattr(imagegen, "generate", lambda *a, **k: calls.__setitem__("n", calls["n"] + 1))
    out = _soft_board(tmp_path, prompts=None)
    d = imagegen.synthesize_images(out, key="sk-x")
    assert calls["n"] == 0 and d["meta"].get("soft_textures") == []   # attempted-none, distinguishable from unset

def test_synthesize_uses_cache_skips_api(tmp_path, monkeypatch):
    out = _board(tmp_path, source="openai", provider="openai")
    # pre-create the cache file so generate must NOT be called
    cp = imagegen._cache_path(out, "a generic rocket", imagegen.DEFAULT_MODEL, "1536x1024", "medium")
    os.makedirs(os.path.dirname(cp), exist_ok=True); open(cp, "wb").write(b"\x89PNG")
    called = {"n": 0}
    monkeypatch.setattr(imagegen, "generate", lambda *a, **k: called.__setitem__("n", called["n"] + 1))
    d = imagegen.synthesize_images(out, key="sk-x")
    assert called["n"] == 0 and d["slides"][0]["image"].endswith(".png")

def test_synthesize_no_key_falls_back(tmp_path, monkeypatch):
    out = _board(tmp_path, source="openai", provider="openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(imagegen, "_read_key_file", lambda: None)  # mock to prevent reading ~/.openai_key
    d = imagegen.synthesize_images(out, key=None)   # no key -> generate raises -> caught
    assert d["slides"][0]["image"] is None           # left for free-tier fallback, no crash

def _valid_png(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", (8, 8), (10, 20, 30)).save(path)

def test_codex_available(monkeypatch):
    monkeypatch.setattr(imagegen.shutil, "which", lambda n: "/usr/bin/codex" if n == "codex" else None)
    assert imagegen._codex_available() is True
    monkeypatch.setattr(imagegen.shutil, "which", lambda n: None)
    assert imagegen._codex_available() is False

def test_generate_codex_builds_command_and_validates(tmp_path, monkeypatch):
    out = str(tmp_path / ".assets" / "x.png")
    monkeypatch.setattr(imagegen.shutil, "which", lambda n: "/usr/bin/codex")
    cap = {}
    def fake_run(cmd, **kw):
        cap["cmd"] = cmd; cap["kw"] = kw
        _valid_png(out)                       # simulate codex producing the image
    monkeypatch.setattr(imagegen.subprocess, "run", fake_run)
    imagegen._generate_codex("a generic rocket", out, "1536x1024", "medium")
    cmd = cap["cmd"]
    assert cmd[0] == "/usr/bin/codex" and cmd[1] == "exec"
    assert "--skip-git-repo-check" in cmd and "workspace-write" in cmd and "-C" in cmd
    assert out in cmd[-1] and "a generic rocket" in cmd[-1]
    assert all(("Bearer" not in str(c)) and ("sk-" not in str(c)) for c in cmd)   # no key anywhere
    assert cap["kw"].get("capture_output") is True and cap["kw"].get("timeout") == 600
    assert os.path.exists(out)

from PIL import UnidentifiedImageError  # noqa: E402
def test_generate_codex_raises_when_no_image(tmp_path, monkeypatch):
    monkeypatch.setattr(imagegen.shutil, "which", lambda n: "/usr/bin/codex")
    monkeypatch.setattr(imagegen.subprocess, "run", lambda cmd, **kw: None)   # writes nothing
    with pytest.raises(RuntimeError):
        imagegen._generate_codex("x", str(tmp_path / ".assets" / "y.png"))


def test_synthesize_auto_prefers_codex_no_key(tmp_path, monkeypatch):
    out = _board(tmp_path, source="openai", provider="auto")
    monkeypatch.setattr(imagegen, "_codex_available", lambda: True)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    codex_calls = []; openai_calls = []
    monkeypatch.setattr(imagegen, "_generate_codex",
        lambda prompt, cp, size, quality: (codex_calls.append(cp), _valid_png(cp)))
    monkeypatch.setattr(imagegen, "generate", lambda *a, **k: openai_calls.append(a))
    d = imagegen.synthesize_images(out, key=None)
    assert len(codex_calls) == 1 and len(openai_calls) == 0     # codex used, no key
    img = d["slides"][0]["image"]
    assert img and "codex" in open(os.path.join(out, img[:-4] + ".json")).read()   # provider in manifest

def test_synthesize_auto_falls_to_openai_when_no_codex(tmp_path, monkeypatch):
    out = _board(tmp_path, source="openai", provider="auto")
    monkeypatch.setattr(imagegen, "_codex_available", lambda: False)
    calls = []
    monkeypatch.setattr(imagegen, "generate",
        lambda prompt, cp, key, size, quality, model=None, refs=(): (calls.append(key), _valid_png(cp)))
    imagegen.synthesize_images(out, key="sk-test")
    assert calls == ["sk-test"]                                   # the paid API path, under the board's budget

def test_synthesize_codex_cache_path_distinct(tmp_path):
    # codex (model 'codex') and openai (DEFAULT_MODEL) hash to different cache files
    a = imagegen._cache_path(str(tmp_path), "p", "codex", "1536x1024", "medium")
    b = imagegen._cache_path(str(tmp_path), "p", imagegen.DEFAULT_MODEL, "1536x1024", "medium")
    assert a != b


def test_apply_style_noop_and_structure():
    # no meta.style_preamble → the subject, then the faithfulness tail all the same (it is not the style's: without it
    # a prompt went out with no "no text" clause — audit 2026-11-15)
    p = "a coral reef from above, calm water"
    plain = imagegen._apply_style(p, {})
    assert plain.startswith(p) and "no text, no letters" in plain and "visual style" not in plain
    # with a preamble → subject first, style middle, faithfulness tail ALWAYS last
    styled = imagegen._apply_style(p, {"style_preamble": "risograph spot-ink print, halftone, matte"})
    assert styled.startswith(p) and "risograph" in styled
    assert styled.rstrip().endswith("the style treats the atmosphere, never the data.")
    assert "no text, no letters, no numbers, no logos" in styled


def test_an_image_made_before_the_tail_is_kept_not_redrawn(tmp_path):
    """A film with no preamble has images cached under its raw prompts; the tail must not redraw them."""
    raw = "a coral reef from above, calm water"
    old = imagegen._cache_path(str(tmp_path), raw, "codex", "1536x1024", "high")
    os.makedirs(os.path.dirname(old), exist_ok=True)
    open(old, "wb").write(b"png")
    prompt, cp = imagegen._styled_cached(str(tmp_path), raw, {}, "codex", "1536x1024", "high")
    assert (prompt, cp) == (raw, old)
    fresh, cp2 = imagegen._styled_cached(str(tmp_path), "a quiet harbour at dawn", {}, "codex", "1536x1024", "high")
    assert "no text" in fresh and cp2 != old


def test_the_record_holds_the_pixels_received_and_says_when_they_are_short(tmp_path, monkeypatch, capsys):
    """Codex ignores the size asked (1672 x 941 is its commonest answer): the record keeps the real pixels and a plate
    narrower than the frame is said, so the move is planned from what exists."""
    out = _board(tmp_path, source="openai", provider="openai")
    def fake_gen(prompt, path, key, size, quality, model=None, refs=()):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        from PIL import Image
        Image.new("RGB", (1672, 941), (40, 40, 40)).save(path)
    monkeypatch.setattr(imagegen, "generate", fake_gen)
    d = imagegen.synthesize_images(out, key="sk-x", date="2026-06-19")
    rec = json.load(open(os.path.join(out, d["slides"][0]["image"])[:-4] + ".json"))
    assert rec["pixels"] == [1672, 941]
    assert "magnified 1.15x" in capsys.readouterr().out


# ── 2026-12-18 pilot: Codex hit its usage limit and imagegen showed a bare CalledProcessError; the paid API had no cap ──
_LIMIT = (b"OpenAI Codex v0.1\n--------\nERROR: You've hit your usage limit. Upgrade to Plus to continue using Codex "
          b"(https://chatgpt.com/explore/plus), or try again at Jan 11th, 2027 9:14 AM.\n")


def test_a_codex_usage_limit_is_one_line_naming_the_reset(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setattr(imagegen.shutil, "which", lambda n: "/usr/bin/codex")
    def fake_run(cmd, **kw):
        raise subprocess.CalledProcessError(1, cmd, output=b"", stderr=_LIMIT)
    monkeypatch.setattr(imagegen.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError) as e:
        imagegen._generate_codex("x", str(tmp_path / ".assets" / "y.png"))
    msg = str(e.value)
    assert "usage limit" in msg and "Jan 11th, 2027 9:14 AM" in msg and "\n" not in msg
    assert "CalledProcessError" not in msg and "returned non-zero" not in msg


def test_any_other_codex_failure_names_its_error_line(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setattr(imagegen.shutil, "which", lambda n: "/usr/bin/codex")
    def fake_run(cmd, **kw):
        raise subprocess.CalledProcessError(1, cmd, output=b"banner\nERROR: stream disconnected\n", stderr=b"")
    monkeypatch.setattr(imagegen.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="stream disconnected"):
        imagegen._generate_codex("x", str(tmp_path / ".assets" / "y.png"))


def test_codex_gets_the_references_attached(tmp_path, monkeypatch):
    out = str(tmp_path / ".assets" / "x.png")
    ref = str(tmp_path / "ref.png"); _valid_png(ref)
    monkeypatch.setattr(imagegen.shutil, "which", lambda n: "/usr/bin/codex")
    cap = {}
    monkeypatch.setattr(imagegen.subprocess, "run", lambda cmd, **kw: (cap.update(cmd=cmd), _valid_png(out)))
    imagegen._generate_codex("a scanner", out, refs=[ref])
    cmd = cap["cmd"]
    assert cmd[cmd.index("-i") + 1] == ref and "a scanner" in cmd[-1] and cmd[-2] == "--"


def _api(monkeypatch, usage, seen=None):
    """A fake requests module answering both endpoints with a real PNG of the size asked and `usage`."""
    import io
    class _Resp:
        def __init__(self, size):
            w, h = map(int, size.split("x")); buf = io.BytesIO(); Image.new("RGB", (w, h)).save(buf, "PNG")
            self.b64 = base64.b64encode(buf.getvalue()).decode()
        def raise_for_status(self): pass
        def json(self): return {"data": [{"b64_json": self.b64}], "usage": usage}
    fake = types.ModuleType("requests")
    def post(url, headers=None, json=None, data=None, files=None, timeout=None):
        body = json if json is not None else data
        if seen is not None:
            seen.append({"url": url, "body": body, "files": files})
        return _Resp(body["size"])
    fake.post = post
    monkeypatch.setitem(sys.modules, "requests", fake)


_USAGE = {"input_tokens": 270, "input_tokens_details": {"image_tokens": 0, "text_tokens": 270},
          "output_tokens": 5650}


def test_the_paid_api_draws_2k_records_its_cost_and_keeps_a_ledger(tmp_path, monkeypatch):
    film = tmp_path / "film"; (film / "design" / "targets").mkdir(parents=True)
    (film / "brief.json").write_text("{}")
    seen = []
    _api(monkeypatch, _USAGE, seen)
    out = str(film / "design" / "targets" / "b03.png")
    imagegen.one("a scanner bore", out, key="sk-x", budget=0.40)
    assert seen[0]["url"] == imagegen.API_URL and seen[0]["body"]["size"] == "2048x1152"
    assert Image.open(out).size == (2048, 1152)
    rows = [json.loads(l) for l in open(film / ".assets" / imagegen.LEDGER)]
    assert len(rows) == 1 and rows[0]["usd"] == pytest.approx(5650 * 30e-6 + 270 * 5e-6, abs=1e-4)
    rec = json.load(open(rows[0]["record"]))
    assert rec["usage"] == _USAGE and rec["usd"] == rows[0]["usd"] and rec["pixels"] == [2048, 1152]


def test_a_call_that_would_pass_the_budget_is_refused_before_it_is_made(tmp_path, monkeypatch):
    film = tmp_path / "film"; film.mkdir(); (film / "brief.json").write_text("{}")
    seen = []
    _api(monkeypatch, _USAGE, seen)
    imagegen.one("first", str(film / "a.png"), key="sk-x", budget=0.40)
    with pytest.raises(RuntimeError, match="ask the user"):
        imagegen.one("second", str(film / "b.png"), key="sk-x", budget=0.30)
    assert len(seen) == 1 and not os.path.exists(film / "b.png")


def test_a_reference_goes_to_the_edits_endpoint(tmp_path, monkeypatch):
    ref = str(tmp_path / "frame.png"); _valid_png(ref)
    (tmp_path / "brief.json").write_text("{}")                    # a paid call books against a film
    seen = []
    _api(monkeypatch, _USAGE, seen)
    imagegen.one("keep this subject", str(tmp_path / "t.png"), key="sk-x", budget=1.0, refs=[ref])
    assert seen[0]["url"] == imagegen.EDITS_URL
    assert [f[0] for f in seen[0]["files"]] == ["image[]"] and seen[0]["body"]["size"] == "2048x1152"


def test_the_paid_api_needs_a_budget(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["imagegen", "--prompt", "x", "--out", str(tmp_path / "x.png"), "--key", "sk-x"])
    with pytest.raises(SystemExit):
        imagegen.main()
    assert "--budget" in capsys.readouterr().err


def test_codex_keeps_its_size_and_the_cli_prints_a_failure_as_one_line(tmp_path, monkeypatch, capsys):
    seen = {}
    def fake_codex(prompt, cp, size="1536x1024", quality="medium", refs=()):
        seen["size"] = size
        raise RuntimeError("Codex usage limit reached (resets Jan 11th, 2027 9:14 AM)")
    monkeypatch.setattr(imagegen, "_generate_codex", fake_codex)
    monkeypatch.setattr(sys, "argv", ["imagegen", "--prompt", "x", "--out", str(tmp_path / "x.png")])
    with pytest.raises(SystemExit) as e:
        imagegen.main()
    assert seen["size"] == "1536x1024" and "Jan 11th" in str(e.value) and "Traceback" not in str(e.value)


def _two_slide_board(tmp_path, **meta_extra):
    out = _board(tmp_path, source="openai", provider="openai")
    p = os.path.join(out, "storyboard.json"); d = sb.load(p)
    d["meta"].pop("image_budget")
    d["meta"].update(meta_extra)
    s = sb.new_slide(2, None); s["image"] = None; s["image_prompt"] = "a generic launch pad"; s["image_tag"] = "broll"
    s["narration"] = "two"; d["slides"].append(s)
    sb.save(d, p)
    return out


def test_the_storyboard_s_paid_images_need_the_budget_the_user_approved(tmp_path, monkeypatch, capsys):
    # the storyboard path read ~/.openai_key on its own and paid with no cap (2026-12-18): no meta.image_budget, no call
    out = _two_slide_board(tmp_path)
    calls = []
    monkeypatch.setattr(imagegen, "generate", lambda *a, **k: calls.append(a))
    d = imagegen.synthesize_images(out, key="sk-x")
    assert calls == [] and all(s["image"] is None for s in d["slides"])
    assert "image_budget" in capsys.readouterr().out


def test_the_storyboard_s_paid_images_keep_the_ledger_and_stop_at_the_budget(tmp_path, monkeypatch, capsys):
    out = _two_slide_board(tmp_path, image_budget=0.05)        # one medium 1536x1024 call (~$0.04) fits, two do not
    calls = []
    def fake_gen(prompt, path, key, size, quality, model=None, refs=()):
        calls.append(path); _valid_png(path)
    monkeypatch.setattr(imagegen, "generate", fake_gen)
    d = imagegen.synthesize_images(out, key="sk-x")
    assert len(calls) == 1 and sum(1 for s in d["slides"] if s["image"]) == 1
    rows = [json.loads(l) for l in open(os.path.join(out, ".assets", imagegen.LEDGER))]
    assert len(rows) == 1
    rec = json.load(open(rows[0]["record"]))
    assert rec["usd"] == rows[0]["usd"] and rec["tag"] == "broll"       # the storyboard's record keeps the cost
    assert "ask the user" in capsys.readouterr().out


def test_the_budget_is_per_film_not_per_folder(tmp_path, monkeypatch):
    # audit 2026-12-18: outputs with no brief.json above them each got a fresh $0 ledger; three $0.17 calls booked
    # $0.51 against one $0.40 approval. A paid call resolves the film's root or an explicit ledger, or refuses.
    monkeypatch.setattr(imagegen, "_read_key_file", lambda: (_ for _ in ()).throw(AssertionError("no real key")))
    film = tmp_path / "film"; (film / "keyframes").mkdir(parents=True); (film / "brief.json").write_text("{}")
    seen = []
    _api(monkeypatch, _USAGE, seen)
    imagegen.one("a", str(film / "keyframes" / "a.png"), key="FAKE", budget=0.40)
    # the same film's design targets saved beside the film folder: no film root above them, no ledger named
    with pytest.raises(RuntimeError, match="no film"):
        imagegen.one("d", str(tmp_path / "design_targets" / "d.png"), key="FAKE", budget=0.40)
    assert len(seen) == 1 and not os.path.exists(tmp_path / "design_targets" / "d.png")
    # named, they book against the film's one ledger, and the approval holds across folders
    led = str(film / ".assets" / imagegen.LEDGER)
    with pytest.raises(RuntimeError, match="ask the user"):
        imagegen.one("e", str(tmp_path / "design_targets" / "e.png"), key="FAKE", budget=0.30, ledger=led)
    assert len(seen) == 1
    imagegen.one("e", str(tmp_path / "design_targets" / "e.png"), key="FAKE", budget=0.60, ledger=led)
    rows = [json.loads(l) for l in open(led)]
    assert len(rows) == 2 and sum(r["usd"] for r in rows) <= 0.60
    # not built for: a scratch folder ten levels down with no film anywhere above, and the CLI's --ledger
    deep = tmp_path.joinpath(*"abcdefghij")
    with pytest.raises(RuntimeError, match="no film"):
        imagegen.one("s", str(deep / "s.png"), key="FAKE", budget=5.0)
    monkeypatch.setattr(sys, "argv", ["imagegen", "--prompt", "t", "--out", str(deep / "t.png"), "--key", "FAKE",
                                      "--budget", "0.45", "--ledger", led])
    with pytest.raises(SystemExit, match="ask the user"):
        imagegen.main()
    assert len(seen) == 2
