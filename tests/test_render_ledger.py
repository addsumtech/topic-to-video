"""render_ledger: every director-path render is counted in <film_dir>/_renders.jsonl, and film_status reads it by
stage against the film's frames, flagging a build past ~1.5x and a full-film render before the animatic was approved
(the v4.0.0 bench WorkBuddy promo: 5,083 frames for a 900-frame film, two whole-film blocking passes, 2026-12-01)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import film_status  # noqa: E402
import render_ledger as rl  # noqa: E402


def _wb_like(d):
    """The WorkBuddy bench in miniature: keyframe tests, a full blocking pass, two animatic runs with a second full pass
    between them, then a build of 1,515 frames and an 80-frame fix."""
    rl.log(str(d), "film_frames.py", 96, (1920, 1080), "frames 568-663 -> work/test_wing")
    rl.log(str(d), "film_frames.py", 900, (1920, 1080), "full film 0-899 -> work/block")
    rl.log(str(d), "blender_clip.py", 1, (1920, 1080), "still 1 of prism")
    rl.log(str(d), "animatic.py", 24, (1920, 1080), "animatic", composited=360)
    rl.log(str(d), "film_frames.py", 900, (1920, 1080), "full film 0-899 -> work/block")
    rl.log(str(d), "animatic.py", 30, (1920, 1080), "animatic", composited=360)
    rl.log(str(d), "film_frames.py", 1515, (1920, 1080), "frames 0-899 -> work/frames")
    rl.log(str(d), "film_frames.py", 80, (1920, 1080), "frames 336-395 -> work/frames")


def test_runs_are_counted_by_stage_and_the_waste_is_flagged(tmp_path):
    _wb_like(tmp_path)
    s = rl.summary(rl.read(str(tmp_path)), 900)
    rows = s["rows"]
    assert (rows["design"]["page"], rows["design"]["other"], len(rows["design"]["full"])) == (996, 1, 1)
    assert (rows["animatic"]["page"], rows["animatic"]["animatic"], rows["animatic"]["composited"]) == (900, 54, 720)
    assert (rows["build"]["page"], rows["build"]["x_film"]) == (1595, 1.77)
    assert len(s["flags"]) == 2 and "1.77x" in s["flags"][0] and "2 full-film render(s)" in s["flags"][1], s["flags"]


def test_a_lean_build_and_a_full_render_after_approval_are_not_flagged(tmp_path):
    rl.log(str(tmp_path), "animatic.py", 51, (1920, 1080), "animatic", composited=1230)
    rl.log(str(tmp_path), "film_frames.py", 2948, (1920, 1080), "full film 0-2947 -> work/frames")
    rl.log(str(tmp_path), "film_frames.py", 243, (1920, 1080), "frames 2150-2392 -> work/frames")
    s = rl.summary(rl.read(str(tmp_path)), 2948)
    assert s["flags"] == [] and s["rows"]["build"]["x_film"] == 1.08


def test_without_an_animatic_every_run_is_design_and_nothing_is_called_early(tmp_path):
    rl.log(str(tmp_path), "film_frames.py", 900, (1920, 1080), "full film 0-899 -> work/frames")
    s = rl.summary(rl.read(str(tmp_path)), 900)
    assert s["rows"]["design"]["page"] == 900 and s["flags"] == [] and s["animatic_runs"] == 0
    assert "no animatic run yet" in rl.table(s)[0]


def test_film_status_prints_the_table(tmp_path, capsys):
    (tmp_path / "NOTES.md").write_text("x")
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 30, "frames": 900}))
    _wb_like(tmp_path)
    assert film_status.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "the film is 900 frames" in out and "1,595   1.77x" in out and out.count("RENDERS  ") == 2, out
    assert film_status.status(str(tmp_path))["renders"]["rows"]["build"]["page"] == 1595


def test_a_bad_line_is_said_and_skipped_and_an_unwritable_ledger_never_stops_a_render(tmp_path, capsys):
    (tmp_path / rl.LEDGER).write_text('{"tool": "film_frames.py", "frames": 3}\nnot json\n')
    assert [e["frames"] for e in rl.read(str(tmp_path))] == [3]
    assert "line 2 is not JSON" in capsys.readouterr().err
    rl.log(str(tmp_path / "missing"), "film_frames.py", 3, (1920, 1080), "x")
    assert "this render is not counted" in capsys.readouterr().err


def test_render_time_is_kept_in_seconds_and_per_frame_and_film_status_shows_it(tmp_path, capsys):
    """The astra trial (2026-12-13) had to time its Blender clips with wrappers: the ledger counted frames only."""
    (tmp_path / "NOTES.md").write_text("x")
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 30, "frames": 90}))
    rl.log(str(tmp_path), "film_frames.py", 3, (1920, 1080), "old run, no time")
    rl.log(str(tmp_path), "blender_clip.py", 85, (1920, 1080), "clip shell", seconds=510.0)
    rl.log(str(tmp_path), "film_frames.py", 90, (1920, 1080), "full film 0-89", seconds=45.0)
    runs = rl.read(str(tmp_path))
    assert "s_per_frame" not in runs[0] and runs[1]["s_per_frame"] == 6.0 and runs[2]["s_per_frame"] == 0.5
    row = rl.summary(runs, 90)["rows"]["design"]
    assert (row["seconds"], row["timed"]) == (555.0, 175)
    assert film_status.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "wall s  s/frame" in out and "555     3.17" in out, out
