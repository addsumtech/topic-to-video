"""voice_qa's COVERAGE — what the narration report did NOT read.

The thresholds and the per-script routing are pinned in tests/test_rules_are_load_bearing.py, one mutation
at a time. This file pins the other half, which nothing covered: the set of beats the report is ABOUT.

Three drops used to happen in silence, and one of them changed what the headline meant:

  * a beat with an EMPTY narration was filtered out in `main` before `evaluate` ever saw it, so `metrics
    ["beats"]` — the number the headline printed — was the count of beats that HAD narration. An 8-beat
    film with one silent beat announced "7 beat(s)", which a reader takes for the film.
  * a board entry that is not an object went the same way.
  * the (A) vocabulary lists exist for two scripts. A beat in a third was scanned by NO list, and the
    report said nothing — so "no vocabulary tells" read as a result about the writing when it was a gap
    in the tool. The (B) note that covers the same gap only fired when the share collapsed to None, which
    a MIXED film prevents: seven Han beats keep `connective_share` a real number while a Cyrillic beat
    sits outside its denominator with nothing said.

voice_qa is ADVISORY and always exits 0, so every one of these is a report line, never a status.
"""
import json
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import voice_qa as vq          # noqa: E402

_ZH = "这一版把状态卡换掉了，因为原来那张卡读不出任务是在跑还是在等你。"
_EN = "The card now shows two states, and that is the whole product."
_RU = "Это кириллический такт, и у инструмента нет для него списка связок."
_TH = "นี่คือบีตภาษาไทยที่เครื่องมือนี้ตัดประโยคไม่ได้ จึงไม่เข้าเมตริกจังหวะใดเลย"


def _board(tmp_path, narrations, name="film"):
    d = tmp_path / name
    d.mkdir(parents=True)
    slides = []
    for i, t in enumerate(narrations):
        slides.append(t if not isinstance(t, str) and t is not None else {"index": i + 1, "narration": t})
    json.dump({"meta": {"language": "zh"}, "slides": slides},
              open(d / "storyboard.json", "w", encoding="utf-8"), ensure_ascii=False)
    return str(d)


@pytest.mark.parametrize("n", [3, 8])
def test_the_headline_states_coverage_derived_from_the_board(tmp_path, capsys, n):
    """M is `len(slides)`, parsed from the board — not a count of what survived the filters."""
    vq.main([_board(tmp_path, [_ZH] * n, name="f%d" % n)])
    assert "量了 %d/%d 拍" % (n, n) in capsys.readouterr().out


def test_a_silent_beat_is_counted_and_named_rather_than_dropped(tmp_path, capsys):
    out = _board(tmp_path, [_ZH, "", _ZH, _ZH, _ZH, _ZH])
    rc = vq.main([out])
    text = capsys.readouterr().out
    assert "量了 5/6 拍" in text, text
    assert "第 2 拍没有旁白" in text, text
    assert rc == 0, "voice_qa is advisory and must keep exiting 0 — the coverage is a LINE, not a status"


def test_a_malformed_entry_is_counted_and_named(tmp_path, capsys):
    out = _board(tmp_path, [_ZH, _ZH, _ZH, 12345])
    vq.main([out])
    text = capsys.readouterr().out
    assert "量了 3/4 拍" in text and "第 4 项不是一个拍子对象" in text, text


def test_a_script_with_no_vocabulary_list_is_declared_not_passed(tmp_path, capsys):
    """A mixed film kept every share a real number, so the old UNAVAILABLE note never fired and two beats
    were scanned by no vocabulary list at all with nothing said about it."""
    out = _board(tmp_path, [_ZH, _ZH, _ZH, _ZH, _EN, _RU, _TH])
    vq.main([out])
    text = capsys.readouterr().out
    assert "量了 7/7 拍" in text, text
    assert "没有词表" in text and "cyrillic" in text and "thai" in text, text
    # the (B) denominators are stated, not implied, even though neither share collapsed to None
    assert "否定对仗按 5/7 拍计" in text, text
    # and the unsegmentable beat is named by its number, not only counted
    assert "第 7 拍" in text and "thai" in text, text


def test_the_reasons_are_written_in_the_report_s_own_language(tmp_path, capsys):
    vq.main([_board(tmp_path, [_EN, "", _EN, _EN, _EN, _EN], name="en")])
    text = capsys.readouterr().out
    assert "measured 5 of 6 beat(s)" in text, text
    assert "carries no narration" in text, text


def test_the_mutation_that_hides_a_silent_beat_is_caught(tmp_path, capsys):
    """THE MUTATION. Drop the silent beat without recording it — the state before this fix. M still comes
    from the board, so the gap cannot close quietly; the report has to say a beat left with no reason."""
    src = open(vq.__file__, encoding="utf-8").read()
    old = '            dropped.append((idx, "no-narration"))\n            continue'
    assert old in src, "the mutation target has drifted out of the source"
    mod = types.ModuleType("voice_qa_mutant")
    mod.__file__ = vq.__file__
    exec(compile(src.replace(old, "            continue", 1), vq.__file__, "exec"), mod.__dict__)
    mod.main([_board(tmp_path, [_ZH, "", _ZH, _ZH, _ZH, _ZH], name="mut")])
    text = capsys.readouterr().out
    assert "量了 5/6 拍" in text, text                       # the universe did NOT shrink with the beat
    assert "第 2 拍没有旁白" not in text, "the mutant did not actually hide the beat"
    assert "没有留下任何原因" in text, text                   # …and the silence is itself reported


def test_the_same_answering_shape_beat_after_beat_is_reported():
    """Six numbers cleared a script its viewer heard as machine-written on the first listen.

    The film measured CV 0.45, antithesis 8%, connectives 38%, aphorism endings 5%, balanced pairs 5% —
    every one clear — and the person watching said 「脚本没有人的感觉，读起来也很机器」. The shape none of
    them could see: seven of its thirty-seven beats opened on the same short denial answering the previous
    beat's implied question (「不会。」「不能。」「删不掉。」「不是匹配度。」). A reviewer had even named it in
    prose — "a seventh use starts to read as a template" — and it was filed as non-blocking because no
    number moved.

    Deliberately narrow. Any short opener catches 「装一次，」 and 「第一站找岗，」 too, which are fine, and
    that widening turned a real 19%->8% separation into a muddy 41%->30%.
    """
    import voice_qa as v

    machine = [(i, t) for i, t in enumerate(
        ["不会。最多三轮，理由只剩你真没有就停。", "不能。说短说顺可以，但缺的那块不许填。",
         "删不掉。只能标成撤回。", "不是匹配度。它不预测结果。",
         "没人再核对。抽错的要求会自洽地全错。", "还真至于。地区一错，底下五样全错。",
         "把材料做出来，再压测一遍。", "它开口先问地区，还不许从你打字的语言猜。"], 1)]
    r = v.evaluate(machine)
    assert r["metrics"]["same_opener_share"] > v.THRESHOLDS["same_opener"], (
        "six beats of eight opening on the same short denial is not reported: %r"
        % r["metrics"]["same_opener_share"])
    assert "same_opener" in r["fired"]

    # ...and a script that uses the device ONCE is not punished for it
    human = [(i, t) for i, t in enumerate(
        ["不会的。最多三轮，而且只要剩下的理由是你真的没有，它就停了。",
         "它清点的是证据，不是匹配度，也不预测结果。",
         "删是删不掉的。只能标成撤回，因为删了就看不出来。",
         "后面就没人再核对了，抽错的要求会自洽地全错。",
         "它只帮你把话说顺说短，缺的那一块是不许填的。",
         "停下来不算废品，它写一份 honest-stop 分开两种。",
         "把材料做出来，再压测一遍。", "它开口先问地区，还不许从你打字的语言猜。"], 1)]
    r2 = v.evaluate(human)
    assert "same_opener" not in r2["fired"], (
        "a script that folds its denials into clauses is still reported: %.2f"
        % r2["metrics"]["same_opener_share"])

    # the English side exists, because the shape is not Chinese-specific
    assert "en" in v._MSG["same_opener"] and "zh" in v._MSG["same_opener"]


# ── (C) written register and telegraphic beats ───────────────────────────────────────────────────────────
# Both measured 2026-12-10 on the Chinese scripts left on disk: the two the user called machine-written (the
# ai-plausible-code film, 「中文内容感觉有AI味」; the job-hunt film, 「脚本没有人的感觉，读起来也很机器」), their rewrites,
# and the three approved after hearing them. The lines below are taken from those scripts.

@pytest.mark.parametrize("line, label, spoken", [
    ("编译器只盖住这一格。其余八格，它看不见。", "其余", "编译器只盖住这一格，剩下八格它看不见。"),
    ("错的形状由训练目标定。优化像不像，不是对不对。", "由…决定", "错的形状是训练目标定的，它优化的是像不像。"),
    ("把用例扩到约 80 倍再跑，pass@k 最多掉了 19.3 到 28.9%。", "约+数", "把用例扩到大约 80 倍再跑，最多掉了两成多。"),
    ("据 Trail of Bits 报告。漏洞还在，测试全绿。", "据…", "Trail of Bits 报告过：漏洞还在，测试全绿。"),
    ("所以判断一个检查有没有用，不看它是否通过。", "是否", "所以判断一个检查有没有用，不看它过没过。"),
    ("最后留下的每个岗位，都要逐条读完完整详情。", "逐…", "最后留下的每个岗位，都要一条一条读完。"),
    ("报告、简历，还有按需的求职信。", "按需", "报告、简历，需要的话还有求职信。"),
    ("与此同时，1979年，蛇口炸响开山第一炮。", "与此同时", "同一年，蛇口炸响了开山第一炮。"),
])
def test_a_written_word_is_named_with_its_line_and_its_spoken_form(line, label, spoken):
    beats = [(1, "这一拍是普通的口语，说完就走。"), (2, line), (3, "最后一拍也一样，没什么特别的。")]
    r = vq.evaluate(beats)
    hits = [w for w in r["written"] if w[1] == label]
    assert hits and hits[0][0] == 2, "%s not reported on beat 2: %r" % (label, r["written"])
    assert any("第 2 拍" in w and label in w and "说成" in w for w in r["warnings"]), r["warnings"]
    # ...and the spoken form the corpus itself used is silent
    assert not vq.evaluate([(1, spoken)])["written"], spoken


@pytest.mark.parametrize("line", [
    "所以「没有岗位」也得有凭据，拿不出来就只能说没读到。",      # 凭据
    "它只依据你给的经历，原始档案保持不动。",                    # 依据
    "据说灵感来自围棋的黑白子。",                                # 据说 is speech
    "四十多年，涨了大约58倍。",                                  # 大约 is the spoken form
    "这个理由决定了它停在第三轮。",                              # 理由 is not 由…决定
    "下一步由你来选。",                                          # 由 without 决定 reads fine aloud
    "名额是逐渐放开的，提前预约。",                              # 逐渐 / 预约
    "可空中什么都没有，它却还在转。",                            # 却 was measured and dropped
])
def test_ordinary_speech_is_not_called_written(line):
    assert not vq.evaluate([(1, line)])["written"], vq.evaluate([(1, line)])["written"]


_MACHINE = ["删不掉。标成撤回，因为删了就看不出。", "不是匹配度。它不预测结果。",
            "没人再核对。抽错的要求会自洽地全错。", "那不是故事，是缺陷。回去改简历。",
            "它开口先问地区，还不许从你打字的语言猜。", "每一行都拆得开，来源对得上，然后它就停手等你挑。"]
_HEARD = ["删是删不掉的。只能标成撤回，因为删了就看不出来。", "它清点的是证据，不是匹配度，也不预测结果。",
          "后面就没人再核对了，抽错的要求会自洽地全错。", "那不是故事，是简历的缺陷，得回去改。",
          "它开口先问地区，还不许从你打字的语言猜。", "每一行都拆得开，来源对得上，然后它就停手等你挑。"]


def test_a_script_said_in_clipped_sentences_is_reported_and_its_rewrite_is_not():
    r = vq.evaluate(list(enumerate(_MACHINE, 1)))
    assert "telegraphic" in r["fired"], r["metrics"]["telegraphic_share"]
    assert r["telegraphic_beats"] == [1, 2, 3, 4]
    warn = [w for w in r["warnings"] if "整拍都是短断句" in w]
    assert warn and "1「删不掉。" in warn[0] and "→" in warn[0], warn       # names the lines and the move
    r2 = vq.evaluate(list(enumerate(_HEARD, 1)))
    assert "telegraphic" not in r2["fired"] and r2["metrics"]["telegraphic_share"] == 0, r2["metrics"]


@pytest.mark.parametrize("beat", [
    "可空中什么都没有。它推的是什么？",                          # a question is spoken by nature
    "先看阳光。它看着是白的，其实红橙黄绿蓝紫，全混在里面。",    # short line FOLLOWED by a long one: the advice
    "你再也不用把键砸到底。",                                    # one short sentence is a beat, not a template
])
def test_a_short_line_people_say_is_not_telegraphic(beat):
    r = vq.evaluate([(i, beat) for i in range(1, 9)])
    assert r["metrics"]["telegraphic_share"] == 0, beat


def test_the_clipped_check_says_it_has_no_english_anchor():
    """Approved English films use short sentences on purpose (the Apollo film's 「Listen.」), so there is no
    English threshold — and the report says so instead of printing 0%."""
    en = [(i, "Two hours. Not minutes. Not never.") for i in range(1, 9)]
    r = vq.evaluate(en)
    assert r["metrics"]["telegraphic_share"] is None and "telegraphic" not in r["fired"]
    assert any("anchored on Chinese only" in n for n in r["notes"]), r["notes"]


def test_the_cli_prints_each_written_word_with_its_beat(tmp_path, capsys):
    vq.main([_board(tmp_path, [_ZH, "据 Trail of Bits 报告，漏洞还在，测试全绿。", _ZH])])
    out = capsys.readouterr().out
    assert "书面语 第 2 拍「据 Trail」" in out and "整拍短断句" in out, out
