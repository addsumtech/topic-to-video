"""film_qc --page: the page's own checks before the full render (the Gemini 4 build, 2026-12-11, rendered 3.5x its
frames: copy, images and captions found red only after the render cost a second full one)."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import film_qc  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "film_qc.py")


def test_the_page_checks_are_the_ones_that_need_no_frames(tmp_path):
    (tmp_path / "film.html").write_text("<!doctype html><script>window.seek=()=>{}</script>")
    (tmp_path / "timeline.json").write_text('{"lines": []}')
    (tmp_path / "shot_plan.json").write_text('{"shots": []}')
    names = {n for n, _ in film_qc.checks(str(tmp_path), str(tmp_path / "final.mp4"), str(tmp_path / "_plan.json"))}
    assert set(film_qc.PAGE_CHECKS) - {"contacts", "figures"} <= names      # contacts only on a stage3d page, figures on a toon one
    (tmp_path / "film.html").write_text('<!doctype html><script src="toon/people.js"></script>')
    toon = dict(film_qc.checks(str(tmp_path), str(tmp_path / "final.mp4"), str(tmp_path / "_plan.json")))
    assert "figures" in toon and "--film" in toon["rewind"] and "contacts" not in toon
    frames_only = {"flash", "rewind", "glide", "empty", "shake", "cadence", "captions", "colour", "banding", "pan speed"}
    assert not frames_only & set(film_qc.PAGE_CHECKS)


def test_page_mode_needs_a_page_and_no_frame_span(tmp_path):
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--page"], capture_output=True, text=True)
    assert r.returncode == 2 and "--page" in r.stderr
    (tmp_path / "film.html").write_text("<!doctype html>")
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--page", "--frames", "0-10"], capture_output=True,
                       text=True)
    assert r.returncode == 2


# --- photoreal shots: the realism loop ran before the clip (references/3d-engines.md, "Photoreal shots") ---
import json  # noqa: E402

PLAN_QA = os.path.join(ROOT, "scripts", "shot_plan_qa.py")


def _realism_film(tmp_path, record=None):
    (tmp_path / "film.html").write_text("<!doctype html>")
    (tmp_path / "shot_plan.json").write_text(json.dumps({"shots": [
        {"id": "s01", "start": 0, "end": 4, "look": "photoreal"}, {"id": "s02", "start": 4, "end": 8}]}))
    if record is not None:
        (tmp_path / "design" / "realism").mkdir(parents=True)
        (tmp_path / "design" / "realism" / "s01.json").write_text(json.dumps(record))
    return tmp_path


def test_realism_is_a_page_check_registered_with_the_shot_plan(tmp_path):
    d = _realism_film(tmp_path)
    assert "realism" in film_qc.PAGE_CHECKS and "realism" in film_qc.FILM_WIDE
    cmd = dict(film_qc.checks(str(d), str(d / "final.mp4"), str(d / "_plan.json")))["realism"]
    assert cmd[1:] == [PLAN_QA, str(d), "--realism"]


ROUND = {"stills": [30, 90], "verdict": "CG", "confidence": 90, "flaws": ["void shadow"], "fixes": ["earthshine fill"]}


@pytest.mark.parametrize("record, ok", [
    (None, False),                                                                   # the loop never ran
    ({"rounds": [ROUND], "result": "pass"}, True),
    ({"rounds": [], "result": "pass"}, False),                                       # a pass nobody judged
    ({"result": "pass"}, False),
    ({"rounds": [ROUND], "result": "accepted-loss", "why": ""}, False),
    ({"rounds": [ROUND] * 3, "result": "accepted-loss", "why": "near field still reads CG; user told"}, True),
    ({"rounds": [ROUND], "result": "in progress"}, False),
    ([ROUND], False),
])
def test_a_photoreal_shot_needs_a_judged_realism_record(tmp_path, record, ok):
    d = _realism_film(tmp_path, record)
    r = subprocess.run([sys.executable, PLAN_QA, str(d), "--realism"], capture_output=True, text=True)
    assert r.returncode == (0 if ok else 1), r.stdout + r.stderr
    if not ok:
        errs = [l for l in r.stdout.splitlines() if l.startswith("ERROR")]
        assert len(errs) == 1 and "s01" in errs[0] and "realism-judge" in errs[0] and "s02" not in errs[0]


def test_film_qc_page_reports_the_missing_loop_red(tmp_path):
    d = _realism_film(tmp_path)
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--page", "--only", "realism"], capture_output=True, text=True)
    assert r.returncode == 1 and "RED  realism" in r.stdout and "design/realism/s01.json" in r.stdout, r.stdout


def test_the_shot_plan_check_holds_the_page_to_the_plan_when_there_is_a_page(tmp_path):
    (tmp_path / "shot_plan.json").write_text('{"shots": []}')
    cmd = lambda: dict(film_qc.checks(str(tmp_path), str(tmp_path / "final.mp4"), str(tmp_path / "_plan.json")))["shot plan"]  # noqa: E731
    assert cmd()[1:] == [PLAN_QA, str(tmp_path)]
    (tmp_path / "film.html").write_text("<!doctype html>")
    assert cmd()[1:] == [PLAN_QA, str(tmp_path), "--page"]


def test_frames_mode_works_before_the_film_is_assembled(tmp_path):
    """A sequence checked before assembly has a shot_plan.json and a timeline.json but no _plan.json; --frames
    refused it (diamond / QR benches, 2026-12-18). The plan is cut from the shots, the stretch carries the voice."""
    import numpy as np
    from PIL import Image
    (tmp_path / "shot_plan.json").write_text(json.dumps({"shots": [{"id": "a", "start": 0, "end": 0.5},
                                                                    {"id": "b", "start": 0.5, "end": 1.2}]}))
    (tmp_path / "timeline.json").write_text(json.dumps({"fps": 30, "duration": 1.2, "lines": []}))
    p = film_qc.plan_of(str(tmp_path))
    assert p["frames"] == 36 and p["cuts"] == [15] and [(g["start"], g["end"]) for g in p["segments"]] == [(0, 15), (15, 36)]
    fr = tmp_path / "work" / "frames"
    fr.mkdir(parents=True)
    for i in range(36):
        Image.fromarray(np.full((180, 320, 3), 40 + i, np.uint8)).save(fr / ("f_%05d.jpg" % i))
    (tmp_path / "audio").mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=1.2", str(tmp_path / "audio" / "voice.wav")],
                   check=True)
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--frames", "10-30", "--only", "flash"],
                       capture_output=True, text=True, timeout=300)
    assert "no _plan.json" not in r.stderr and "frames 10-30 only" in r.stdout, r.stdout + r.stderr
    a = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0",
                        str(tmp_path / "work" / "qc_10-30" / "final.mp4")], capture_output=True, text=True).stdout
    assert "audio" in a, a
    (tmp_path / "shot_plan.json").unlink()
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--frames", "10-30"], capture_output=True, text=True)
    assert r.returncode == 2 and "shot_plan.json" in r.stderr and "timeline.json" in r.stderr, r.stderr


def test_a_craft_finding_is_shown_and_a_defect_is_red(tmp_path, monkeypatch, capsys):
    (tmp_path / "final.mp4").write_bytes(b"x")
    (tmp_path / "_plan.json").write_text('{"video": "final.mp4", "fps": 30, "frames": 30, "cuts": [], "segments": []}')
    bad = [sys.executable, "-c", "print('THING <- found'); raise SystemExit(1)"]
    monkeypatch.setattr(film_qc, "checks", lambda *a, **k: [(n, bad) for n in film_qc.LOOK])
    assert film_qc.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.count("LOOK ") == len(film_qc.LOOK) and "THING <- found" in out and "CLEAN" in out
    monkeypatch.setattr(film_qc, "checks", lambda *a, **k: [("copy", bad), ("glide", bad)])
    assert film_qc.main([str(tmp_path)]) == 1
    assert "RED — copy" in capsys.readouterr().out
