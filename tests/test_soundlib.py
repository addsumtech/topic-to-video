"""soundlib: the recorded SFX library — the fetch and its licence records, the sha256 pin, the bank sfx.py plays and the
credits — on generated sounds, never the network."""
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
import sfx  # noqa: E402
import soundlib  # noqa: E402

pytest.importorskip("scipy")


def _wav_bytes(x, sr):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()


@pytest.fixture()
def fake_sources(tmp_path, monkeypatch):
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
    cat = {"sources": {"kenney": {"licence": "CC0 1.0", "licence_url": "u"}},
           "sfx_packs": [{"id": "kenney-ui-audio", "title": "UI Audio", "author": "Kenney", "page": "https://k/ui",
                          "download_id": "id1", "sha256": None}],
           "sfx_map": {"click": [[["kenney-ui-audio/mouseclick1", 0.0, 1.0],
                                  ["kenney-ui-audio/mouserelease1", 0.082, 0.55]]],
                       "key": ["kenney-ui-audio/click3"]}}
    served = {"https://k/ui": b"<html><b>CC0 License</b></html>",
              "https://kenney.nl/download-link/id1": json.dumps({"url": "https://k/zip"}).encode(),
              "https://k/zip": zb.getvalue()}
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
    assert "CC0" in (lib / "licences" / "kenney-ui-audio.txt").read_text()
    s = json.load(open(lib / "manifest.json"))["sfx"]["kenney-ui-audio/click3"]
    assert s["sha256"] and s["licence"] == "CC0 1.0" and s["duration"] > 0 and (lib / s["wav"]).is_file()


def test_a_changed_source_is_refused(fake_sources):
    _tmp, cat = fake_sources
    cat["sfx_packs"][0]["sha256"] = "0" * 64
    with pytest.raises(soundlib.LibraryError, match="sha256"):
        soundlib.fetch(log=lambda m: None)


def test_sfx_bank_takes_are_level_matched_and_mixed_with_synth_cues(fake_sources, tmp_path):
    soundlib.fetch(log=lambda m: None)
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
    json.dump([{"what": "SFX", "title": "T", "author": "A", "source": "s", "licence": "CC0 1.0",
                "licence_url": "u", "files": ["click3"]}], open(d / "audio" / "sfx.credits.json", "w"))
    soundlib.credits(str(d), write=True)
    soundlib.credits(str(d), write=True)
    txt = (d / "NOTES.md").read_text()
    assert txt.count("## Sound credits") == 1 and "- old" not in txt and "## Later\nkept" in txt
    assert '"T" by A' in txt
