"""VoxCPM2 — the local, offline voice (MLX on Apple Silicon): the default when it is ready, one voice per film.

The engine is faked here (a stand-in `mlx_audio` / `mlx.core`): the tests never load the 3.2 GB model and never need
mlx-audio installed. What they hold: the spec; the default (VoxCPM2 when ready, else edge, with the reason printed);
the refusals (not Apple Silicon, mlx-audio missing, model missing) naming the command that fixes each; every line
spoken from the SAME reference clip and seed, the model loaded once; the clip and its words where voice_assemble reads
them; the voice recorded in the script so a re-voiced line matches; the text never sent to the online edge voice."""
import importlib.machinery
import json
import os
import sys
import types

import numpy as np
import pytest

import say
import script_audition
import tts
import word_align

ZH = "地球的半径是六千三百多公里。"


# ---------- fakes ----------

class _FakeModel:
    def __init__(self, log):
        self.log = log

    def generate(self, text, **kw):
        self.log["generate"].append(dict(kw, text=text, seed=self.log["seed"][-1] if self.log["seed"] else None))
        n = 4800 + 48 * len(text)
        audio = (0.3 * np.sin(np.arange(n) / 9.0)).astype(np.float32)
        yield types.SimpleNamespace(audio=audio, sample_rate=48000, audio_duration="00:00:00.100")


@pytest.fixture
def engine(monkeypatch, tmp_path):
    """A ready VoxCPM2: Apple Silicon, a fake mlx-audio importable, the model in a fake HF cache, local timings."""
    log = {"load": [], "generate": [], "seed": []}
    hub = tmp_path / "hub"
    snap = hub / "models--mlx-community--VoxCPM2-8bit" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "config.json").write_text("{}")
    (snap / "model.safetensors").write_text("x")
    (hub / "models--mlx-community--VoxCPM2-8bit" / "refs").mkdir()
    (hub / "models--mlx-community--VoxCPM2-8bit" / "refs" / "main").write_text("abc")
    wsnap = hub / "models--Systran--faster-whisper-small" / "snapshots" / "w1"
    wsnap.mkdir(parents=True)
    (wsnap / "model.bin").write_text("x")
    monkeypatch.setenv("HF_HUB_CACHE", str(hub))
    monkeypatch.delenv("TTV_VOXCPM_MODEL", raising=False)
    monkeypatch.setattr(tts.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(tts.sys, "platform", "darwin")

    def load_model(path, **kw):
        log["load"].append(path)
        return _FakeModel(log)

    pkg = types.ModuleType("mlx_audio"); pkg.__spec__ = importlib.machinery.ModuleSpec("mlx_audio", None)
    sub = types.ModuleType("mlx_audio.tts")
    utils = types.ModuleType("mlx_audio.tts.utils"); utils.load_model = load_model
    mlx = types.ModuleType("mlx"); core = types.ModuleType("mlx.core")
    core.random = types.SimpleNamespace(seed=lambda s: log["seed"].append(s))
    for name, mod in (("mlx_audio", pkg), ("mlx_audio.tts", sub), ("mlx_audio.tts.utils", utils),
                      ("mlx", mlx), ("mlx.core", core)):
        monkeypatch.setitem(sys.modules, name, mod)
    real_have = tts._have_module
    monkeypatch.setattr(tts, "_have_module", lambda m: True if m in ("mlx_audio", "faster_whisper") else real_have(m))
    monkeypatch.setattr(tts, "_VOXCPM_MODEL", {})
    monkeypatch.setattr(tts, "_have_edge", lambda: True)

    def heard(target, language, model_dir, prompt=None):     # the local recogniser hears the line as written
        chars = [c for c in prompt if word_align._n(c)]
        return [(c, 0.1 * i, 0.1 * i + 0.1) for i, c in enumerate(chars)]
    monkeypatch.setattr(word_align, "_hear", heard)
    monkeypatch.setattr(tts, "align_words_from_edge",
                        lambda *a, **k: pytest.fail("a VoxCPM2 line was sent to the online edge voice for timings"))
    log["snap"] = str(snap)
    return log


# ---------- spec ----------

def test_spec_forms():
    assert tts._resolve_voice({"voice": "voxcpm", "language": "zh"}) == "voxcpm:auto"
    assert tts._provider("voxcpm:ref=me.wav") == ("voxcpm", "ref=me.wav")
    assert tts.voxcpm_parse("auto") == ("auto", None)
    assert tts.voxcpm_parse("ref=voice/me.wav") == ("ref", "voice/me.wav")
    assert tts.voxcpm_parse("design=A calm adult male narrator") == ("design", "A calm adult male narrator")
    with pytest.raises(ValueError, match="voxcpm"):
        tts.voxcpm_parse("Xiaoxiao")
    with pytest.raises(ValueError):
        tts.voxcpm_parse("ref=")


# ---------- readiness and the default ----------

def test_ready_picks_voxcpm_and_says_so(engine, capsys):
    prov, name, lang, _ = tts.film_voice({"voice": "auto"}, [{"narration": ZH}])
    assert (prov, name, lang) == ("voxcpm", "auto", "zh")
    assert "VoxCPM2" in capsys.readouterr().out


def test_ready_check_loads_nothing(engine):
    assert tts.voxcpm_status()[1] is None
    assert engine["load"] == [] and engine["generate"] == []


@pytest.mark.parametrize("break_it, why", [
    ("machine", "not Apple Silicon"),
    ("mlx", "python3 -m pip install mlx-audio"),
    ("model", "hf download mlx-community/VoxCPM2-8bit"),
    ("whisper", "faster-whisper"),
])
def test_not_ready_falls_back_to_edge_with_the_reason(engine, monkeypatch, capsys, break_it, why):
    if break_it == "machine":
        monkeypatch.setattr(tts.platform, "machine", lambda: "x86_64")
    elif break_it == "mlx":
        monkeypatch.setattr(tts, "_have_module", lambda m: m != "mlx_audio")
    elif break_it == "model":
        import shutil
        shutil.rmtree(engine["snap"])
    else:
        monkeypatch.setattr(tts, "_have_module", lambda m: m != "faster_whisper")
    prov, name, _l, _ = tts.film_voice({"voice": "auto"}, [{"narration": ZH}])
    assert (prov, name) == ("edge", "zh-CN-XiaoxiaoNeural")
    out = capsys.readouterr().out
    assert "VoxCPM2 not ready" in out and why in out and "using edge" in out


def test_explicit_voice_wins_over_a_ready_voxcpm(engine):
    assert tts.film_voice({"voice": "edge:zh-CN-YunyangNeural"}, [{"narration": ZH}])[:2] == ("edge", "zh-CN-YunyangNeural")
    assert tts.film_voice({"voice": "say:Tingting"}, [{"narration": ZH}])[0] == "say"


def test_explicit_voxcpm_on_a_machine_that_cannot_refuses_with_the_command(engine, monkeypatch):
    monkeypatch.setenv("TTV_VOXCPM_MODEL", "/nonexistent/VoxCPM2-8bit")
    with pytest.raises(ValueError, match="model missing"):
        tts.film_voice({"voice": "voxcpm"}, [{"narration": ZH}])
    monkeypatch.setattr(tts.platform, "machine", lambda: "x86_64")
    with pytest.raises(ValueError, match="not Apple Silicon"):
        tts.film_voice({"voice": "voxcpm:ref=me.wav"}, [{"narration": ZH}])


def test_default_is_unchanged_when_voxcpm_is_absent(monkeypatch):
    """The suite's own default (conftest): no VoxCPM2 model, so the voice is edge's, as before."""
    monkeypatch.setattr(tts, "_have_edge", lambda: True)
    assert tts.film_voice({"voice": "auto"}, [{"narration": ZH}])[:2] == ("edge", "zh-CN-XiaoxiaoNeural")
    assert tts.film_voice({"voice": "auto", "language": "en"}, [])[:2] == ("edge", "en-US-EmmaNeural")


# ---------- one voice for the film ----------

def _script(tmp_path, voice=None):
    sc = {"language": "zh", "sequences": [{"name": "hook", "lines": [{"id": "L01", "text": ZH}, {"id": "L02", "text": "它的中心比太阳表面还热。"}]},
                                          {"name": "close", "lines": [{"id": "L03", "text": "记住这一点。"}]}]}
    if voice:
        sc["voice"] = voice
    (tmp_path / "script.json").write_text(json.dumps(sc, ensure_ascii=False), encoding="utf-8")
    return tmp_path / "script.json"


def test_every_line_is_spoken_from_one_reference_and_seed_with_the_model_loaded_once(engine, tmp_path):
    sp = _script(tmp_path)
    assert say.main(["--lines", str(sp), "--out-dir", str(tmp_path / "voice")]) == 0
    gens = engine["generate"]
    anchor, lines = gens[0], gens[1:]
    assert anchor.get("instruct") and not anchor.get("ref_audio")          # the voice is designed ONCE...
    assert len(lines) == 3
    refs = {g["ref_audio"] for g in lines}
    assert len(refs) == 1 and os.path.isfile(refs.pop())                  # ...and every line cloned from that clip
    assert all(not g.get("instruct") for g in lines)
    assert {g["seed"] for g in gens} == {tts.VOXCPM_SEED}
    assert len(engine["load"]) == 1 and str(engine["load"][0]) == engine["snap"]   # a local path: nothing to download
    assert os.environ.get("HF_HUB_OFFLINE") == "1"


def test_clips_and_words_land_where_voice_assemble_reads_them(engine, tmp_path):
    import voice_assemble
    sp = _script(tmp_path)
    say.main(["--lines", str(sp), "--out-dir", str(tmp_path / "voice")])
    for lid in ("L01", "L02", "L03"):
        assert (tmp_path / "voice" / ("%s.mp3" % lid)).stat().st_size > 0
        words = json.load(open(tmp_path / "voice" / ("%s.words.json" % lid), encoding="utf-8"))
        assert words and all("w" in w and "t" in w for w in words)
    tl = voice_assemble.assemble(str(tmp_path))
    assert [ln["id"] for ln in tl["lines"]] == ["L01", "L02", "L03"]
    assert "".join(w["w"] for w in tl["lines"][0]["words"]) == ZH.rstrip("。")


def test_the_voice_is_recorded_and_a_re_voiced_line_reuses_it(engine, tmp_path):
    sp = _script(tmp_path)
    say.main(["--lines", str(sp), "--out-dir", str(tmp_path / "voice")])
    recorded = json.load(open(sp, encoding="utf-8"))["voice"]
    assert recorded.startswith("voxcpm:ref=") and not os.path.isabs(recorded.split("=", 1)[1])
    first_ref = engine["generate"][1]["ref_audio"]
    engine["generate"].clear()
    say.main(["--lines", str(sp), "--out-dir", str(tmp_path / "voice")])          # the edit: voiced again
    assert all(not g.get("instruct") for g in engine["generate"])                # no new voice designed
    assert {g["ref_audio"] for g in engine["generate"]} == {first_ref}


def test_the_audition_records_the_voice_the_film_then_uses(engine, tmp_path):
    _script(tmp_path)
    out, _picked, voice = script_audition.audition(str(tmp_path))
    assert os.path.getsize(out) > 0
    assert voice.startswith("voxcpm:ref=")
    assert json.load(open(tmp_path / "script.json", encoding="utf-8"))["voice"] == voice
    engine["generate"].clear()
    say.main(["--lines", str(tmp_path / "script.json"), "--out-dir", str(tmp_path / "voice")])
    assert all(not g.get("instruct") for g in engine["generate"])                # the lines are the auditioned voice


def test_a_missing_recorded_reference_stops_rather_than_inventing_a_new_voice(engine, tmp_path):
    sp = _script(tmp_path, voice="voxcpm:ref=gone.wav")
    with pytest.raises(SystemExit, match="gone.wav"):
        say.main(["--lines", str(sp), "--out-dir", str(tmp_path / "voice")])


def test_speak_refuses_an_unanchored_voxcpm_voice(engine, tmp_path):
    with pytest.raises(ValueError, match="one voice"):
        tts.speak(ZH, str(tmp_path / "x.mp3"), {"language": "zh"}, "voxcpm", "auto")


def test_storyboard_path_records_the_voice_and_aligns_locally(engine, tmp_path, monkeypatch):
    import storyboard as sb
    data = sb.new_storyboard()
    data["meta"].update({"voice": "auto", "language": "zh"})
    data["slides"] = [sb.new_slide(1, "frames/01.png", ZH)]
    sb.save(data, str(tmp_path / "storyboard.json"))
    monkeypatch.setattr(tts, "_master", lambda *a, **k: None)
    monkeypatch.setattr(tts, "_music_stage", lambda *a, **k: None)
    tts.synthesize(str(tmp_path))
    out = sb.load(str(tmp_path / "storyboard.json"))
    assert out["meta"]["voice"].startswith("voxcpm:ref=")
    assert (tmp_path / "audio" / "01.words.json").exists()


# ---------- local timings ----------

def test_local_timings_carry_the_recognisers_times_onto_the_written_words(monkeypatch):
    monkeypatch.setattr(word_align, "_hear", lambda t, l, m, prompt=None: [
        ("Hello", 0.20, 0.50), ("world", 0.60, 0.90), ("again", 1.00, 1.30)])
    assert word_align.from_recogniser("Hello, world again.", "x.mp3", "en", "/m") == [
        {"w": "Hello", "t": 0.2}, {"w": "world", "t": 0.6}, {"w": "again", "t": 1.0}]
    # a Chinese line: one token per character, times read inside the heard words
    monkeypatch.setattr(word_align, "_hear", lambda t, l, m, prompt=None: [("地球", 0.0, 0.4), ("半径", 0.4, 0.8)])
    w = word_align.from_recogniser("地球的半径", "x.mp3", "zh", "/m")
    assert [x["w"] for x in w] == list("地球的半径")
    assert [x["t"] for x in w] == sorted(x["t"] for x in w) and w[0]["t"] == 0.0 and w[3]["t"] == 0.4


def test_local_timings_refuse_a_clip_that_does_not_say_the_line(monkeypatch):
    monkeypatch.setattr(word_align, "_hear", lambda t, l, m, prompt=None: [("completely", 0.1, 0.5), ("different", 0.6, 1.0)])
    with pytest.raises(ValueError, match="does not say"):
        word_align.from_recogniser("Hello world again", "x.mp3", "en", "/m")


def test_doctor_lists_voxcpm():
    import doctor
    assert any(c[0] == "VoxCPM2" for c in doctor.CHECKS)


def test_voice_compare_writes_one_file_per_engine_and_the_text(engine, tmp_path, monkeypatch):
    import subprocess as sp
    import voice_compare
    spoken = []

    def fake_edge(text, out, voice, rate="+0%"):
        spoken.append(voice)
        sp.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=0.5", out], check=True)
    monkeypatch.setattr(tts, "_edge", fake_edge)
    lines = [ZH, "记住这一点。"]
    out = voice_compare.compare(lines, str(tmp_path / "cmp"))
    assert [os.path.basename(p) for p in out] == ["edge.wav", "voxcpm.wav"] and all(os.path.getsize(p) for p in out)
    assert spoken == ["zh-CN-XiaoxiaoNeural"] * 2
    assert len({g["ref_audio"] for g in engine["generate"][1:]}) == 1
    txt = (tmp_path / "cmp" / "text.txt").read_text(encoding="utf-8")
    assert ZH in txt and "edge:zh-CN-XiaoxiaoNeural" in txt and "VoxCPM2" in txt
