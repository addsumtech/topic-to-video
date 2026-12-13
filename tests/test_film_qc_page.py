"""film_qc --page: the page's own checks before the full render (the Gemini 4 build, 2026-12-11, rendered 3.5x its
frames: copy, images and captions found red only after the render cost a second full one)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import film_qc  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "film_qc.py")


def test_the_page_checks_are_the_ones_that_need_no_frames(tmp_path):
    (tmp_path / "film.html").write_text("<!doctype html><script>window.seek=()=>{}</script>")
    (tmp_path / "timeline.json").write_text('{"lines": []}')
    (tmp_path / "shot_plan.json").write_text('{"shots": []}')
    names = {n for n, _ in film_qc.checks(str(tmp_path), str(tmp_path / "final.mp4"), str(tmp_path / "_plan.json"))}
    assert set(film_qc.PAGE_CHECKS) - {"contacts"} <= names      # contacts only on a stage3d page
    frames_only = {"flash", "rewind", "glide", "empty", "shake", "cadence", "captions", "colour", "banding", "pan speed"}
    assert not frames_only & set(film_qc.PAGE_CHECKS)


def test_page_mode_needs_a_page_and_no_frame_span(tmp_path):
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--page"], capture_output=True, text=True)
    assert r.returncode == 2 and "--page" in r.stderr
    (tmp_path / "film.html").write_text("<!doctype html>")
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--page", "--frames", "0-10"], capture_output=True,
                       text=True)
    assert r.returncode == 2
