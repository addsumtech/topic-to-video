"""VoxCPM2 — the local, offline voice (MLX on Apple Silicon): the default when it is ready, one voice per film.

The engine is faked here (a stand-in `mlx_audio` / `mlx.core`): the tests never load the 3.2 GB model and never need
mlx-audio installed. What they hold: the spec; the default (VoxCPM2 when ready, else edge, with the reason printed);
the refusals (not Apple Silicon, mlx-audio missing, model missing) naming the command that fixes each; every line
spoken from the SAME reference clip and seed, the model loaded once; the clip and its words where voice_assemble reads
them; the voice recorded in the script so a re-voiced line matches; the text never sent to the online edge voice."""
import json
import os
import subprocess
import sys
import types

import numpy as np
import pytest

import say
import script_audition
import tts
import voice_cast

ZH = "地球的半径是六千三百多公里。"
REAL_ALIGNER_STATUS = tts.aligner_status


# ---------- fakes ----------
# The engine is faked at its real boundary: a fake venv whose `python` runs the real scripts/voxcpm_worker.py against a
# stand-in `mlx_audio` / `mlx.core` that log every load, seed and generate call to a file.

_FAKE_UTILS = r"""
import json, os
import numpy as np
from mlx.core import random as _r

def _log(**kw):
    with open(os.environ["FAKE_VOXCPM_LOG"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(kw, ensure_ascii=False) + "\n")

class _Res:
    def __init__(self, n, hz):
        self.audio = (0.3 * np.sin(2 * np.pi * hz * np.arange(n) / 48000)).astype(np.float32)
        self.sample_rate = 48000

class _Model:
    # a voice of a known pitch: FAKE_VOXCPM_HZ = the pitch of each design draw in turn (default: the person asked for);
    # a line cloned from the last draw is FAKE_VOXCPM_DRIFT times that (a list: one per line spoken)
    draws, hz, lines = 0, 200, 0
    def generate(self, text, **kw):
        _log(kind="generate", text=text, seed=_r.last, **kw)
        if kw.get("instruct"):
            asked = [float(v) for v in os.environ.get("FAKE_VOXCPM_HZ", "").split(",") if v]
            man = " male" in kw["instruct"] or "男" in kw["instruct"]
            self.hz = asked[min(self.draws, len(asked) - 1)] if asked else 115 if man else 210
            self.draws += 1
            yield _Res(24000, self.hz)
        else:
            drift = [float(v) for v in os.environ.get("FAKE_VOXCPM_DRIFT", "1").split(",")]
            self.lines += 1
            yield _Res(4800 + 48 * len(text), self.hz * drift[min(self.lines, len(drift)) - 1])

def load_model(path, **kw):
    _log(kind="load", path=str(path), offline=os.environ.get("HF_HUB_OFFLINE"))
    return _Model()
"""
_FAKE_CORE = """
class _R:
    last = None
    def seed(self, s):
        _R.last = s
random = _R()
"""


class _Engine:
    def __init__(self, log, snap):
        self.log, self.snap = log, snap

    def calls(self, kind):
        if not os.path.exists(self.log):
            return []
        return [r for r in (json.loads(l) for l in open(self.log, encoding="utf-8")) if r["kind"] == kind]

    def clear(self):
        open(self.log, "w").close()


def _stop_workers():
    for w in list(tts._VOXCPM_WORKER.values()):
        w.stdin.close()
        w.wait(timeout=20)
    tts._VOXCPM_WORKER.clear()


@pytest.fixture
def engine(monkeypatch, tmp_path):
    """A ready VoxCPM2: Apple Silicon, the skill's venv installed (fake), the model in a fake HF cache, local timings."""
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
    mods = tmp_path / "fake_mods"
    (mods / "mlx_audio" / "tts").mkdir(parents=True)
    (mods / "mlx").mkdir()
    (mods / "mlx_audio" / "__init__.py").write_text("")
    (mods / "mlx_audio" / "tts" / "__init__.py").write_text("")
    (mods / "mlx_audio" / "tts" / "utils.py").write_text(_FAKE_UTILS)
    (mods / "mlx" / "__init__.py").write_text("")
    (mods / "mlx" / "core.py").write_text(_FAKE_CORE)
    venv = tmp_path / "venv"
    (venv / "bin").mkdir(parents=True)
    py = venv / "bin" / "python"
    py.write_text('#!/bin/sh\nPYTHONPATH="%s" exec "%s" "$@"\n' % (mods, sys.executable))
    py.chmod(0o755)
    (venv / ".voxcpm-ready").write_text("fake\n")
    log = tmp_path / "engine.log"
    monkeypatch.setenv("FAKE_VOXCPM_LOG", str(log))
    monkeypatch.setenv("TTV_VOXCPM_VENV", str(venv))
    monkeypatch.setenv("HF_HUB_CACHE", str(hub))
    monkeypatch.setenv("TTV_PROFILE", str(tmp_path / "profile.json"))
    monkeypatch.delenv("TTV_VOXCPM_MODEL", raising=False)
    monkeypatch.setattr(tts.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(tts.sys, "platform", "darwin")
    real_have = tts._have_module
    monkeypatch.setattr(tts, "_have_module", lambda m: True if m == "faster_whisper" else real_have(m))
    monkeypatch.setattr(tts, "_have_edge", lambda: True)
    _stop_workers()

    monkeypatch.setattr(tts, "aligner_status", REAL_ALIGNER_STATUS)          # the fake hub above holds its model
    monkeypatch.setattr(tts, "_edge", lambda *a, **k: pytest.fail("a VoxCPM2 line was sent to the online edge voice"))
    yield _Engine(str(log), str(snap))
    _stop_workers()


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
    assert engine.calls("load") == [] and engine.calls("generate") == [] and not tts._VOXCPM_WORKER


@pytest.mark.parametrize("break_it, why", [
    ("machine", "not Apple Silicon"),
    ("venv", "not installed"),
    ("model", "model missing"),
    ("whisper", "no local word timings"),
])
def test_not_ready_falls_back_to_edge_with_the_reason(engine, monkeypatch, capsys, break_it, why):
    if break_it == "machine":
        monkeypatch.setattr(tts.platform, "machine", lambda: "x86_64")
    elif break_it == "venv":
        os.remove(tts.voxcpm_marker())                 # the venv never finished installing
    elif break_it == "model":
        import shutil
        shutil.rmtree(engine.snap)
    else:
        monkeypatch.setattr(tts, "_have_module", lambda m: m != "faster_whisper")
    prov, name, _l, _ = tts.film_voice({"voice": "auto"}, [{"narration": ZH}])
    assert (prov, name) == ("edge", "zh-CN-XiaoxiaoNeural")
    out = capsys.readouterr().out
    assert "VoxCPM2 not ready" in out and why in out and "using edge" in out
    if break_it != "machine":
        assert "voxcpm_setup.py install" in out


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
    gens = engine.calls("generate")
    anchor, probe, lines = gens[0], gens[1], gens[2:]
    assert probe.get("ref_audio") and not probe.get("instruct")            # one line cloned from it, to measure (voice_cast)
    assert anchor.get("instruct") and not anchor.get("ref_audio")          # the voice is designed ONCE...
    assert len(lines) == 3
    refs = {g["ref_audio"] for g in lines}
    assert len(refs) == 1 and os.path.isfile(refs.pop())                  # ...and every line cloned from that clip
    assert all(not g.get("instruct") for g in lines)
    assert {g["seed"] for g in gens} == {tts.VOXCPM_SEED}
    loads = engine.calls("load")
    assert len(loads) == 1 and loads[0]["path"] == engine.snap and loads[0]["offline"] == "1"   # once, from disk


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
    first_ref = engine.calls("generate")[-1]["ref_audio"]
    engine.clear()
    say.main(["--lines", str(sp), "--out-dir", str(tmp_path / "voice")])          # the edit: voiced again
    assert all(not g.get("instruct") for g in engine.calls("generate"))          # no new voice designed
    assert {g["ref_audio"] for g in engine.calls("generate")} == {first_ref}


def test_the_audition_records_the_voice_the_film_then_uses(engine, tmp_path):
    _script(tmp_path)
    out, _picked, voice = script_audition.audition(str(tmp_path))
    assert os.path.getsize(out) > 0
    assert voice.startswith("voxcpm:ref=")
    assert json.load(open(tmp_path / "script.json", encoding="utf-8"))["voice"] == voice
    engine.clear()
    say.main(["--lines", str(tmp_path / "script.json"), "--out-dir", str(tmp_path / "voice")])
    assert all(not g.get("instruct") for g in engine.calls("generate"))                # the lines are the auditioned voice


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
    assert len({g["ref_audio"] for g in engine.calls("generate")[2:]}) == 1       # after the design and its measured line
    txt = (tmp_path / "cmp" / "text.txt").read_text(encoding="utf-8")
    assert ZH in txt and "edge:zh-CN-XiaoxiaoNeural" in txt and "VoxCPM2" in txt


# ---------- the offer: ask on Apple Silicon, install on yes, remember a no ----------

def test_status_ready_ask_and_edge(engine, monkeypatch):
    import user_profile
    import voxcpm_setup
    assert voxcpm_setup.status() == "ready"
    os.remove(tts.voxcpm_marker())
    assert voxcpm_setup.status().startswith("ask: ") and "voxcpm_setup.py install" in voxcpm_setup.status()
    user_profile.set_entry("default", "voice_engine", "edge", said="不用下载，用 edge 就好")
    assert voxcpm_setup.status().startswith("edge: the user chose edge-tts")       # a no is not asked again
    user_profile.forget("default", "voice_engine")                                 # changing one's mind
    assert voxcpm_setup.status().startswith("ask: ")
    monkeypatch.setattr(tts.platform, "machine", lambda: "x86_64")
    assert voxcpm_setup.status().startswith("edge: not Apple Silicon")            # never asked off Apple Silicon


def test_install_makes_the_venv_downloads_and_verifies_idempotently(engine, monkeypatch, tmp_path):
    import shutil
    import voxcpm_setup
    venv = tmp_path / "fresh_venv"
    monkeypatch.setenv("TTV_VOXCPM_VENV", str(venv))
    shutil.rmtree(engine.snap)
    ran = []

    def run(cmd, env=None):
        ran.append(cmd)
        if cmd[1:3] == ["-m", "venv"]:
            (venv / "bin").mkdir(parents=True)
            (venv / "bin" / "python").write_text("")
        if "snapshot_download" in " ".join(cmd):
            assert "HF_HUB_OFFLINE" not in (env or {})
            if "VoxCPM2" in cmd[-1]:
                os.makedirs(engine.snap, exist_ok=True)
                open(os.path.join(engine.snap, "config.json"), "w").write("{}")
                open(os.path.join(engine.snap, "model.safetensors"), "w").write("x")
        return True
    monkeypatch.setattr(voxcpm_setup, "_run", run)
    assert voxcpm_setup.install() == 0
    py = str(venv / "bin" / "python")
    assert [py, "-m", "pip", "install", "mlx-audio"] in ran                       # into the skill's venv...
    assert not any(c[0] == sys.executable and "mlx-audio" in c for c in ran)      # ...never the user's python
    assert [py, "-c", "import mlx_audio.tts.utils"] in ran and os.path.isfile(tts.voxcpm_marker())
    assert sum("snapshot_download" in " ".join(c) for c in ran) == 2
    ran.clear()
    assert voxcpm_setup.install() == 0                                             # again: nothing reinstalled
    assert not any("pip" in c for c in ran)


def test_install_refuses_off_apple_silicon(engine, monkeypatch):
    import voxcpm_setup
    monkeypatch.setattr(tts.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(voxcpm_setup, "_run", lambda *a, **k: pytest.fail("installed on a machine that cannot run it"))
    assert voxcpm_setup.install() == 1


def test_a_run_with_no_one_to_ask_never_downloads(engine, monkeypatch, capsys):
    import voxcpm_setup
    os.remove(tts.voxcpm_marker())
    monkeypatch.setattr(voxcpm_setup, "_run", lambda *a, **k: pytest.fail("downloaded unasked"))
    assert tts.film_voice({"voice": "auto"}, [{"narration": ZH}])[0] == "edge"
    assert "using edge" in capsys.readouterr().out


def test_profile_accepts_the_voice_engine_choice(tmp_path, monkeypatch):
    import user_profile
    monkeypatch.setenv("TTV_PROFILE", str(tmp_path / "p.json"))
    assert user_profile.main(["set", "default", "voice_engine", "edge", "--said", "use edge"]) == 0
    assert any("voice_engine: edge" in l for l in user_profile.brief())


# ---------- the user's own reference voice ----------

def test_a_reference_clip_becomes_the_films_voice(engine, tmp_path):
    import subprocess as sp
    import voxcpm_setup
    sp_ = _script(tmp_path)
    clip = tmp_path / "me.m4a"
    sp.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=200:d=6", "-ac", "2", str(clip)], check=True)
    assert voxcpm_setup.main(["reference", str(tmp_path), str(clip)]) == 0
    spec = json.load(open(sp_, encoding="utf-8"))["voice"]
    assert spec.startswith("voxcpm:ref=voxcpm_ref_") and (tmp_path / spec.split("=", 1)[1]).is_file()
    say.main(["--lines", str(sp_), "--out-dir", str(tmp_path / "voice")])
    gens = engine.calls("generate")
    assert len(gens) == 3 and all(not g.get("instruct") for g in gens)            # nothing designed: the user's voice
    assert {os.path.basename(g["ref_audio"]) for g in gens} == {spec.split("=", 1)[1]}


def test_a_reference_clip_too_short_is_refused(engine, tmp_path):
    import subprocess as sp
    import voxcpm_setup
    _script(tmp_path)
    clip = tmp_path / "blip.wav"
    sp.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=200:d=1", str(clip)], check=True)
    assert voxcpm_setup.main(["reference", str(tmp_path), str(clip)]) == 1


# ---------- the voice is the one described (2026-12-24: "A和B听起来都不像你的描述") ----------

def _design(tmp_path, want, texts=("Ask it, and it says: I carried the one.", "That was Claude.")):
    log = []
    rec, _name = tts.voxcpm_voice("design=" + want, {"language": "en"}, str(tmp_path), list(texts), log=log.append)
    return str(tmp_path / rec.split("=", 1)[1]), "\n".join(log)


def test_a_draw_that_is_not_the_person_described_is_drawn_again(engine, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_VOXCPM_HZ", "196,158,118,240")                    # what one description really gave, seed by seed
    clip, log = _design(tmp_path, "A young man, lively and curious")
    assert 114 < voice_cast.pitch(clip) < 122 and "kept" in log
    designs = [g for g in engine.calls("generate") if g.get("instruct")]
    assert [g["seed"] for g in designs] == [tts.VOXCPM_SEED + i for i in range(3)]          # stops at the first that fits
    assert not [f for f in os.listdir(tmp_path) if ".take" in f or ".line" in f]


def test_a_clip_whose_lines_wander_out_of_the_voice_is_refused(engine, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_VOXCPM_HZ", "201")                                # the woman's clip at 201 Hz whose lines came out at 176
    monkeypatch.setenv("FAKE_VOXCPM_DRIFT", "0.87")
    _clip, log = _design(tmp_path, "A warm, curious woman, bright and quick")
    assert "a line from it at 17" in log and "NOT AS DESCRIBED" in log


def test_none_fits_keeps_the_nearest_and_says_so(engine, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_VOXCPM_HZ", "240,230,170,220")
    clip, log = _design(tmp_path, "A deep-voiced man")
    assert "NOT AS DESCRIBED" in log and "Do not offer it" in log and 165 < voice_cast.pitch(clip) < 175


def test_a_described_voice_is_designed_on_the_films_own_lines_and_the_default_on_the_greeting(engine, tmp_path):
    _design(tmp_path, "A young man, playful")
    assert engine.calls("generate")[0]["text"].startswith("Ask it, and it says")      # the manner of the clip is cloned
    engine.clear()
    tts.voxcpm_voice("auto", {"language": "en"}, str(tmp_path), ["Ask it."], log=lambda m: None)
    assert engine.calls("generate")[0]["text"] == tts.VOXCPM_ANCHOR_TEXT["en"]


def test_a_description_without_a_person_is_drawn_once_and_not_judged(engine, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_VOXCPM_HZ", "158")
    _clip, log = _design(tmp_path, "A calm narrator")
    assert len([g for g in engine.calls("generate") if g.get("instruct")]) == 1 and "names no man or woman" in log


@pytest.mark.parametrize("text, who, inside, outside", [
    ("A young man, lively", "man", 113, 158), ("a deep male voice", "man", 90, 130), ("An adult female narrator", "woman", 175, 150),
    ("A bright young woman", "woman", 220, 178), ("一位成年男性讲解员，声音低沉", "man", 92, 140), ("一位年轻女性，明亮", "woman", 230, 170),
    ("A man with a medium-low voice", "man", 120, 160)])
def test_what_a_description_asks_for(text, who, inside, outside):
    want = voice_cast.asked(text)
    assert want[0] == who and voice_cast.verdict(inside, want) and not voice_cast.verdict(outside, want)


def test_a_child_or_nobody_is_not_judged_by_pitch():
    assert [voice_cast.asked(t) for t in ("a cheerful girl", "a calm narrator", "a man and a woman", "", None)] == [None] * 5


def test_pitch_reads_a_tone_and_leaves_silence_alone(tmp_path):
    for hz in (85, 120, 180, 240):
        p = str(tmp_path / ("%d.wav" % hz))
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "aevalsrc='.2*sin(2*PI*%d*t)+.2*sin(2*PI*%d*t)+.1*sin(2*PI*%d*t)':d=1" % (hz, 2 * hz, 3 * hz), p], check=True)
        assert abs(voice_cast.pitch(p) - hz) < 3
    quiet = str(tmp_path / "quiet.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "1", quiet], check=True)
    assert voice_cast.pitch(quiet) is None and voice_cast.say_pitch(None) == "no voiced sound"


def test_the_audition_says_whether_the_candidate_is_the_voice_described(engine, tmp_path, monkeypatch, capsys):
    _script(tmp_path)
    monkeypatch.setenv("FAKE_VOXCPM_HZ", "240")
    monkeypatch.setattr(sys, "argv", ["script_audition.py", str(tmp_path), "--name", "voice_B", "--voice", "voxcpm:design=A young man"])
    assert script_audition.main() == 0
    out = capsys.readouterr().out
    assert "NOT the voice described" in out and os.path.getsize(tmp_path / "voice_B.mp3") > 0     # a name without an extension


def test_a_line_far_from_the_films_voice_is_spoken_again(engine, tmp_path, monkeypatch):
    sp = _script(tmp_path)
    monkeypatch.setenv("FAKE_VOXCPM_HZ", "216")
    monkeypatch.setenv("FAKE_VOXCPM_DRIFT", "1,1.02,0.79,1.05,1")              # the probe, L01, L02 (4 semitones down), L02 again, L03
    say.main(["--lines", str(sp), "--out-dir", str(tmp_path / "voice")])
    hz = [voice_cast.pitch(str(tmp_path / "voice" / ("%s.mp3" % i))) for i in ("L01", "L02", "L03")]
    assert all(abs(12 * np.log2(h / 216)) < 1.2 for h in hz)
    assert [g["seed"] - tts.VOXCPM_SEED for g in engine.calls("generate")[2:]] == [0, 0, 1, 0]
    assert not [f for f in os.listdir(tmp_path / "voice") if ".take" in f]


def test_a_line_that_never_comes_near_keeps_the_nearest_and_says_so(engine, tmp_path, monkeypatch, capsys):
    sp = _script(tmp_path)
    monkeypatch.setenv("FAKE_VOXCPM_HZ", "216")
    monkeypatch.setenv("FAKE_VOXCPM_DRIFT", "1,1.4,1.3,1.2,1.35,1.4,1.4,1.4,1.4,1.4,1.4,1")
    say.main(["--lines", str(sp), "--out-dir", str(tmp_path / "voice")])
    assert abs(voice_cast.pitch(str(tmp_path / "voice" / "L01.mp3")) - 216 * 1.2) < 5
    said = capsys.readouterr().out
    print(said)
    assert "L01.mp3: " in said and "semitones" in said and "from the film's voice after 10 takes" in said        # a short line is tried oftener than a long one


def test_a_line_shouted_among_quiet_ones_is_spoken_again(tmp_path):
    """the right pitch, 8 dB louder: "the voice sounds strange" (2026-12-31)"""
    import wave
    said = []

    def write(p, hz, amp):
        t = np.arange(24000) / 16000
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
            w.writeframes((32767 * amp * sum(np.sin(2 * np.pi * hz * k * t) / k for k in (1, 2, 3)) / 2).astype("<i2").tobytes())

    def generate(text, out, ref_audio, seed):
        said.append(seed)
        write(out, 101, .5 if len(said) < 3 else .2)
    write(tmp_path / "clip.wav", 100, .02)                                            # a quiet recording: no measure of the lines
    v = tmp_path / "voice"
    v.mkdir()
    voice_cast.steady("Go on, pick a winner.", str(v / "L0.wav"), str(tmp_path / "clip.wav"), generate, 0)
    assert len(said) == 1                                                             # the first line has none to be compared with
    for i in range(1, 5):
        write(v / ("L%d.wav" % i), 100, .2)
    said.clear()
    voice_cast.steady("Go on, pick a winner.", str(v / "L9.wav"), str(tmp_path / "clip.wav"), generate, 0)
    assert said == [0, 1, 2] and sorted(os.listdir(v)) == ["L%d.wav" % i for i in (0, 1, 2, 3, 4, 9)]
