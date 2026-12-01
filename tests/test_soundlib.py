"""soundlib: a library track's grid, ending and cut, the SFX bank, the fetch and the credits — on a generated fixture,
never the network."""
import io
import json
import os
import sys
import wave
import zipfile

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beatgrid  # noqa: E402
import sfx  # noqa: E402
import soundlib  # noqa: E402

pytest.importorskip("scipy")
SR = soundlib.SR
BPM, LEAD, HIT_BAR, BARS = 104.0, 0.37, 26, 30      # the hit on bar 26 of the track's grid; nothing after it but ring


def _track(ending=True, bpm=BPM, lead=LEAD, seconds=None):
    """A drum-and-bass groove: kick on every beat (beat one louder, with a bass note), hats on the eighths; with
    `ending` it stops on a final hit (kick + chord) at bar HIT_BAR and rings out for 3 s."""
    per = 60.0 / bpm
    hit_t = lead + HIT_BAR * 4 * per
    n = int((seconds or hit_t + 3.5) * SR)
    x = np.zeros(n)
    rng = np.random.default_rng(3)
    t = np.arange(int(0.4 * SR)) / SR
    kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-t / 0.03)) * t) * np.exp(-t / 0.12)
    bass = np.sin(2 * np.pi * 55 * t) * np.exp(-t / 0.25)
    hat = rng.standard_normal(int(0.04 * SR)) * np.exp(-np.arange(int(0.04 * SR)) / (0.008 * SR))
    hat = np.diff(hat, prepend=0.0)

    def put(at, s, g):
        i = int(round(at * SR))
        if 0 <= i < n:
            j = min(n, i + len(s))
            x[i:j] += g * s[: j - i]
    k = 0
    while True:
        tb = lead + k * per
        if tb >= (hit_t if ending else n / SR):
            break
        down = k % 4 == 0
        put(tb, kick, 1.0 if down else 0.6)
        if down:
            put(tb, bass, 0.5)
        put(tb + per / 2, hat, 0.15)
        put(tb, hat, 0.1)
        k += 1
    if ending:
        tt = np.arange(int(3.2 * SR)) / SR
        chord = sum(np.sin(2 * np.pi * f * tt) for f in (220.0, 277.2, 329.6)) * np.exp(-tt / 0.8) * 0.3
        put(hit_t, kick, 1.2)
        put(hit_t, chord, 1.0)
    return x, hit_t


@pytest.fixture(scope="module")
def analysed():
    x, hit_t = _track()
    return soundlib.analyse(x, SR), x, hit_t


def test_analyse_finds_the_tempo_beat_one_and_the_final_hit(analysed):
    a, _x, hit_t = analysed
    assert abs(a["bpm"] / BPM - 1) < 0.002, a["bpm"]
    bar = 240.0 / BPM
    # beat one, not just a beat: the first downbeat is LEAD (mod a bar)
    off = (a["first_downbeat_s"] - LEAD + bar / 2) % bar - bar / 2
    assert abs(off) < 0.015, (a["first_downbeat_s"], a["grid"])
    assert a["ending"]["kind"] == "hit", a["ending"]
    assert abs(a["ending"]["hit_s"] - hit_t) < 0.02, (a["ending"], hit_t)


def test_a_fade_out_has_no_hit_and_a_drone_is_refused():
    x, _ = _track(ending=False, seconds=75.0)
    x *= np.clip((x.size / SR - np.arange(x.size) / SR) / 12.0, 0.0, 1.0)       # a 12 s fade to silence
    a = soundlib.analyse(x, SR)
    assert a["ending"]["kind"] == "button", a["ending"]
    t = np.arange(40 * SR) / SR
    assert "refused" in soundlib.analyse(0.3 * np.sin(2 * np.pi * 110 * t), SR)


def _film_beats_error(y, grid):
    """Re-detect the cut's own beats; median distance (ms) to the beats the cut says it has."""
    g = beatgrid.detect(y.mean(axis=1), sr=SR, bpm_range=(BPM * 0.97, BPM * 1.03), log=lambda m: None)
    assert g is not None
    det = np.array([b for b in g.info["beats"] if b < grid["hit_s"]])
    ref = np.array(grid["beats"])
    return float(np.median([np.min(np.abs(ref - b)) for b in det])) * 1000.0


def test_cut_ends_on_the_tracks_own_hit_on_the_film_grid(analysed):
    a, x, _hit = analysed
    secs = 21.0
    plan = soundlib.plan_cut(a, secs)
    bar = 240.0 / a["bpm"]
    assert plan["kind"] == "hit" and plan["hit_film_s"] <= secs - soundlib.RING_MIN + 1e-6
    assert plan["hit_film_s"] > secs - soundlib.RING_MIN - bar             # as late as the bars allow
    assert plan["jump_bars"] % 4 == 0 and plan["jump_bars"] > 0            # whole phrases skipped
    y = soundlib.render_cut(np.stack([x, x], axis=1), plan, secs)
    assert len(y) == int(round(secs * SR))
    grid = soundlib.film_grid(plan, secs)
    assert grid["hit_s"] in grid["downbeats"]
    assert _film_beats_error(y, grid) < 10.0
    # the hit is in the cut where the grid says: the chord (220 Hz and up) rings from it
    h = int(grid["hit_s"] * SR)
    before = np.sqrt(np.mean(y[h - int(0.3 * SR): h - int(0.05 * SR), 0] ** 2))
    after = np.sqrt(np.mean(y[h + int(0.3 * SR): h + int(0.6 * SR), 0] ** 2))
    assert after > 1.5 * before
    # nothing after the ring but the end of the film: the last 0.4 s fades only the ring
    assert np.max(np.abs(y[-10:])) < 1e-3


def test_cuts_set_the_pickup_and_a_hit_target_picks_the_downbeat(analysed):
    a = analysed[0]
    per = 60.0 / a["bpm"]
    pre = 0.213
    cuts = [pre + k * per + d for k, d in ((3, 0.01), (9, -0.012), (14, 0.004), (22, 0.0))]
    assert abs(soundlib.align(cuts, per) - pre) < 0.01
    plan = soundlib.plan_cut(a, 30.0, cuts=cuts, hit=17.0)
    assert abs(plan["hit_film_s"] - 17.0) <= 2 * per                          # the nearest downbeat to the target
    assert abs(((plan["pre"] - pre) / per) - round((plan["pre"] - pre) / per)) < 0.02   # cuts still on beats


def test_button_ending_decays_from_a_phrase_downbeat(analysed):
    a, x, _ = analysed
    b = dict(a, ending={"kind": "button", "end_s": a["ending"]["end_s"]})
    plan = soundlib.plan_cut(b, 16.0)
    assert plan["kind"] == "button"
    y = soundlib.render_cut(np.stack([x, x], axis=1), plan, 16.0)
    h = int(plan["hit_film_s"] * SR)
    peak = np.max(np.abs(y[h: h + int(0.1 * SR)]))
    late = np.max(np.abs(y[h + int(0.55 * SR): h + int(0.6 * SR)]))             # before the film's last 0.4 s
    assert plan["hit_film_s"] <= 16.0 - soundlib.RING_MIN and late < peak * 10 ** (-12 / 20.0)


def test_a_film_longer_than_the_track_is_refused(analysed):
    with pytest.raises(ValueError):
        soundlib.plan_cut(analysed[0], 120.0)


def _wav_bytes(x, sr):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()


@pytest.fixture()
def fake_sources(tmp_path, monkeypatch, analysed):
    """The catalog's sources served from memory (ffmpeg reads a WAV whatever its name says)."""
    monkeypatch.setenv("TTV_SOUND_DIR", str(tmp_path / "lib"))
    t = np.arange(int(0.05 * 44100)) / 44100
    snd = _wav_bytes(np.sin(2 * np.pi * 3000 * t) * np.exp(-t / 0.01) * 0.5, 44100)
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, "w") as z:
        for name in ("mouseclick1", "mouserelease1", "click3"):
            z.writestr("Audio/%s.ogg" % name, snd)
        z.writestr("../../evil.ogg", snd)                                 # never written outside the pack
        z.writestr("License.txt", "License (Creative Commons Zero, CC0)")
    music = _wav_bytes(0.5 * analysed[1], SR)
    cat = {"sources": {"freepd": {"name": "FreePD", "licence": "CC0 1.0", "licence_url": "u", "page": "p",
                                  "archived_page": "http://web.archive.org/web/1/https://freepd.com/",
                                  "licence_seen": "s", "note": "n"},
                       "kenney": {"licence": "CC0 1.0", "licence_url": "u"}},
           "music": [{"id": "fx", "title": "Fixture", "author": "A", "file": "Fixture.mp3", "category": "c",
                      "description": "d", "sha256": None}],
           "music_url": "https://m/{file}",
           "sfx_packs": [{"id": "kenney-ui-audio", "title": "UI Audio", "author": "Kenney", "page": "https://k/ui",
                          "download_id": "id1", "sha256": None}],
           "sfx_map": {"click": [[["kenney-ui-audio/mouseclick1", 0.0, 1.0],
                                  ["kenney-ui-audio/mouserelease1", 0.082, 0.55]]],
                       "key": ["kenney-ui-audio/click3"]}}
    served = {"https://k/ui": b"<html><b>CC0 License</b></html>",
              "https://kenney.nl/download-link/id1": json.dumps({"url": "https://k/zip"}).encode(),
              "https://k/zip": zb.getvalue(),
              "http://web.archive.org/web/1id_/https://freepd.com/":
                  b"<p>This music is all licensed CC0 1.0 Universal Public Domain Dedication.</p>",
              "https://m/Fixture.mp3": music}
    monkeypatch.setattr(soundlib, "catalog", lambda: cat)
    monkeypatch.setattr(soundlib, "_get", lambda url, headers=None: (served[url], url))
    return tmp_path, cat


def test_fetch_writes_the_manifest_and_licence_records(fake_sources):
    tmp, _cat = fake_sources
    man = soundlib.fetch(log=lambda m: None)
    lib = tmp / "lib"
    assert set(man["sfx"]) == {"kenney-ui-audio/mouseclick1", "kenney-ui-audio/mouserelease1",
                               "kenney-ui-audio/click3"}
    assert not (tmp / "evil.ogg").exists() and not (lib / "evil.ogg").exists()
    m = man["music"]["fx"]
    assert abs(m["bpm"] / BPM - 1) < 0.002 and m["ending"]["kind"] == "hit"
    for k in ("source", "licence", "sha256", "duration", "beats", "downbeats", "title", "author"):
        assert m[k], k
    assert "CC0" in (lib / "licences" / "kenney-ui-audio.txt").read_text()
    assert "CC0 1.0 Universal" in (lib / "licences" / "freepd.txt").read_text()
    assert json.load(open(lib / "manifest.json"))["music"]["fx"]["sha256"] == m["sha256"]


def test_a_changed_source_is_refused(fake_sources):
    _tmp, cat = fake_sources
    cat["sfx_packs"][0]["sha256"] = "0" * 64
    with pytest.raises(soundlib.LibraryError, match="sha256"):
        soundlib.fetch(only="sfx", log=lambda m: None)


def test_sfx_bank_takes_are_level_matched_and_mixed_with_synth_cues(fake_sources, tmp_path):
    soundlib.fetch(only="sfx", log=lambda m: None)
    bank, used = soundlib.sfx_bank(log=lambda m: None)
    assert set(bank) == {"click", "key"} and used["click"] == ["kenney-ui-audio/mouseclick1",
                                                               "kenney-ui-audio/mouserelease1"]
    for name, takes in bank.items():
        assert abs(float(np.max(np.abs(takes[0]))) - float(np.max(np.abs(sfx.cue(name))))) < 1e-3
    # the click take is two layers, 82 ms apart
    assert len(bank["click"][0]) >= int(0.082 * sfx.SR)
    out = str(tmp_path / "sfx.wav")
    assert sfx.build_sfx_track([(0.5, "click", 0.8), (1.0, "whoosh", 0.4), (1.5, "key", 0.5)], 3.0, out, bank=bank)
    cr = soundlib.sfx_credits(used["click"] + used["key"])
    assert cr[0]["files"] == ["click3", "mouseclick1", "mouserelease1"] and cr[0]["licence"] == "CC0 1.0"


def test_without_a_library_it_says_what_to_run(tmp_path, monkeypatch):
    monkeypatch.setenv("TTV_SOUND_DIR", str(tmp_path / "none"))
    with pytest.raises(soundlib.LibraryError, match="soundlib.py fetch"):
        soundlib.manifest()


def test_credits_section_is_written_once(tmp_path):
    d = tmp_path / "film"
    (d / "audio").mkdir(parents=True)
    (d / "NOTES.md").write_text("# Film\n\nbody\n\n## Sound credits\n\n- old\n\n## Later\nkept\n")
    json.dump([{"what": "music", "title": "T", "author": "A", "source": "s", "licence": "CC0 1.0",
                "licence_url": "u"}], open(d / "audio" / "music.credits.json", "w"))
    soundlib.credits(str(d), write=True)
    soundlib.credits(str(d), write=True)
    txt = (d / "NOTES.md").read_text()
    assert txt.count("## Sound credits") == 1 and "- old" not in txt and "## Later\nkept" in txt
    assert '"T" by A' in txt
