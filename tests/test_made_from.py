"""made_from: a later change is seen by its content, wherever the file is, and every tool gives the same answer. Each case
is one that shipped the old film with every tool green (audit, 2026-12-29)."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import film_status  # noqa: E402
import made_from as mf  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
needs_chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")


def run(script, *args):
    return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", script), *map(str, args)], capture_output=True,
                          text=True, timeout=300)


# the code lives in film/, the clock is read while the page runs: neither was on the list film_status watched
PAGE = """<!doctype html><html><head><meta name="film-size" content="640x360"></head><body style="margin:0;background:#103050">
<canvas id=c width=640 height=360></canvas><script src="film/film.js"></script></body></html>"""
CODE = """const g = document.getElementById('c').getContext('2d'); let T = {};
window.filmReady = fetch('timeline.json').then((r) => r.json()).then((t) => { T = t; return 'ok'; });
window.filmShots = [{id: 's1', start: 0, end: 1}, {id: 's2', start: 1, end: 2}];
window.seek = (t) => { g.fillStyle = '#103050'; g.fillRect(0, 0, 640, 360); g.fillStyle = '#ffffff';
  g.fillRect(40 + 100 * t, 150, 60, 60); %s };"""
FLASH = "if (t > 0.42 && t < 0.52) { g.fillStyle = '#ffcc00'; g.fillRect(400, 40, 180, 40); }"      # frames 13-15


def film(d, sound=True, seconds=2):
    d.mkdir(exist_ok=True)
    lines = [{"id": "l1", "text": "One line.", "start": 0.2, "end": 1.2, "words": [{"w": "One", "t": 0.2}, {"w": "line", "t": 0.6}]}]
    (d / "script.json").write_text(json.dumps({"sequences": [{"name": "a", "lines": [{"id": "l1", "text": "One line."}]}]}))
    (d / "timeline.json").write_text(json.dumps({"fps": 30, "duration": seconds, "lines": lines}))
    (d / "film.html").write_text(PAGE)
    (d / "film").mkdir(exist_ok=True)
    (d / "film" / "film.js").write_text(CODE % "")
    if sound:
        (d / "audio").mkdir(exist_ok=True)
        tone(d / "audio" / "voice.wav", 330, seconds)
        assert run("mix.py", "--voice", d / "audio" / "voice.wav", "--out", d / "audio" / "mix.wav").returncode == 0
    return d


def tone(path, f, seconds):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=f=%d:r=48000:d=%g,volume='0.5+0.4*sin(9*t)':eval=frame" % (f, seconds), str(path)], check=True)


def frames(video):
    return int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of",
                               "csv=p=0", str(video)], capture_output=True, text=True).stdout.strip().strip(","))


@needs_chrome
def test_an_edit_anywhere_the_page_loads_from_reaches_the_film_even_three_frames_of_it(tmp_path):
    d = film(tmp_path / "a film [v2]")                              # brackets: a glob read the folder's own name as a pattern
    assert run("film_frames.py", d, "--probe", "0").returncode == 0
    assert set(mf.read(d)["frames"]["work/frames"]["sets"].popitem()[1]["files"]) >= {"film.html", "film/film.js", "timeline.json"}
    plan = json.loads((d / "_plan.json").read_text())
    assert (plan["frames"], plan["cuts"], [s["id"] for s in plan["segments"]]) == (60, [30], ["s1", "s2"])
    r = run("film_deliver.py", d, "--encode", "--no-copy")
    assert r.returncode == 0 and "drawing them again" not in r.stdout, r.stdout + r.stderr
    assert mf.chain(str(d)) == {"voice": None, "frames": None, "mix": None, "film": None}

    os.utime(d / "film" / "film.js")                                # saved again with nothing changed: nothing to do
    assert mf.frames_state(str(d))["stale"] == []

    (d / "film" / "film.js").write_text(CODE % FLASH)               # three frames of it, in no folder anybody listed
    assert "film/film.js" in mf.chain(str(d))["frames"]
    step = next(s for s in film_status.status(str(d))["steps"] if s["step"] == "6 frames")
    assert step["state"] == "stale" and "film/film.js" in step["why"], step
    r = run("film_deliver.py", d, "--no-copy")
    assert "WARN final.mp4 is not the film on disk" in r.stdout, r.stdout + r.stderr
    home = run("film_deliver.py", d)
    assert home.returncode == 1 and "NOT delivered" in home.stderr, home.stdout + home.stderr
    r = run("film_deliver.py", d, "--encode", "--no-copy")
    assert r.returncode == 0 and "3 of them changed: f_00013-00015" in r.stdout, r.stdout + r.stderr
    assert not any(mf.chain(str(d)).values()), mf.chain(str(d))

    (d / "work" / "frames" / "f_00060.jpg").write_bytes((d / "work" / "frames" / "f_00059.jpg").read_bytes())      # left from a longer cut
    m = json.loads((d / "_made.json").read_text())
    k = "old"
    m["frames"]["work/frames"]["sets"][k] = {"page": "film.html", "fps": 30, "files": {"film.html": {"sha1": "0", "size": 1, "mtime_ns": 1}}}
    m["frames"]["work/frames"]["ranges"].append([60, 61, k])
    (d / "_made.json").write_text(json.dumps(m))
    assert mf.frames_state(str(d))["stale"] == [(60, 60)]
    r = run("film_deliver.py", d, "--no-copy")
    assert "is not the film on disk" not in r.stdout, r.stdout + r.stderr

    tl = json.loads((d / "timeline.json").read_text())              # the clock the page reads while it runs
    (d / "timeline.json").write_text(json.dumps(dict(tl, note="moved")))
    assert "timeline.json" in mf.chain(str(d))["frames"]


@needs_chrome
def test_a_render_that_dies_leaves_no_frame_vouched_for(tmp_path):
    d = film(tmp_path / "f", sound=False)
    assert run("film_frames.py", d, "--probe", "0").returncode == 0
    (d / "film" / "film.js").write_text(CODE % "if (t > 1) throw new Error('boom');")
    assert run("film_frames.py", d, "--probe", "0", "--workers", "1").returncode == 2
    (d / "film" / "film.js").write_text(CODE % "")                  # the code is back; the first half was drawn by the other
    assert mf.frames_state(str(d))["unknown"] == [(0, 59)]


def test_a_file_written_while_the_page_was_reading_it_vouches_for_nothing(tmp_path):
    p = tmp_path / "a.js"
    p.write_text("1")
    assert not mf.same(str(p), dict(mf.stamp(str(p)), torn=True)) and mf.same(str(p), mf.stamp(str(p)))
    assert mf.changed(str(tmp_path), {"gone.json": None}) == []      # asked for, not there, and still not there
    (tmp_path / "gone.json").write_text("{}")
    assert mf.changed(str(tmp_path), {"gone.json": None}) == ["gone.json"]


def test_a_mix_of_an_earlier_voice_is_stale_and_red(tmp_path):
    d = film(tmp_path / "f")
    assert mf.mix_stale(str(d)) is None
    tone(d / "audio" / "voice.wav", 550, 2)                         # re-voiced, not mixed again: it said OK, no music to judge
    os.utime(d / "audio" / "voice.wav", (1, 1))                     # by content, whatever the clocks say
    assert "audio/voice.wav changed" in mf.mix_stale(str(d))
    r = run("mix.py", "--check", d)
    assert r.returncode == 1 and "run mix.py again" in r.stdout, r.stdout
    step = next(s for s in film_status.status(str(d))["steps"] if s["step"].startswith("7 sound"))
    assert step["state"] == "stale", step


def test_a_script_that_says_other_words_than_the_voice(tmp_path):
    d = film(tmp_path / "f", sound=False)
    assert mf.voice_stale(str(d)) is None
    s = json.loads((d / "script.json").read_text())
    (d / "script.json").write_text(json.dumps(dict(s, target_seconds=60)))      # nothing spoken changed
    assert mf.voice_stale(str(d)) is None
    s["sequences"][0]["lines"][0]["text"] = "Another line."
    (d / "script.json").write_text(json.dumps(s))
    assert "l1" in mf.voice_stale(str(d))


def test_two_builders_write_the_record_at_once(tmp_path):
    code = ("import sys; sys.path.insert(0, %r); import made_from as m\nk = int(sys.argv[2])\n"
            "for n in range(20): m.frames_done(sys.argv[1], 'work/frames', [k * 100 + n], 'film.html', 30, {})" % os.path.join(ROOT, "scripts"))
    ps = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path), str(k)]) for k in range(4)]
    assert [p.wait(60) for p in ps] == [0] * 4
    got = mf.read(str(tmp_path))["frames"]["work/frames"]["ranges"]
    assert [(a, b) for a, b, _k in got] == [(0, 20), (100, 120), (200, 220), (300, 320)], got


def test_a_check_of_an_earlier_encode_is_not_a_check_of_this_one(tmp_path):
    import film_qc
    v = tmp_path / "final.mp4"
    v.write_bytes(b"one")
    film_qc.record(str(tmp_path), str(v), {"flash": False, "glide": True}, True)
    assert mf.qc_state(str(tmp_path), "final.mp4") == (True, None)
    v.write_bytes(b"two")                                           # fixed, encoded again, only the red run again
    film_qc.record(str(tmp_path), str(v), {"glide": False}, False)
    ok, why = mf.qc_state(str(tmp_path), "final.mp4")
    assert not ok and "flash" in why and "glide" not in why, why
    film_qc.record(str(tmp_path), str(v), {"flash": False, "glide": False}, True)
    assert mf.qc_state(str(tmp_path), "final.mp4") == (True, None)
