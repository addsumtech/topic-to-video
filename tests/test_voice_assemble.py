"""voice_assemble (2026-12-10): the voice track and timeline.json from say.py's clips — a Chinese line taken as
said, an English line folded back through the lexicon, inner pauses capped with the word times moved with them, and
words that do not match their line stopped by id rather than guessed."""
import json
import subprocess

import numpy as np
import pytest

import voice_assemble as va

SR = 48000


def _clip(path, spans, seconds):
    """A tone at each (start, end) span, silence elsewhere."""
    x = np.zeros(int(seconds * SR), np.float32)
    for a, b in spans:
        n = np.arange(int(a * SR), int(b * SR))
        x[n] = 0.3 * np.sin(2 * np.pi * 220 * n / SR)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", str(path)],
                   input=x.tobytes(), check=True)


def _film(tmp_path, lines, lexicon=None):
    (tmp_path / "voice").mkdir()
    seqs = [{"name": "a", "lines": [l[0] for l in lines[:1]]}, {"name": "b", "lines": [l[0] for l in lines[1:]]}]
    (tmp_path / "script.json").write_text(json.dumps({"sequences": seqs}, ensure_ascii=False))
    for line, spans, words in lines:
        _clip(tmp_path / "voice" / ("%s.mp3" % line["id"]), spans, 3.0)
        (tmp_path / "voice" / ("%s.words.json" % line["id"])).write_text(json.dumps(words, ensure_ascii=False))
    if lexicon:
        (tmp_path / "lexicon.json").write_text(json.dumps(lexicon))
    return tmp_path


def test_chinese_and_english_lines_make_one_clock(tmp_path):
    d = _film(tmp_path, [
        ({"id": "l01", "text": "地球的半径。"}, [(0.5, 1.0), (1.8, 2.2)],          # a 0.8 s pause inside the line
         [{"w": "地球", "t": 0.5}, {"w": "的", "t": 0.8}, {"w": "半径", "t": 1.8}]),
        ({"id": "l02", "text": "Read CLAUDE.md first."}, [(0.2, 1.4)],
         [{"w": "Read", "t": 0.2}, {"w": "Claude", "t": 0.5}, {"w": "dot", "t": 0.7}, {"w": "MD", "t": 0.9},
          {"w": "first", "t": 1.1}])], lexicon={"CLAUDE.md": "Claude dot MD"})
    tl = va.assemble(str(d), gap=0.4, seam=1.0, end=2.0, cap=0.28)
    l1, l2 = tl["lines"]
    assert [w["w"] for w in l1["words"]] == ["地球", "的", "半径"]
    assert l1["words"][2]["t"] - l1["words"][1]["t"] < 1.0 - 0.8 + 0.28 + 0.05   # the pause was capped, the word moved
    assert [w["w"] for w in l2["words"]] == ["Read", "CLAUDE.md", "first."[:-1]]  # the spoken tokens folded back
    assert tl["seams"] == [round(l1["end"] + 1.0, 3)] and l2["start"] == tl["seams"][0]
    assert abs(tl["duration"] - (l2["end"] + 2.0)) < 1e-3 and (d / "audio" / "voice.wav").is_file()


def test_words_that_do_not_spell_their_line_stop_with_its_id(tmp_path):
    d = _film(tmp_path, [({"id": "l01", "text": "地壳"}, [(0.2, 0.8)], [{"w": "地", "t": 0.2}]),
                         ({"id": "l02", "text": "fine"}, [(0.2, 0.8)], [{"w": "fine", "t": 0.2}])])
    with pytest.raises(va.AssembleError, match="l01"):
        va.assemble(str(d))
    assert va.main([str(d)]) == 2 and va.main([]) == 2


def test_the_cover_is_the_first_hero_shots_settled_moment(tmp_path):
    import film_deliver
    (tmp_path / "shot_plan.json").write_text(json.dumps({"shots": [
        {"id": "s01", "start": 0, "end": 6}, {"id": "s02", "start": 6, "end": 11, "hero": True},
        {"id": "s03", "start": 11, "end": 17, "hero": True}]}))
    plan = {"fps": 30, "segments": [{"start": 0, "end": 180, "kind": "shot"}, {"start": 180, "end": 330, "kind": "shot"}]}
    assert abs(film_deliver._hero_time(str(tmp_path), plan) - (6 + 0.85 * 5)) < 1e-9   # s02, not the first shot
    (tmp_path / "shot_plan.json").unlink()
    assert abs(film_deliver._hero_time(str(tmp_path), plan) - 0.85 * 180 / 30) < 1e-9  # no plan: the first segment


def test_a_chinese_line_with_a_spaced_latin_word_is_still_a_chinese_line(tmp_path):
    # "不用 X 射线" took the English path because it holds a space, and failed to assemble (MRI zh, 2026-12-15)
    d = _film(tmp_path, [
        ({"id": "l01", "text": "核磁共振不用 X 射线。"}, [(0.2, 1.6)],
         [{"w": "核磁共振", "t": 0.2}, {"w": "不用", "t": 0.7}, {"w": "X", "t": 0.95}, {"w": "射线", "t": 1.1}]),
        ({"id": "l02", "text": "fine"}, [(0.2, 0.8)], [{"w": "fine", "t": 0.2}])])
    l1 = va.assemble(str(d))["lines"][0]
    assert [w["w"] for w in l1["words"]] == ["核磁共振", "不用", "X", "射线"]


def _w(*pairs):
    return [{"w": w, "t": t} for w, t in pairs]


def test_a_respelling_inside_a_chinese_line_is_folded_back_to_the_written_word():
    # lexicon node_modules -> "node modules": the voice's words spell the READING, so the joined-words check aborted,
    # the lexicon entry was dropped, and the voice read "node 下划线 modules" (2026-12)
    line = {"id": "l03", "text": "先删掉 node_modules，再重装。"}
    spoken = _w(("先", 0.1), ("删掉", 0.3), ("node", 0.7), ("modules", 0.9), ("再", 1.4), ("重装", 1.6))
    out = va.written_words(line, spoken, {"node_modules": "node modules"})
    assert out == [("先", 0.1), ("删掉", 0.3), ("node_modules", 0.7), ("再", 1.4), ("重装", 1.6)]


def test_a_reading_that_changes_characters_folds_back_even_merged_with_a_neighbour():
    line = {"id": "l04", "text": "他在重庆工作，读 CLAUDE.md。"}
    spoken = _w(("他", 0.1), ("在崇", 0.2), ("庆", 0.4), ("工作", 0.6), ("读", 1.0), ("Claude", 1.1), ("dot", 1.3),
                ("MD", 1.4))
    out = va.written_words(line, spoken, {"重庆": "崇庆", "CLAUDE.md": "Claude dot MD"})
    assert out == [("他", 0.1), ("在重庆", 0.2), ("工作", 0.6), ("读", 1.0), ("CLAUDE.md", 1.1)]


def test_words_already_written_back_by_the_voice_layer_pass_as_they_are():
    # tts.speak maps a reading the voice returns as ONE token back itself; then the words spell the written line
    line = {"id": "l05", "text": "他在重庆。"}
    spoken = _w(("他", 0.1), ("在", 0.2), ("重庆", 0.3))
    assert va.written_words(line, spoken, {"重庆": "崇庆"}) == [("他", 0.1), ("在", 0.2), ("重庆", 0.3)]
    with pytest.raises(va.AssembleError, match="l05"):
        va.written_words(line, _w(("他", 0.1), ("在", 0.2), ("成都", 0.3)), {"重庆": "崇庆"})


def test_a_line_s_own_pause_replaces_the_gap_and_the_seam(tmp_path):
    word = lambda w: [{"w": w, "t": 0.5}]                            # noqa: E731
    one = [(0.5, 1.0)]
    d = _film(tmp_path, [({"id": "a", "text": "Listen.", "pause": 1.5}, one, word("Listen")),
                         ({"id": "b", "text": "Gone.", "pause": 0}, one, word("Gone")),
                         ({"id": "c", "text": "Still.", "pause": 3}, one, word("Still"))])
    tl = va.assemble(str(d), gap=0.35, seam=0.7, end=2.0)
    a, b, c = tl["lines"]
    assert b["start"] - a["end"] == pytest.approx(1.5, abs=0.02) and tl["seams"] == [b["start"]]
    assert c["start"] - b["end"] == pytest.approx(0, abs=0.02)
    assert tl["duration"] == pytest.approx(c["end"] + 2.0, abs=0.02)      # the last line is followed by the end hold


def test_a_pause_that_is_not_a_silence_is_refused(tmp_path):
    d = _film(tmp_path, [({"id": "a", "text": "Listen.", "pause": 30}, [(0.5, 1.0)], [{"w": "Listen", "t": 0.5}])])
    with pytest.raises(va.AssembleError, match="pause"):
        va.assemble(str(d))


def test_a_respelled_word_the_voice_layer_already_wrote_back_is_taken_as_written(tmp_path):
    # the heartbeat film (2026-12-22): lexicon {"Laennec": "Lah-eh-neck"}; say.py returned "Laennec", an English line
    # waited for the reading and stopped, though a Chinese line had always taken either
    d = _film(tmp_path, [({"id": "a", "text": "Laennec heard it."}, [(0.5, 1.5)],
                          [{"w": "Laennec", "t": 0.5}, {"w": "heard", "t": 0.9}, {"w": "it", "t": 1.2}])],
              lexicon={"Laennec": "Lah-eh-neck"})
    assert [w["w"] for w in va.assemble(str(d))["lines"][0]["words"]] == ["Laennec", "heard", "it"]


def test_a_sign_standing_alone_takes_the_time_of_the_word_after_it():
    # "Two dollars — for a year" stopped the join: the voice says no "—" (audit, 2026-12-29)
    line = {"id": "l1", "text": "Two dollars — for 50 % of them & more."}
    spoken = _w(("Two", 0.1), ("dollars", 0.3), ("for", 0.8), ("50", 1.0), ("of", 1.4), ("them", 1.6), ("more", 2.0))
    out = va.written_words(line, spoken, {})
    assert [w for w, _t in out] == ["Two", "dollars", "—", "for", "50", "%", "of", "them", "&", "more"]
    assert [t for _w_, t in out] == [0.1, 0.3, 0.8, 0.8, 1.0, 1.4, 1.4, 1.6, 2.0, 2.0]
    with pytest.raises(va.AssembleError, match="l1"):
        va.written_words({"id": "l1", "text": "— — —"}, [], {})


def test_a_lexicon_entry_of_two_words_is_one_reading():
    lex = {"Claude Code": "Clawed Code"}
    line = {"id": "l1", "text": "Open Claude Code, then wait."}
    for said in (("Clawed", "Code"), ("Claude", "Code"), ("Claude Code",)):          # its reading, or written back already
        spoken = _w(("Open", 0.1), *((w, 0.4 + 0.2 * i) for i, w in enumerate(said)), ("then", 1.0), ("wait", 1.2))
        out = va.written_words(line, spoken, lex)
        assert [w for w, _t in out] == ["Open", "Claude", "Code", "then", "wait"] and out[1][1] == 0.4, (said, out)
    with pytest.raises(va.AssembleError, match="Claude Code"):
        va.written_words(line, _w(("Open", 0.1), ("Cloud", 0.4), ("Coat", 0.6), ("then", 1.0), ("wait", 1.2)), lex)


def test_the_films_frame_rate_is_set_once_and_kept(tmp_path):
    line = ({"id": "l01", "text": "One."}, [(0.2, 0.8)], [{"w": "One", "t": 0.2}])
    d = _film(tmp_path, [line, (dict(line[0], id="l02"),) + line[1:]])
    assert va.assemble(str(d))["fps"] == 30
    (d / "_plan.json").write_text(json.dumps({"by": "film_plan", "fps": 30, "cuts": []}))
    assert va.assemble(str(d), fps=60)["fps"] == 60 and not (d / "_plan.json").exists()      # the plan was made at the old rate
    (d / "_plan.json").write_text(json.dumps({"by": "film_plan", "fps": 60, "cuts": []}))
    assert va.assemble(str(d))["fps"] == 60 and (d / "_plan.json").exists()                  # timed again: the same rate, the same plan
    with pytest.raises(va.AssembleError, match="24, 25, 30, 50 or 60"):
        va.assemble(str(d), fps=48)


def test_the_lines_are_one_narrator(tmp_path, capsys):
    """a voice model says each line on its own: one came out 7 semitones up and 8 dB louder (three_kingdoms, 2026-12-31)"""
    def voice(f, a, seconds=1.6):
        t = np.arange(int(seconds * SR)) / SR
        return (a * sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 6)) * (np.sin(2 * np.pi * 2 * t) > -.8)).astype(np.float32)
    clips = {"l%d" % i: voice(100 + 2 * i, .1) for i in range(6)}
    clips.update(up=voice(155, .26), soft=voice(98, .04), tiny=voice(100, .1, .1))
    got = {k: (g, off) for k, g, off in va.one_voice(clips)}
    lv = {k: va.voice_cast.loudness(x, SR) + got[k][0] for k, x in clips.items()}
    assert max(lv.values()) - min(lv.values()) <= 2 * va.LEVEL + .1 and abs(got["l3"][0]) < .5
    assert got["up"][1] > 6 and abs(got["l0"][1]) < 1.5 and abs(got["tiny"][1]) < 1.5
    assert all(off is None for _, _, off in va.one_voice({k: clips[k] for k in ("l0", "up")}))      # two lines have no register
