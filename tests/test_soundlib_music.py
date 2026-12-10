"""The music library (soundlib.py music / fit, 2026-12-09): tracks ranked by how their tags fit the film's tone and
subject, and a track put on the film's clock — stretched onto its bpm, its first downbeat on t=0, cut to length;
a stretch past ±15 %, a track shorter than the film and an unfetched track are refused, never quietly wrong."""
import json
import subprocess

import numpy as np
import pytest

import beatgrid
import soundlib

SR = 44100


def _clicks(path, bpm, seconds, first=0.25):
    x = np.zeros(int(seconds * SR), np.float32)
    k = np.exp(-np.arange(int(0.03 * SR)) / (0.004 * SR)) * np.sin(2 * np.pi * 90 * np.arange(int(0.03 * SR)) / SR)
    t = first
    while t < seconds - 0.05:
        i = int(t * SR)
        x[i:i + len(k)] += k.astype(np.float32)
        t += 60.0 / bpm
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", str(path)],
                   input=x.tobytes(), check=True)


@pytest.fixture
def lib(tmp_path, monkeypatch):
    cat = {"sources": {"mixkit": {"licence": "L", "licence_url": "U"}}, "sfx_map": {},
           "music": [{"id": "1", "title": "Calm", "genre": "chill", "mood": "relaxed, warm", "fits": "education app",
                      "bpm": 120.0, "energy": "gentle", "seconds": 30, "url": "u1", "sha256": "x"},
                     {"id": "2", "title": "Drive", "genre": "tech-house", "mood": "driving, energetic",
                      "fits": "tech launch", "bpm": 150.0, "energy": "flat", "seconds": 30, "url": "u2", "sha256": "y"},
                     {"id": "3", "title": "Short", "genre": "house", "mood": "warm", "fits": "app", "bpm": 120.0,
                      "energy": "flat", "seconds": 5, "url": "u3", "sha256": "z"}]}
    cp = tmp_path / "catalog.json"
    cp.write_text(json.dumps(cat))
    monkeypatch.setattr(soundlib, "CATALOG", str(cp))
    d = tmp_path / "sound"
    (d / "music").mkdir(parents=True)
    _clicks(d / "music" / "t1.wav", 120.0, 30.0)
    (d / "manifest.json").write_text(json.dumps({"sfx": {}, "music": {"1": {"file": "music/t1.wav"},
                                                                        "2": {"file": "music/t1.wav"}}}))
    monkeypatch.setenv("TTV_SOUND_DIR", str(d))
    film = tmp_path / "film"
    (film / "audio").mkdir(parents=True)
    return film


def _clock(film, bpm, seconds):
    (film / "timeline.json").write_text(json.dumps({"duration": seconds, "bpm": bpm, "lines": []}))


def test_tags_rank_the_fitting_track_first(lib):
    ranked = soundlib.music_rank(mood="warm relaxed", fits="an education app", bpm=112)
    assert ranked[0][1]["id"] == "1" and "fits: app, education" in ranked[0][2]
    assert next(r for r in ranked if r[1]["id"] == "2")[0] < 0          # 150 → 112 is past ±15 %: pushed down


def test_fit_puts_the_track_on_the_films_clock(lib):
    _clock(lib, 112, 12.0)
    out, ratio, start = soundlib.fit("1", str(lib))
    assert abs(ratio - 112 / 120) < 1e-6
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                               capture_output=True, text=True).stdout)
    assert abs(dur - 12.0) < 0.05
    g = beatgrid.detect(out, log=lambda *a: None)
    assert g is not None and abs(g.bpm - 112) < 0.6
    beat = 60.0 / g.bpm
    phase = g.offset_s % beat
    assert min(phase, beat - phase) < 0.03                               # a beat on t=0
    assert json.load(open(out[:-4] + ".credits.json"))[0]["what"] == "Music"


def test_fit_refuses_what_would_sound_wrong(lib):
    _clock(lib, 112, 12.0)
    with pytest.raises(soundlib.LibraryError, match="stretch"):
        soundlib.fit("2", str(lib))                                       # 150 bpm onto 112
    with pytest.raises(soundlib.LibraryError, match="longer"):
        soundlib.fit("3", str(lib))                                       # 5 s track, 12 s film
    with pytest.raises(soundlib.LibraryError, match="no track"):
        soundlib.fit("9", str(lib))


def test_a_track_another_film_uses_ranks_lower_and_says_where(lib, tmp_path):
    _clock(lib, 120, 12.0)
    soundlib.fit("1", str(lib))                                           # this film takes track 1
    other = tmp_path / "other"
    (other / "audio").mkdir(parents=True)
    _clock(other, 120, 12.0)
    first = soundlib.music_rank(mood="warm relaxed", fits="an education app", bpm=120, film_dir=str(other))
    t1 = next(r for r in first if r[1]["id"] == "1")
    own = soundlib.music_rank(mood="warm relaxed", fits="an education app", bpm=120, film_dir=str(lib))
    assert own[0][1]["id"] == "1" and "already used" not in own[0][2]  # its own earlier fit is not held against it
    assert "already used in film" in t1[2] and t1[0] == own[0][0] - 3  # the other film sees track 1 taken, ranked lower
    soundlib.fit("1", str(lib))                                           # a re-fit does not count twice
    assert soundlib.used_tracks()["1"] == [(str(lib), soundlib.used_tracks()["1"][0][1])]


def test_the_shipped_catalog_is_complete_and_its_tempos_are_ones_fit_can_use():
    cat = json.load(open(soundlib.CATALOG, encoding="utf-8"))
    ids = [t["id"] for t in cat["music"]]
    assert len(ids) == len(set(ids)) >= 40
    for t in cat["music"]:
        assert {"id", "title", "genre", "mood", "fits", "bpm", "energy", "seconds", "url", "sha256"} <= set(t), t["id"]
        assert t["url"] == "https://assets.mixkit.co/music/%s/%s.mp3" % (t["id"], t["id"]) and len(t["sha256"]) == 64
        assert t["bpm"] is None or 60 <= t["bpm"] <= 180, t["id"]           # fit stretches only within ±15 % of it
        assert t["seconds"] >= 100, t["id"]
