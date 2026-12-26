"""Word times for every voice but edge's are worked out on this machine, from the clip and the words it says (issue #3:
a paid or macOS `say` clip was timed by an online voice reading the same words). The parts are tested without a model;
the last tests use the real one, with every connection refused, where it and `say` are on the machine."""
import json
import socket
import subprocess
import sys

import numpy as np
import pytest

import say
import tts
import word_align as wa

ALIGN, STATUS = wa.align, tts.aligner_status          # the real ones: conftest puts stand-ins in their place per test
SR = wa.SR


def _tone(seconds, hz=220):
    return (0.3 * np.sin(2 * np.pi * hz * np.arange(int(seconds * SR)) / SR)).astype(np.float32)


def _still(seconds):
    return np.zeros(int(seconds * SR), np.float32)


def _write(path, x):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", str(path)],
                   input=np.asarray(x, np.float32).tobytes(), check=True)
    return str(path)


# ---------- the parts ----------

def test_words_are_the_scripts_in_any_script_with_the_pauses_marked():
    assert wa.tokens("Wait. It's 3.5 km, mostly.") == [
        ("Wait", 0, False), ("It's", 6, True), ("3.5", 11, False), ("km", 15, False), ("mostly", 19, True)]
    assert [w for w, _a, _m in wa.tokens("打开 GitHub，新建。")] == ["打", "开", "GitHub", "新", "建"]
    assert [w for w, _a, _m in wa.tokens("लोग सोचते हैं।")] == ["लोग", "सोचते", "हैं"]      # its last sign is a vowel, not dirt
    assert wa.tokens("— …") == []


def test_pauses_are_measured_from_the_sound():
    x = np.concatenate([_still(.2), _tone(.5), _still(.3), _tone(.02), _still(.1), _tone(.4), _still(.05), _tone(.3), _still(.4)])
    lead, end, quiet = wa.pauses(x)
    assert (lead, end) == pytest.approx((.2, 1.87), abs=.011)
    assert len(quiet) == 1 and quiet[0] == pytest.approx((.7, 1.12), abs=.011)     # a click is in it; 0.05 s is no pause
    with pytest.raises(ValueError, match="silent"):
        wa.pauses(_still(2))


def test_a_word_after_a_pause_starts_where_its_sound_does():
    # the model puts `two` 0.6 s early (it follows a number) and `air` inside the pause
    t = wa.settle([0.0, .3, .98, 1.88, 2.4, 3.1], [2, 4, 3, 6, 3, 3], [False, False, True, False, False, True],
                  .1, 4., [(1.6, 1.73), (2.9, 3.3)])
    assert list(t) == pytest.approx([.1, .3, 1.73, 1.88, 2.4, 3.3])


def test_the_closure_inside_a_word_is_not_a_pause():
    # Flug|zeug: 0.11 s of silence 0.25 s into the word
    t = wa.settle([0., .4, 2.67, 3.99], [4, 3, 8, 4], [False, False, False, True], 0., 5., [(2.91, 3.02), (3.3, 4.33)])
    assert list(t) == pytest.approx([0., .4, 2.67, 4.33])


def test_words_before_a_pause_stay_before_it_and_run_forward():
    t = wa.settle([0., .2, 1.9, 1.95, 2.], [1, 1, 1, 1, 1], [False, False, False, True, False], 0., 3., [(1., 2.)])
    assert t[2] < 1. and t[3] == 2. and (np.diff(t) >= 0).all() and t[4] > 2.


_RNG = np.random.default_rng(3)


@pytest.mark.parametrize("text", [
    " ".join("w%03d, x%03d." % (i, i) for i in range(100)),
    " ".join("w%03d" % i for i in range(200)),
    "".join(_RNG.choice([chr(c) for c in range(0x0E01, 0x0E2F)], 800)),
], ids=["phrases", "no punctuation", "Thai without a space"])
def test_a_clip_longer_than_the_model_takes_is_timed_in_windows(monkeypatch, text):
    """The voice speaks letter k at k / 10 s; the clip's samples carry their own time, so the stand-in model knows which
    window it was given, and a window's times are worth nothing past its end."""
    letters, windows = wa._n(text), []

    def force(x, said, language, model_dir):
        start, k0, n = float(x[0]), letters.index(wa._n(said)[:16]), len(wa._n(said))
        windows.append(len(x) / SR)
        assert k0 / 10. >= start - 1e-3 and (k0 + n) / 10. <= start + 30, "words that are not in the window"
        return [(k0 + k) / 10. - start for k in range(n)], -0.1
    monkeypatch.setattr(wa, "_force", force)
    seconds = len(letters) / 10.
    out = wa._starts(np.arange(int(seconds * SR)) / SR, text, wa.tokens(text), 0., seconds, "en", "/m")
    assert out == pytest.approx(np.arange(len(letters)) / 10., abs=2e-3)
    assert len(windows) > 2 and max(windows) <= 30


def test_a_clip_that_does_not_say_the_words_is_refused(tmp_path, monkeypatch):
    clip = _write(tmp_path / "x.wav", _tone(2))
    monkeypatch.setattr(wa, "_force", lambda x, said, language, model_dir: ([0.] * len(wa._n(said)), -4.5))
    with pytest.raises(ValueError, match="does not say 'Hello"):
        ALIGN("Hello world again.", clip, "en", "/m")
    with pytest.raises(ValueError, match="no words"):
        ALIGN("…", clip, "en", "/m")


# ---------- every voice, nothing online ----------

@pytest.fixture
def no_network(monkeypatch):
    def refuse(self, address, *a):
        if self.family != getattr(socket, "AF_UNIX", None):
            pytest.fail("a connection was opened to %r" % (address,))
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(tts, "_edge", lambda text, *a, **k: pytest.fail("the edge voice was sent %r" % text))


@pytest.fixture
def engines(monkeypatch):
    """The paid voices and `say`, each leaving a clip without a service."""
    made = []
    for name in ("_openai", "_minimax", "_say"):
        monkeypatch.setattr(tts, name, lambda text, dest, *a, _n=name, **k: (made.append(_n), _write(dest, _tone(1.5))))
    return made


VOICES = ["openai:alloy", "minimax:English_Graceful_Lady", "say:Samantha"]


@pytest.mark.parametrize("voice", VOICES)
def test_a_line_is_timed_without_the_edge_voice(tmp_path, engines, no_network, voice):
    dest = str(tmp_path / "l01.mp3")
    say.voice_one("Open AI now.", dest, voice, {"language": "en", "tts_lexicon": {"AI": "A I"}})
    assert len(engines) == 1
    assert [w["w"] for w in json.load(open(tts.words_path(dest)))] == ["Open", "AI", "now"]       # the written words


@pytest.mark.parametrize("voice", VOICES)
def test_a_deck_is_timed_without_the_edge_voice(tmp_path, engines, no_network, voice):
    import storyboard as sb
    data = sb.new_storyboard()
    data["meta"].update({"voice": voice, "language": "en"})
    data["slides"] = [sb.new_slide(1, "frames/01.png", "Hello there."), sb.new_slide(2, "frames/02.png", "And again.")]
    sb.save(data, str(tmp_path / "storyboard.json"))
    tts.synthesize(str(tmp_path))
    assert [w["w"] for w in json.load(open(tmp_path / "audio" / "02.words.json"))] == ["And", "again"]


@pytest.mark.parametrize("voice", VOICES)
def test_no_local_model_stops_before_a_voice_is_paid_for(tmp_path, engines, no_network, monkeypatch, voice):
    import storyboard as sb
    monkeypatch.setattr(tts, "aligner_status", STATUS)
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "empty_hub"))
    with pytest.raises(SystemExit, match="hf download Systran/faster-whisper-small"):
        say.voice_one("Hello there.", str(tmp_path / "x.mp3"), voice, {"language": "en"})
    data = sb.new_storyboard()
    data["meta"].update({"voice": voice, "language": "en"})
    data["slides"] = [sb.new_slide(1, "frames/01.png", "Hello there.")]
    sb.save(data, str(tmp_path / "storyboard.json"))
    with pytest.raises(RuntimeError, match="faster-whisper"):
        tts.synthesize(str(tmp_path))
    assert engines == []


def test_a_clip_that_cannot_be_timed_is_a_failure_with_its_reason(tmp_path, engines, monkeypatch, capsys):
    import storyboard as sb
    import validate

    def align(said, target, language, model_dir):
        if "again" in said:
            raise ValueError("the clip does not say 'And again.'")
        return [{"w": w, "t": 0.1} for w, _a, _m in wa.tokens(said)]
    monkeypatch.setattr(wa, "align", align)
    with pytest.raises(SystemExit, match="does not say"):
        say.voice_one("And again.", str(tmp_path / "x.mp3"), "say:Samantha", {"language": "en"})
    data = sb.new_storyboard()
    data["meta"].update({"voice": "say:Samantha", "language": "en"})
    data["slides"] = [sb.new_slide(1, "frames/01.png", "Hello there."), sb.new_slide(2, "frames/02.png", "And again.")]
    sb.save(data, str(tmp_path / "storyboard.json"))
    monkeypatch.setattr(sys, "argv", ["tts.py", str(tmp_path)])
    with pytest.raises(SystemExit, match=r"no word times for scene\(s\) 2:"):
        tts.main()
    assert "scene 2 NOT TIMED" in capsys.readouterr().out
    untimed = lambda **k: [e for e in validate.check(str(tmp_path), **k)["errors"] if "have no word times" in e]  # noqa: E731
    assert len(untimed()) == 1 and "scene(s) 2 " in untimed()[0]
    assert not untimed(pre_tts=True)
    monkeypatch.setattr(wa, "align", lambda said, *a: [{"w": w, "t": 0.1} for w, _a, _m in wa.tokens(said)])
    monkeypatch.setattr(sys, "argv", ["tts.py", str(tmp_path), "--only", "2"])
    tts.main()                                                     # voiced again and timed
    assert not untimed()
    (tmp_path / "audio" / "01.words.json").unlink()                # lost later, or voiced before every engine was timed
    assert "scene(s) 1 " in untimed()[0]


# ---------- the real model, offline ----------

real = pytest.mark.skipif(sys.platform != "darwin" or bool(STATUS()[1]), reason="needs macOS `say` and the local model")


@real
def test_a_system_voice_makes_a_film_with_no_network(tmp_path, no_network, monkeypatch):
    """script.json -> say.py -> voice_assemble -> timeline.json, nothing faked. `say` had written AIFF into
    voice/<id>.mp3, so a film in a system voice stopped here."""
    import voice_assemble
    monkeypatch.setattr(wa, "align", ALIGN)
    monkeypatch.setattr(tts, "aligner_status", STATUS)
    (tmp_path / "script.json").write_text(json.dumps({"language": "en", "voice": "say:Samantha", "sequences": [
        {"name": "a", "lines": [{"id": "L1", "text": "Wait for it. Now look at this line."}]}]}), encoding="utf-8")
    assert say.main(["--lines", str(tmp_path / "script.json"), "--out-dir", str(tmp_path / "voice")]) == 0
    words = voice_assemble.assemble(str(tmp_path))["lines"][0]["words"]
    assert [w["w"] for w in words] == "Wait for it Now look at this line".split()
    t = [w["t"] for w in words]
    assert t == sorted(t) and t[3] - t[2] > .3                     # the full stop is heard


@real
@pytest.mark.parametrize("voice, language, text", [("Tingting", "zh", "不。"), ("Tingting", "zh", "都江堰，两千多年了。"),
                                                   ("Samantha", "en", "Why?")])
def test_a_short_line_said_correctly_is_never_refused(tmp_path, voice, language, text):
    """The model finds a one-word line, or a short one with a name in it, unlikely however well it is said."""
    if voice.lower() not in tts.say_voices():
        pytest.skip("no %s voice" % voice)
    clip = str(tmp_path / "a.wav")
    tts._say(text, clip, voice)
    words = ALIGN(text, clip, language, STATUS()[0])
    assert [w["w"] for w in words] == [w for w, _a, _m in wa.tokens(text)]
    assert words[0]["t"] == pytest.approx(wa.pauses(wa._pcm(clip))[0], abs=.02)      # it starts where the sound does


@real
@pytest.mark.parametrize("voice, language, text, wrong", [
    ("Tingting", "zh", "先等一等。看这条线，它在这里，突然往下掉。", "春天来了，院子里的花都开了，孩子们在树下玩。"),
    ("Samantha", "en", "Wait for it. Look at this line again, and count the small dots.",
     "My sister bought fresh bread this morning, and we ate it with butter and a little salt by the window."),
])
def test_a_shortened_pause_moves_the_next_word_and_nothing_before_it(tmp_path, no_network, voice, language, text, wrong):
    if voice.lower() not in tts.say_voices():
        pytest.skip("no %s voice" % voice)
    subprocess.run(["say", "-v", voice, "-o", str(tmp_path / "a.aiff"), text], check=True)
    x = wa._pcm(str(tmp_path / "a.aiff"))
    a, b = max(wa.pauses(x)[2], key=lambda s: s[1] - s[0])
    m, hole = (a + b) / 2, _still(.4)                              # the pause made 0.4 s longer, then 0.25 s shorter
    long = np.concatenate([x[:int(m * SR)], hole, x[int(m * SR):]])
    short = np.concatenate([x[:int(m * SR)], hole[:int(.15 * SR)], x[int(m * SR):]])
    mdir = STATUS()[0]
    t1, t2 = (np.array([w["t"] for w in ALIGN(text, _write(tmp_path / n, y), language, mdir)])
              for n, y in (("long.wav", long), ("short.wav", short)))
    after = t1 >= b + .4 - .03
    assert after.any() and not after.all()
    assert np.abs(t2 - t1)[~after].max() < .05, "a word before the pause moved"
    assert (t1 - t2)[after][0] == pytest.approx(.25, abs=.03), "the word after the pause did not follow its sound"
    with pytest.raises(ValueError, match="does not say"):
        ALIGN(wrong, str(tmp_path / "long.wav"), language, mdir)
