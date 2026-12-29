"""Sound-design backstops (#8): the two-track SFX(+BGM) layer. SFX are synthesized locally (deterministic
numpy — no API, no external assets); cues pin to beats with restraint; the mix uses huashu's frequency
isolation (SFX highpass 800 / BGM lowpass 4k / amix normalize=0) and is OPT-IN (meta.sound_design). The mix
itself is proven by a real render (peak -2.2dB, no clip); audio QUALITY must be auditioned by a human."""
import inspect
import re
import os
import shutil
import wave

import numpy as np
import pytest
import sfx

_SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(*p):
    return open(os.path.join(_SKILL, *p), encoding="utf-8").read()


def _scenes(n, dur_frames=150):
    return [{"durationInFrames": dur_frames,
             "shots": [{"startFrame": 0}, {"startFrame": 40}, {"startFrame": 90}],
             "stage": {"elements": [{"kind": "panel", "enterAtFrame": 40}]}} for _ in range(n)]


# ── synthesized cues (deterministic, in-range) ──────────────────────────────────────────────────────
def test_cues_synthesize_in_range():
    for name in ("click", "tick", "focus", "whoosh", "pop", "reveal", "riser", "impact", "sparkle"):
        c = sfx.cue(name)
        assert c is not None and len(c) > 0 and float(np.max(np.abs(c))) <= 1.0, "cue %s bad" % name


def test_cue_is_deterministic():
    assert np.array_equal(sfx.cue("whoosh"), sfx.cue("whoosh")), "synthesis must be deterministic (no RNG drift)"


def test_synth_pad_length_and_range():
    p = sfx.synth_pad(2)
    assert len(p) == 2 * sfx.SR and float(np.max(np.abs(p))) <= 1.0


# ── cue planning (beats + restraint) ────────────────────────────────────────────────────────────────
def test_plan_cues_marks_transitions_and_arrivals():
    names = [c[1] for c in sfx.plan_cues(_scenes(2), 30)]
    assert "whoosh" in names, "a scene transition gets a whoosh"
    assert "focus" in names, "an interior shot arrival gets a focus tick"


def test_plan_cues_respects_density_cap():
    cs = sfx.plan_cues(_scenes(20), 30)                 # 20 x 5s = 100s -> cap ~40
    names = [c[1] for c in cs]
    sentence = sum(names.count(n) for n in ("riser", "impact", "sparkle"))
    assert sentence == 3, "the closing sentence is never thinned by the cap"
    # the cap counts EVENTS: the three-part sentence is one landing and costs one slot
    assert len(cs) - sentence + 1 <= int(round((100.0 / 10.0) * 4)), \
        "must cap density (restraint: don't cue every beat)"


# ── the closing sentence: riser -> impact -> sparkle, pinned to the landing ─────────────────────────
def _film(n_scenes, last_dur=150):
    """The shape the real caller (render_remotion) sends: seams declared, the close's ONE shot at frame 0."""
    sc = [{"durationInFrames": 150, "transitionIn": None if i == 0 else {"type": "wipe"}} for i in range(n_scenes)]
    sc[-1]["durationInFrames"] = last_dur
    sc[-1]["shots"] = [{"startFrame": 0}]
    return sc


def test_closing_sentence_is_pinned_to_the_landing():
    cs = {n: t for t, n, g in sfx.plan_cues(_film(3), 30)}
    land = 2 * 150 / 30.0
    assert cs["impact"] == pytest.approx(land), "the impact IS the landing"
    # every planned time is where a cue PEAKS (build_sfx_track aligns by it): the riser's top is the landing, and the
    # build in front of it is the cue's own length
    assert cs["riser"] == pytest.approx(land), "the riser's peak is the landing"
    assert sfx._peak_seconds(sfx.cue("riser")) > 1.0, "the build climbs for over a second into the hit"
    assert cs["sparkle"] == pytest.approx(land + sfx.SENTENCE_SPARKLE_LAG / 30.0), "the glow follows by 25f"


def test_no_bell_closes_the_film():
    names = [c[1] for c in sfx.plan_cues(_film(3), 30)]
    assert "reveal" not in names, "a bell is a game sound (their case law) — the close lands on an impact"


def test_impact_on_the_seam_replaces_that_seam_whoosh():
    cs = sfx.plan_cues(_film(3), 30)
    seam2 = 2 * 150 / 30.0
    whooshes = [t for t, n, g in cs if n == "whoosh"]
    # a seam whoosh PEAKS on the seam's fastest frame, a frame early at most (EBU R37: audio ≤40 ms early)
    mid = 12 / 2.0 - 1.0
    assert any(abs(t - (150 / 30.0 + mid / 30.0)) < 1e-6 for t in whooshes), "the interior seam keeps its whoosh"
    assert not any(abs(t - (seam2 + mid / 30.0)) < 1e-6 for t in whooshes), \
        "the seam the impact lands on is voiced by the riser, not a whoosh over the hit"


def test_impact_is_the_loudest_cue():
    gains = {n: g for t, n, g in sfx.plan_cues(_film(3), 30)}
    assert gains["impact"] == max(gains.values()), "the impact is the film's loudness peak"


def test_sparkle_pulls_in_or_drops_when_the_film_ends_early(capsys):
    cs = {n: t for t, n, g in sfx.plan_cues(_film(3, last_dur=30), 30)}     # 1.0s of film after the landing
    assert "sparkle" in cs and cs["sparkle"] < cs["impact"] + sfx.SENTENCE_SPARKLE_LAG / 30.0 and \
        cs["sparkle"] <= 11.0 - sfx.SPARKLE_MIN_TAIL_S + 1e-9, "pulled in so it can ring"
    cs = {n: t for t, n, g in sfx.plan_cues(_film(3, last_dur=6), 30)}      # 0.2s: no room at all
    assert "sparkle" not in cs and "impact" in cs, "dropped, the sentence keeps its verb"
    assert "sparkle dropped" in capsys.readouterr().out, "and it says so"


def test_sentence_cues_are_deterministic():
    for n in ("riser", "impact", "sparkle"):
        assert np.array_equal(sfx.cue(n), sfx.cue(n))


def test_the_low_bus_carries_the_impact_body_and_stays_out_of_the_voice_band(tmp_path):
    """The SFX bus is highpassed at 800Hz; an impact's body is a 35-60Hz thump. Measured through the REAL graph:
    the two-band graph keeps the body and adds nothing to the 300Hz-3kHz voice band."""
    import subprocess, shutil
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg")
    d = str(tmp_path)
    total = 3.0
    sfx.build_sfx_track([(1.0, "impact", 0.95)], total, d + "/s.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x36:r=30", "-f", "lavfi",
                    "-i", "anullsrc=r=48000:cl=stereo", "-t", str(total), "-c:v", "libx264", "-c:a", "aac",
                    "-shortest", d + "/base.mp4"], check=True)

    def run(graph, out):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", d + "/base.mp4", "-i", d + "/s.wav", "-filter_complex",
                        graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "pcm_s16le", out], check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out, "-vn", "-ac", "1", "-ar", "48000", "-f", "f32le",
                        out + ".f32"], check=True)
        return np.fromfile(out + ".f32", dtype=np.float32)

    def band(x, lo, hi):
        X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / 48000.0)
        m = (f >= lo) & (f < hi)
        return float(np.sqrt(np.mean(np.abs(X[m]) ** 2)))

    # Measured BEFORE loudnorm: that stage is one global gain over the whole mix, so a louder impact (the
    # body is back) turns the entire film down a little and would read as the voice band "changing". The
    # split and its buses are the thing under test; loudnorm is the same stage in both graphs.
    import re
    strip = lambda g: re.sub(r",loudnorm=[^\[]*", "", g)
    one_band = "[1:a]highpass=f=800,volume=1.0[sfx];[0:a][sfx]amix=inputs=2:duration=first:normalize=0[a]"
    assert "loudnorm" not in strip(sfx.filtergraph(total, False)) and "asplit" in strip(sfx.filtergraph(total, False))
    a = run(one_band, d + "/one.mov")[48000:int(1.45 * 48000)]
    b = run(strip(sfx.filtergraph(total, False)), d + "/two.mov")[48000:int(1.45 * 48000)]
    assert band(b, 20, 110) > 20 * band(a, 20, 110), "the body survives the chain (it did not before)"
    assert abs(band(b, 300, 3000) - band(a, 300, 3000)) < 0.05 * band(a, 300, 3000), \
        "the low bus adds nothing to the voice band"


def test_a_scored_film_ships_a_no_bgm_twin(tmp_path):
    import subprocess, shutil
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg")
    d = str(tmp_path); mp4 = d + "/out.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x36:r=30", "-f", "lavfi",
                    "-i", "anullsrc=r=48000:cl=stereo", "-t", "4", "-c:v", "libx264", "-c:a", "aac", "-shortest",
                    mp4], check=True)
    scenes = [{"durationInFrames": 60, "transitionIn": None}, {"durationInFrames": 60, "transitionIn": {"type": "wipe"},
                                                                "shots": [{"startFrame": 0}]}]
    assert sfx.mix(d, mp4, scenes, {"sound_design": True, "bgm": "auto"}, 30)
    assert os.path.exists(d + "/out.nobgm.mp4"), "same cues, same frames, no music"


def test_plan_cues_sorted_by_time():
    cs = sfx.plan_cues(_scenes(3), 30)
    assert cs == sorted(cs, key=lambda c: c[0]), "cues are time-ordered for placement"


def test_build_sfx_track_writes_wav(tmp_path):
    w = str(tmp_path / "s.wav")
    assert sfx.build_sfx_track([(0.5, "click", 0.5), (1.0, "reveal", 0.7)], 3.0, w)
    with wave.open(w) as f:
        assert f.getframerate() == sfx.SR and f.getnframes() > 0


# ── mix contract (frequency isolation + opt-in) ─────────────────────────────────────────────────────
def test_mix_uses_frequency_isolation_and_no_normalize():
    src = _src("scripts", "sfx.py")
    assert "_SFX_HP = 800" in src and "_BGM_LP = 4000" in src, "huashu freq bands"
    assert "highpass=f=%d" in src and "lowpass=f=%d" in src, "SFX highpassed, BGM lowpassed"
    assert "normalize=0" in src and "loudnorm=I=" in src, "amix normalize=0 (keep dynamics) + loudnorm"


def test_sound_design_is_opt_in():
    src = _src("scripts", "render_remotion.py")
    assert 'meta.get("sound_design")' in src and "sfx.mix" in src, "the mix runs only when meta.sound_design is set"


def test_the_audio_chain_does_not_move_a_cue_off_its_frame():
    """Cues are planned FRAME-exactly and then handed to an encoder nobody had ever measured.

    A seam whoosh is placed 2 frames early on purpose; a chain that holds sound back by a frame and a half
    silently turns that anticipation into a late hit, and the only audio gate in the pipeline (`check_av`)
    compares TOTAL STREAM DURATIONS with a 0.3s tolerance — nine frames at 30fps, and blind to where a cue
    sits relative to the cut it punctuates either way.

    The obvious fix was to copy the reference implementation's compensation constant (it measured its own
    encoder holding a click back 2032 samples, ~1.27 frames). Measured HERE the chain moves a sound by
    exactly zero: ffmpeg signals the AAC priming and the decoder skips it, and loudnorm adds no net delay.
    Subtracting a borrowed 1.27 frames would have INTRODUCED the error. So the number is measured, not
    assumed — and this is the gate that notices when it stops being zero.
    """
    if sfx.np is None or not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("needs numpy + ffmpeg + ffprobe to send a click through the real chain")
    for has_bgm in (False, True):
        off = sfx.measure_offset(30, has_bgm=has_bgm)
        assert off is not None, "the chain could not be measured (bgm=%s)" % has_bgm
        assert abs(off) * 30 < 0.5, (
            "the audio chain moves a cue by %+.3f frames (bgm=%s) — a cue planned to the frame does not "
            "land on it" % (off * 30, has_bgm))


def test_the_probe_measures_the_chain_the_film_actually_uses():
    """A probe with its own copy of the filtergraph certifies a chain nothing renders through.

    That is the same shape as every other duplicated definition this repo has paid for, and here it would be
    invisible: the probe would report a clean zero forever while `mix()` grew a filter that delays the sound.
    """
    src = inspect.getsource(sfx)
    assert src.count("amix=inputs=") == 1, "the mix graph is written more than once"
    assert "_through_chain(inputs, dur, bool(bgm_wav)" in src, "mix() no longer renders through the shared chain"
    assert "_through_chain(ins, PROBE_SECONDS, has_bgm" in src, "the probe no longer measures the shared chain"
    # and the offset must actually be SUBTRACTED, not merely printed
    assert "t - lat" in src, "the measured offset is reported but never applied to the cue times"


def test_the_mix_is_delivered_at_48k_and_on_its_loudness_target(tmp_path):
    """Measured on the encoded file: the loudness pass used to upsample to 96 kHz and land 1.5 LU low."""
    import shutil
    import subprocess
    if sfx.np is None or not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("needs numpy + ffmpeg")
    np = sfx.np
    sr = sfx.SR
    t = np.arange(int(6 * sr)) / sr
    voice = (0.3 * np.sin(2 * np.pi * 220 * t) * (1 + np.sin(2 * np.pi * 3 * t)) / 2).astype(np.float32)
    sfx._write_wav(str(tmp_path / "v.wav"), voice)
    base = str(tmp_path / "base.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=160x90:r=30:d=6",
                    "-i", str(tmp_path / "v.wav"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", base], check=True)
    scenes = [{"durationInFrames": 90, "events": [{"t": 1.0, "name": "click"}]},
              {"durationInFrames": 90, "events": [{"t": 1.0, "name": "click"}]}]
    assert sfx.mix(str(tmp_path), base, scenes, {}, 30, events_only=True)
    rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                           "-of", "csv=p=0", base], capture_output=True, text=True).stdout.strip()
    assert rate == "48000", rate
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", base, "-af", "ebur128=peak=true", "-f", "null",
                          "-"], capture_output=True, text=True).stderr
    integ = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])
    assert abs(integ - sfx._TARGET_LUFS) <= 1.0, integ


# ── the music layer (scripts/beatgrid.py + scripts/score.py) ─────────────────────────────────────────────────────
def _seamed(n=4, dur=150, mark=True):
    sc = [{"durationInFrames": dur, "transitionIn": ({"type": "wipe"} if (mark and i) else None)} for i in range(n)]
    sc[-1]["shots"] = [{"startFrame": 0}]
    return sc


def test_whooshes_quantise_to_the_grid_inside_their_frame():
    """A marked seam's whoosh peaks a frame before the seam's middle (today's rule). With a grid it may take the seam's
    middle frame instead — never further — when that is where the beat is: the cut and the kick in one hit."""
    import beatgrid
    sc = _seamed()
    plain = [t for t, n, _g in sfx.plan_cues(sc, 30) if n == "whoosh"]
    assert plain == [pytest.approx(150 / 30 + 5 / 30), pytest.approx(300 / 30 + 5 / 30)]
    on_mid = beatgrid.BeatGrid(100, (156 / 30.0) % 0.6)            # a beat exactly on the first seam's middle frame
    q = [t for t, n, _g in sfx.plan_cues(sc, 30, grid=on_mid) if n == "whoosh"]
    assert q[0] == pytest.approx(156 / 30), "the peak moves onto the seam's middle frame — the beat"
    before = beatgrid.BeatGrid(100, (155 / 30.0) % 0.6)            # the beat a frame earlier: today's frame is right
    assert [t for t, n, _g in sfx.plan_cues(sc, 30, grid=before) if n == "whoosh"][0] == pytest.approx(155 / 30)
    for t, tc in zip(q, (156 / 30, 306 / 30)):
        assert tc - 1 / 30 - 1e-9 <= t <= tc + 1e-9, "a quantised whoosh never leaves its cut's one-frame window"


def test_a_film_without_music_keeps_its_graph():
    """No stems, no skip, no solo: the graph a music-free film renders through has none of the new parts."""
    for has_bgm in (False, True):
        g = sfx.filtergraph(12.0, has_bgm)
        assert "[pulse]" not in g and "atrim" not in g and "weights=" not in g
        assert "amix=inputs=%d" % (4 if has_bgm else 3) in g
    g = sfx.filtergraph(12.0, True, stems=True, bgm_skip=0.5)
    assert "[3:a]lowpass=f=%d" % sfx._PULSE_LP in g and "amix=inputs=5" in g and "atrim=start=0.500000" in g
    assert "atempo" not in g and "rubberband" not in g, "an author track is shifted, never stretched"


def _voice_film(path, seconds, sr=48000):
    """A stand-in narrated film: speech-band tone bursts with pauses between, under black video."""
    t = np.arange(int(seconds * sr)) / sr
    env = ((t % 3.0) < 2.2).astype(float) * (0.6 + 0.4 * np.sin(2 * np.pi * 4.0 * t) ** 2)
    v = (0.25 * env * (np.sin(2 * np.pi * 180 * t) + 0.5 * np.sin(2 * np.pi * 720 * t))).astype(np.float32)
    wav = path + ".wav"
    import score
    score.write_wav(wav, v, sr)
    import subprocess
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x36:r=30:d=%g" % seconds,
                    "-i", wav, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)


def test_a_scored_film_mixes_the_score_on_its_grid(tmp_path, capsys):
    """bgm 'auto' with a grid: the GENERATED score, written as two stems on that grid (re-detected < 10 ms), mixed
    under the voice by >= 10 LU while it speaks, delivered at 48 kHz on the loudness target, with a no-BGM twin."""
    import subprocess
    import beatgrid
    import score
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg")
    d = str(tmp_path)
    mp4 = d + "/out.mp4"
    _voice_film(mp4, 14.0)
    scenes = _seamed(n=3, dur=165)
    g = beatgrid.BeatGrid(112.5, 0.2)
    music = {"grid": g, "climax_s": 330 / 30.0, "bgm_skip_s": 0.0}
    assert sfx.mix(d, mp4, scenes, {"sound_design": True, "bgm": "auto", "title": "x"}, 30, music=music)
    log = capsys.readouterr().out
    assert "[sfx] score:" in log and "music under the voice" in log, log
    bed = beatgrid.load_audio(d + "/.sfx/_bgm.wav", 48000)
    pulse = beatgrid.load_audio(d + "/.sfx/_pulse.wav", 48000)
    assert beatgrid.verify_bed(bed + pulse, 48000, g, log=lambda m: None)["median_ms"] < beatgrid.BED_LIMIT_MS
    inputs = ["-i", d + "/out.nobgm.mp4", "-i", d + "/.sfx/_sfx.wav", "-i", d + "/.sfx/_bgm.wav", "-i",
              d + "/.sfx/_pulse.wav"]
    lu = sfx.music_under_voice(inputs, 14.0, stems=True)
    assert lu and lu["speech_lu"] >= 10.0, lu
    rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                           "-of", "csv=p=0", mp4], capture_output=True, text=True).stdout.strip()
    assert rate == "48000"
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", mp4, "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    assert abs(float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1]) - sfx._TARGET_LUFS) <= 1.0
    assert os.path.exists(d + "/out.nobgm.mp4")


def test_an_author_track_starts_where_its_grid_says(tmp_path):
    """An author's track is never stretched: its head is skipped by `bgm_skip_s` so its beats slide under the cuts.
    Measured on the chain's own music solo: the first kick lands `skip` earlier than in the track."""
    import subprocess
    import beatgrid
    import score
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg")
    d = str(tmp_path)
    sr = 48000
    track = np.zeros(int(8 * sr), np.float32)
    k = score.kick(sr).astype(np.float32)
    track[int(1.0 * sr): int(1.0 * sr) + len(k)] += k * 0.8
    score.write_wav(d + "/song.wav", track, sr)
    _voice_film(d + "/v.mp4", 6.0)
    score.write_wav(d + "/sfx.wav", np.zeros(int(6 * sr), np.float32), sr)
    for skip in (0.0, 0.25):
        g = sfx.filtergraph(6.0, True, bgm_skip=skip, solo="music")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", d + "/v.mp4", "-i", d + "/sfx.wav", "-i", d + "/song.wav",
                        "-filter_complex", g, "-map", "[a]", "-ac", "1", d + "/m%d.wav" % int(skip * 100)], check=True)
    a = beatgrid.load_audio(d + "/m0.wav", sr)
    b = beatgrid.load_audio(d + "/m25.wav", sr)
    onset = lambda x: int(np.argmax(np.abs(x) > 0.05 * np.max(np.abs(x))))   # noqa: E731
    assert abs((onset(a) - onset(b)) / sr - 0.25) < 0.002, (onset(a), onset(b))
    assert abs(len(a) - len(b)) < 0.01 * sr, "the same length out: shifted, not stretched"


def test_a_track_with_no_length_or_a_cue_past_the_end_is_refused(tmp_path):
    """Both wrote a silent file and said "1 cue(s) -> sfx.wav" (audit, 2026-12-29)."""
    import json
    import subprocess
    import sys
    script = sfx.__file__
    (tmp_path / "c.json").write_text(json.dumps([{"t": 3.0, "cue": "click"}]))
    for args, words in (((), "--seconds S is needed"), (("--seconds", "2"), "click at 3.00 s")):
        r = subprocess.run([sys.executable, script, "--cues", "c.json", "--out", "s.wav", *args], cwd=tmp_path,
                           capture_output=True, text=True)
        assert r.returncode == 2 and words in r.stderr and not (tmp_path / "s.wav").exists(), r.stdout + r.stderr
    r = subprocess.run([sys.executable, script, "--cues", "c.json", "--out", "s.wav", "--seconds", "4"], cwd=tmp_path,
                       capture_output=True, text=True)
    assert r.returncode == 0 and (tmp_path / "s.wav").exists(), r.stderr
