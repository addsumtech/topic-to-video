"""say.py speaks the film in the voice the user auditioned, and names each clip what voice_assemble reads.

Two runs (2026-12) voiced a Chinese film in edge Yunyang, say.py's own default, after approving an audition in
Xiaoxiao (tts.film_voice, which script_audition plays); and `--lines` named clips l01.mp3 while voice_assemble reads
voice/<script id>.mp3, which only worked on a case-insensitive disk when the ids happened to be L01."""
import json

import pytest

import say
import script_audition
import tts

ZH = "地球的半径是六千三百多公里。"


@pytest.fixture
def spoken(monkeypatch):
    calls = []
    monkeypatch.setattr(say, "voice_one", lambda text, dest, voice, meta: calls.append((text, dest, voice, dict(meta))))
    return calls


def _expected(meta, slides):
    prov, name, lang, _ = tts.film_voice(meta, slides)
    return "%s:%s" % (prov, name), lang


def test_one_line_with_no_voice_is_spoken_in_the_voice_the_audition_resolves(spoken, tmp_path):
    assert say.main([ZH, "--out", str(tmp_path / "x.mp3")]) == 0
    voice, lang = _expected({"voice": "auto", "language": "auto"}, [{"narration": ZH}])
    assert spoken[0][2] == voice and spoken[0][3]["language"] == lang == "zh"


def test_a_script_json_is_voiced_clip_per_line_id_in_the_scripts_own_voice(spoken, tmp_path):
    script = {"language": "zh", "sequences": [{"name": "hook", "lines": [{"id": "L01", "text": ZH}]},
                                              {"name": "close", "lines": [{"id": "close_a", "text": "记住这一点。"}]}]}
    (tmp_path / "script.json").write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "lexicon.json").write_text(json.dumps({"半径": "半径"}, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "voice"
    assert say.main(["--lines", str(tmp_path / "script.json"), "--out-dir", str(out)]) == 0
    assert [c[1] for c in spoken] == [str(out / "L01.mp3"), str(out / "close_a.mp3")]   # the ids voice_assemble reads
    meta, slides = script_audition.load(str(tmp_path))
    voice, lang = _expected(meta, slides)
    assert {c[2] for c in spoken} == {voice} and spoken[0][3]["tts_lexicon"] == {"半径": "半径"}


def test_a_script_json_carries_the_voice_the_user_picked(spoken, tmp_path):
    script = {"voice": "edge:zh-CN-YunjianNeural", "sequences": [{"name": "a", "lines": [{"id": "a1", "text": ZH}]}]}
    (tmp_path / "script.json").write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
    assert say.main(["--lines", str(tmp_path / "script.json"), "--out-dir", str(tmp_path / "v")]) == 0
    assert spoken[0][2] == "edge:zh-CN-YunjianNeural"
    assert say.main(["--lines", str(tmp_path / "script.json"), "--out-dir", str(tmp_path / "v"),
                     "--voice", "edge:zh-CN-XiaoyiNeural"]) == 0                     # --voice still wins
    assert spoken[1][2] == "edge:zh-CN-XiaoyiNeural"
