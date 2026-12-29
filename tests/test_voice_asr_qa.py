"""voice_asr_qa: what the recogniser heard is held against each timeline line — a dropped clause or a doubled phrase is
red, a single misheard word is a place to listen, captions off the voice are red; numbers compare as numbers."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import voice_asr_qa as v  # noqa: E402


def _line(text, start=10.0, step=0.3, lid="l1"):
    ws = [{"w": w, "t": round(start + i * step, 3)} for i, w in enumerate(text.split())]
    return {"id": lid, "text": text, "start": start, "end": ws[-1]["t"] + step, "words": ws}


def _heard(text, start=10.0, step=0.3):
    return [(w, start + i * step) for i, w in enumerate(text.split())]


def test_numbers_and_plurals_compare_as_said():
    t = lambda s: [x[0] for x in v.tokens(s, "en")]  # noqa: E731
    assert t("up to a hundred and twenty decibels") == t("up to 120 decibels")
    assert t("about sixty-four million times") == t("about 64 million times")
    assert t("the maths") == t("the math") and t("up to sixty percent") == t("up to 60%")
    z = lambda s: [x[0] for x in v.tokens(s, "zh")]  # noqa: E731
    assert z("最多百分之六十是水") == z("最多60%是水")


def test_a_line_said_as_written_is_clean():
    ln = _line("A proton acts like a tiny bar magnet.")
    r = v.judge_line(ln, _heard("A proton acts like a tiny bar magnet."), "en", {})
    assert not r["dropped"] and not r["extra"] and not r["listen"] and r["drift"] == 0.0, r


def test_a_dropped_clause_is_red_and_one_misheard_word_is_a_listen():
    ln = _line("The scanner builds a magnetic field tens of thousands of times stronger than the Earth's.")
    r = v.judge_line(ln, _heard("The scanner builds a magnetic field stronger than the Earth's."), "en", {})
    assert r["dropped"] and "ten" in r["dropped"][0]["said"], r
    r = v.judge_line(ln, _heard("The scanner builds a magnetic yield tens of thousands of times stronger than the Earth's."), "en", {})
    assert not r["dropped"] and r["listen"] == [{"said": "field", "heard": "yield"}], r


def test_a_doubled_phrase_is_red_but_the_neighbours_words_at_the_edges_are_not():
    ln = _line("It listens to the echo and turns it into a picture.")
    heard = _heard("It listens to the echo and turns it into turns it into a picture.", step=0.3 * 11 / 14)   # in the line's own time
    assert v.judge_line(ln, heard, "en", {})["extra"]
    heard = [("before", 9.5), ("this", 9.6)] + _heard("It listens to the echo and turns it into a picture.")
    assert not v.judge_line(ln, heard, "en", {})["extra"]


def test_captions_off_the_voice_are_measured():
    ln = _line("Every note goes back into its place in the slice.")
    r = v.judge_line(ln, _heard("Every note goes back into its place in the slice.", start=10.5), "en", {})
    assert r["drift"] is not None and abs(r["drift"] - 0.5) < 1e-6, r


def test_a_respelt_word_is_accepted_in_its_spoken_form():
    ln = _line("Run 51job and Slurm.")
    r = v.judge_line(ln, _heard("Run 五一job and Slurm."), "en", {"51job": "五一job"})
    assert not r["dropped"] and not r["listen"], r


def test_without_the_recogniser_it_says_not_measured(tmp_path, monkeypatch, capsys):
    (tmp_path / "timeline.json").write_text(json.dumps({"lines": [_line("hello there")]}))
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "voice.wav").write_bytes(b"")
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    assert v.main([str(tmp_path)]) == 2
    assert "NOT MEASURED" in capsys.readouterr().out


def test_an_unchanged_voice_is_not_heard_twice(tmp_path, monkeypatch, capsys):
    (tmp_path / "timeline.json").write_text(json.dumps({"lines": [_line("hello there my friend")]}))
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "voice.wav").write_bytes(b"RIFF")
    monkeypatch.setitem(sys.modules, "faster_whisper", object())
    calls = []
    monkeypatch.setattr(v, "_judge_all", lambda *a: calls.append(1) or [v.judge_line(_line("hello there my friend"),
                                                                                        _heard("hello there my friend"), "en", {})])
    assert v.main([str(tmp_path)]) == 0 and v.main([str(tmp_path)]) == 0
    assert len(calls) == 1 and "unchanged since it was heard" in capsys.readouterr().out
    (tmp_path / "timeline.json").write_text(json.dumps({"lines": [_line("hello there my good friend")]}))
    os.utime(tmp_path / "timeline.json", (1e9, 2e9))
    assert v.main([str(tmp_path)]) == 0 and len(calls) == 2, "an edited timeline is heard again"


def test_a_deck_voiced_as_is_is_timed_from_its_storyboard(tmp_path, monkeypatch):
    """A voiced deck has no timeline.json: its slides play back to back, so slide 2's words start after slide 1."""
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "02.words.json").write_text(json.dumps([{"w": "Press", "t": 0.1}, {"w": "start", "t": 0.5}]))
    board = {"meta": {"tts_lexicon": {"AgentHalo": "Agent Halo"}}, "slides": [
        {"index": 1, "narration": "", "duration": 2.0},
        {"index": 2, "narration": "Press start.", "audio": "audio/02.mp3", "duration": 3.0}]}
    (tmp_path / "storyboard.json").write_text(json.dumps(board))
    tl = v.storyboard_timeline(str(tmp_path))
    assert [(l["id"], l["start"], l["end"]) for l in tl["lines"]] == [("slide 2", 2.0, 5.0)]
    assert [w["t"] for w in tl["lines"][0]["words"]] == [2.1, 2.5] and tl["lexicon"] == {"AgentHalo": "Agent Halo"}
    board["slides"][1]["duration"] = None                       # not voiced yet: nothing to hold the voice to
    (tmp_path / "storyboard.json").write_text(json.dumps(board))
    assert v.storyboard_timeline(str(tmp_path)) is None
    board["slides"][1]["duration"] = 3.0
    board["meta"]["renderer"] = "remotion"                      # its clips overlap at the seams: not this clock
    (tmp_path / "storyboard.json").write_text(json.dumps(board))
    assert v.storyboard_timeline(str(tmp_path)) is None


def test_chinese_is_compared_by_sound_and_english_inside_it_whole():
    pytest = __import__("pytest")
    pytest.importorskip("pypinyin")
    ln = _line("隔着一条深圳河 就是香港 用 Skill 和 Codex")
    heard = _heard("隔着一条深圳和 就是香港 用 Sk ill 河 C ode x", step=0.3 * 6 / 10)   # homophones, split English, in the line's time
    r = v.judge_line(ln, heard, "zh", {})
    assert not r["dropped"] and not r["listen"], r
    r = v.judge_line(ln, _heard("隔着一条深圳河 就是香港 用 Speal 和 Codex"), "zh", {})
    assert r["listen"] and r["listen"][0]["heard"] == "speal", r      # a real misreading still heard


def test_a_chinese_line_has_its_caption_drift_measured():
    """A Chinese line is one 'word' to split(): its tokens were never given the timed words' times, so caption drift
    was never measured on a Chinese film (a caption track 0.4 s late passed, 2026-11-25 bench)."""
    import voice_asr_qa as V
    words = [{"w": "它", "t": 1.0}, {"w": "发出", "t": 1.2}, {"w": "一", "t": 1.5}, {"w": "小", "t": 1.6},
             {"w": "段", "t": 1.8}, {"w": "信号", "t": 2.0}]
    line = {"id": "l01", "text": "它发出一小段信号。", "start": 1.0, "end": 2.6, "words": words}
    # heard 0.4 s EARLIER than the captions say (the captions run late), one character per token as whisper writes it
    heard = [(c, t - 0.4) for w in words for c, t in [(ch, w["t"]) for ch in w["w"]]]
    r = V.judge_line(line, heard, "zh", {})
    assert not r.get("untimed") and r["drift"] is not None and abs(r["drift"] + 0.4) < 0.05, r


def test_an_english_scripts_names_prime_the_recogniser_and_its_sentences_do_not():
    """Gemini 4 explainer (2026-12-11): `small` heard "which Gemini 4 is" as "what jim and i for his" — a false
    DROPPED. The names alone (never the sentences, so a dropped phrase stays unheard) are the recogniser's prompt."""
    lines = [{"text": "Gemini 4 isn't one model. It's four."},
             {"text": "Google's own agent, Antigravity, works this way. Open AI Studio, pick Hydrogen."}]
    g = v.glossary(lines)
    assert g.startswith("Glossary: ")
    for name in ("Gemini 4", "Antigravity", "AI Studio", "Hydrogen"):
        assert name in g
    assert "model" not in g and "works" not in g and "isn't" not in g
    assert v.glossary([{"text": "plain words only, nothing named."}]) is None


def test_chinese_numbers_are_compared_by_sound_and_a_misheard_word_still_listens():
    """The QR film (2026-12-18): 零/一 heard as homophones (灵, 移) and 七到三十 written 7 % - 30 % were three "misheard"
    warnings; numbers are said like any other character. The LLM film's 凤爪 heard as 缝着 is a real mishearing."""
    pytest = __import__("pytest")
    pytest.importorskip("pypinyin")
    cases = [("二维码里的每个小方块，代表一个零或一。", "二 维 码 里 的 每 个 小 方 块, 代 表 一个 灵 活 一。"),
             ("纠错分四个等级，大约能修回全部码字的百分之七到三十；最常用的那级，大约百分之十五。",
              "纠 错 分 4 个 等 级 大 约 能 修 回 全部 码 字 的 7 % - 30 %, 最 常 用 的 那 级 大 约 15 %."),
             ("大一些的码，还会把数据拆块、交错铺开，一道撕口只咬掉每块一点。",
              "大 一些 的 码 还 会 把 数 据 拆 快, 交 错 铺 开, 移 到 丝 口 纸, 咬 掉 每 块 一点。"),
             ("一个开源小模型，给“霜”打出了百分之九十九点八。", "一个 开 源 小 模 型, 给 双 打 出 了 99. 8 %"),
             ("它在2025年发布，比旧的快2.42倍，两个版本。", "它 在 二零二五年 发 布, 比 旧 的 快 二点四二 倍, 2个 版 本。")]
    for text, heard in cases:
        r = v.judge_line({"id": "l", "text": text, "start": 10.0, "end": 14.0}, _heard(heard, step=0.1), "zh", {})
        assert not r["listen"] and not r["dropped"], r
    r = v.judge_line({"id": "l16", "text": "同一句话多跑几次：热腾腾的面条汤，泡椒凤爪，牛肉面。", "start": 10.0, "end": 14.0},
                     _heard("同 一 句 话 多 跑 几 次, 热 腾 腾 的 面 条 汤, 泡 椒 缝 着, 牛 肉 面。", step=0.1), "zh", {})
    assert r["listen"] and r["listen"][0]["heard"] == "zhe", r
    r = v.judge_line({"id": "l", "text": "大约百分之十五。", "start": 10.0, "end": 12.0}, _heard("大 约 16 %.", step=0.1),
                     "zh", {})
    assert r["listen"], r                                               # a number heard as another is a different sound


@pytest.mark.parametrize("lang, text, extra", [
    ("de", "Der Flügel lenkt die Luft nach unten, und genau das trägt ihn.", "und deshalb fliegt es"),
    ("ru", "Крыло отклоняет воздух вниз, и именно это его держит.", "поздно вечером дома"),
    ("ja", "翼は空気を下に押し、その力で浮かびます。", "とても静かな夜に"),
    ("ko", "날개는 공기를 아래로 밀고 그 힘으로 떠오릅니다.", "아주 조용한 밤에")])
def test_every_language_is_judged_in_its_own_letters(lang, text, extra):
    """Every film that was not Chinese was heard as English: a German one came back translated, all its lines "dropped"."""
    heard = _heard(text, step=0.2)
    ok = v.judge_line({"id": "l", "text": text, "start": 10.0, "end": 13.0}, heard, lang, {})
    assert ok["ratio"] == 1.0 and not ok["dropped"] and not ok["listen"]
    assert v.judge_line({"id": "l", "text": extra + " " + text, "start": 10.0, "end": 13.0}, heard, lang, {})["dropped"]


def test_the_language_is_the_scripts_else_its_characters_else_heard(tmp_path):
    assert v.film_language(str(tmp_path), "翼は空気を下に押す") == "ja"            # kanji-heavy Japanese was heard as Chinese
    assert v.film_language(str(tmp_path), "机翼把空气往下推") == "zh"
    assert v.film_language(str(tmp_path), "Der Flügel lenkt die Luft") is None       # Latin letters: the recogniser listens
    (tmp_path / "script.json").write_text('{"language": "de-DE"}')
    assert v.film_language(str(tmp_path), "Der Flügel lenkt die Luft") == "de"


def test_a_number_heard_as_another_number_is_a_place_to_listen():
    """Every number was one '#': "sixty" read as "sixteen", or 40 as 4,000, passed as the same word (audit, 2026-12-29)."""
    for said, heard, same in (("sixty", "sixteen", False), ("40", "4,000", False), ("sixty", "60", True),
                              ("sixty-four million", "64 million", True), ("nineteen twenty-six", "1926", True),
                              ("nineteen oh eight", "1908", True), ("a hundred and twenty", "120", True),
                              ("twenty-two hundred and one", "2,201", True), ("one point five billion", "1.5 billion", True),
                              ("three point nine", "3.8", False), ("two thousand and five", "2005", True),
                              ("nine ninety-nine", "9.99", True)):          # a price or a code we cannot read: never guessed at
        r = v.judge_line(_line("It took %s of them." % said), _heard("It took %s of them." % heard), "en", {})
        assert bool([x for x in r["listen"] if x.get("number")]) is not same, (said, heard, r)
        assert not r["dropped"] and not r["extra"], r


def test_a_short_line_nobody_heard_is_a_dropped_line():
    ln = _line("Two dollars.")
    assert v.judge_line(ln, [("before", 9.0), ("after", 11.5)], "en", {})["dropped"], "three words in a row never fit in two"
    r = v.judge_line(ln, _heard("Two dollars."), "en", {})
    assert not r["dropped"] and not r["listen"], r


def test_a_lexicon_word_inside_another_word_is_not_that_word():
    r = v.judge_line(_line("The MAIN gate."), _heard("The MAIN gate."), "en", {"AI": "A I"})
    assert not r["listen"] and not r["dropped"], r
