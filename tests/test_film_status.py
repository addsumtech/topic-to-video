"""film_status: a stopped film's folder says what is done, what is stale and what comes next (the MRI run stopped at a
usage limit mid-fix, 2026-11-19, and picking it up meant reading transcripts); film_qc leaves the record it reads."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import film_qc  # noqa: E402
import film_status as fs  # noqa: E402
import made_from  # noqa: E402

WRITTEN = {
    "_plan.json": {"video": "final.mp4", "fps": 30, "frames": 2},
    "script.json": {"sequences": [{"name": "a", "lines": [{"id": "l1", "text": "One."}]}]},
    "timeline.json": {"fps": 30, "duration": 0.0667, "lines": [{"id": "l1", "text": "One.", "start": 0, "end": 0.05}]}}


def _put(d, rel, t, text="x"):
    p = d / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    os.utime(p, (t, t))


def _film(d, upto, t0=1_000_000):
    """A folder written step by step, one minute apart, up to `upto` files of the director path."""
    order = ["NOTES.md", "brief.json", "content_plan.json", "script.json", "timeline.json", "design/concepts.md",
             "design/keyframes.jpg", "design/animatic.mp4", "film.html", "shots/s01.js", "_plan.json",
             "work/frames/f_00000.jpg", "work/frames/f_00001.jpg", "audio/mix.wav", "final.mp4", "final.share.mp4",
             "final.srt", "out.cover.png"]
    for k, rel in enumerate(order[:upto]):
        _put(d, rel, t0 + 60 * k, json.dumps(WRITTEN[rel]) if rel in WRITTEN else "x")
    return t0 + 60 * upto


def _state(d):
    return {s["step"]: s["state"] for s in fs.status(str(d))["steps"]}


def test_a_film_stopped_after_its_frames_goes_on_to_the_sound(tmp_path):
    _film(tmp_path, 13)
    r = fs.status(str(tmp_path))
    assert r["next"]["step"] == "7 sound (audio/mix.wav)", r["next"]
    assert _state(tmp_path)["6 frames"] == "done"


def test_shot_code_edited_after_the_frames_makes_them_stale(tmp_path):
    t, d = _film(tmp_path, 15), str(tmp_path)
    made_from.frames_done(d, os.path.join("work", "frames"), [0, 1], "film.html", 30,          # as film_frames.py leaves it
                          {f: made_from.stamp(os.path.join(d, f)) for f in ("film.html", "shots/s01.js")})
    _put(tmp_path, "shots/s01.js", t + 60)                                    # saved again, the same words: nothing moved
    assert _state(tmp_path)["6 frames"] == "done"
    _put(tmp_path, "shots/s01.js", t + 60, "another shot")
    r = fs.status(d)
    assert r["next"]["step"] == "6 frames" and "shots/s01.js" in r["next"]["why"], r["next"]


def test_a_script_edited_after_the_voice_asks_for_a_new_voice(tmp_path):
    t = _film(tmp_path, 5)
    _put(tmp_path, "script.json", t + 60, json.dumps(WRITTEN["script.json"]))       # saved again: the voice still says it
    assert _state(tmp_path)["4 voice + timeline"] == "done"
    _put(tmp_path, "script.json", t + 60, json.dumps(WRITTEN["script.json"]).replace("One.", "Two."))
    assert _state(tmp_path)["4 voice + timeline"] == "stale"


def test_an_encode_older_than_its_frames_is_stale_and_an_unchecked_film_is_not_done(tmp_path):
    t = _film(tmp_path, 18)
    _put(tmp_path, "work/frames/f_00001.jpg", t + 60)
    st = _state(tmp_path)
    assert st["8 encode (final.mp4)"] == "stale" and st["8 film_qc"] == "todo"


def test_a_skipped_animatic_is_said_and_never_sent_back_to(tmp_path):
    _film(tmp_path, 18)
    (tmp_path / "design" / "animatic.mp4").unlink()
    r = fs.status(str(tmp_path))
    assert _state(tmp_path)["5b animatic"] == "skipped" and r["next"]["step"] == "8 film_qc"


def test_a_film_acted_by_drawn_figures_has_its_moving_preview_for_an_animatic(tmp_path):
    """four finished drawn films stood at "NEXT: design" (2026-12-31): the path never said what its steps leave for that kind"""
    _film(tmp_path, 5)
    _put(tmp_path, "film.html", 1_000_900, '<script src="toon/people.js"></script>')
    _put(tmp_path, "design/concepts.md", 1_000_600)
    _put(tmp_path, "design/keyframes.jpg", 1_000_660)
    r = fs.status(str(tmp_path))
    assert r["next"]["step"] == "5b animatic" and "--motion" in r["next"]["next"]
    _put(tmp_path, "design/motion_preview.mp4", 1_001_000)
    assert _state(tmp_path)["5b animatic"] == "done"


def test_the_frames_left_cost_what_this_films_own_frames_took(tmp_path):
    _film(tmp_path, 10)
    was = fs.status(str(tmp_path))["mechanical_left_s"]
    import render_ledger as rl
    rl.log(str(tmp_path), "film_frames.py", 12, (1920, 1080), "a look", seconds=60)           # too few to measure by
    assert fs.status(str(tmp_path))["mechanical_left_s"] == was
    rl.log(str(tmp_path), "animatic.py", 1000, (1920, 1080), "motion preview at 15 fps", seconds=100000)
    assert rl.pace(rl.read(str(tmp_path))) == 100
    assert fs.status(str(tmp_path))["mechanical_left_s"] > was + 100


def test_film_qc_records_its_run_and_an_only_run_rejudges_on_top_of_it(tmp_path):
    t = _film(tmp_path, 18)
    v = str(tmp_path / "final.mp4")
    film_qc.record(str(tmp_path), v, {"glide": True, "seams": True, "flash": False}, True)
    film_qc.record(str(tmp_path), v, {"seams": False}, False)             # the seam's red proved wrong, re-run alone
    rec = json.loads((tmp_path / "_qc.json").read_text())
    assert rec["red"] == ["glide"] and not rec["partial"], rec
    st = fs.status(str(tmp_path))
    assert st["next"]["step"] == "8 film_qc" and "glide" in st["next"]["note"]
    film_qc.record(str(tmp_path), v, {"glide": False, "seams": False, "flash": False}, True)
    assert fs.status(str(tmp_path))["next"] is None
    _put(tmp_path, "final.mp4", t + 600, "another encode")                   # re-encoded after the check
    assert fs.status(str(tmp_path))["next"]["step"] in ("8 film_qc", "8 deliver (.share.mp4, .srt, cover)")


def test_a_half_written_timeline_is_named_not_a_traceback(tmp_path):
    _film(tmp_path, 14)
    (tmp_path / "timeline.json").write_text('{"fps": 30, "dur')
    step = next(s for s in fs.status(str(tmp_path))["steps"] if s["step"] == "6 frames")
    assert "timeline.json" in step["note"] and "not readable" in step["note"], step


def test_not_a_film_folder_is_refused(tmp_path, capsys):
    assert fs.main([str(tmp_path)]) == 2
