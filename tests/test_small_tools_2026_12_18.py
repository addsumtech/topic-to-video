"""Small tools the bench runs lacked (2026-12-18): usage on --help, a keyframe sheet, a frame range encoded with its
voice."""
import os
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "scripts")


def test_help_prints_the_usage_and_exits_clean():
    r = subprocess.run([sys.executable, os.path.join(S, "film_frames.py"), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("usage: film_frames.py"), r.stdout + r.stderr


def test_keyframes_tile_into_one_labelled_sheet(tmp_path):
    kf = tmp_path / "design" / "keyframes"
    kf.mkdir(parents=True)
    for i, c in enumerate((40, 120, 200)):
        Image.fromarray(np.full((108, 192, 3), c, np.uint8)).save(kf / ("k%d.png" % (i + 1)))
    out = tmp_path / "design" / "keyframes.jpg"
    r = subprocess.run([sys.executable, os.path.join(S, "contact_sheet.py"), "--images", str(kf), "--out", str(out),
                        "--cell", "192"], capture_output=True, text=True)
    assert r.returncode == 0 and out.is_file(), r.stdout + r.stderr
    w, h = Image.open(out).size
    assert w >= 3 * 192 and h < 2 * 108, (w, h)                      # three cells in one row


def test_a_frame_range_is_encoded_with_its_voice(tmp_path):
    fr = tmp_path / "work" / "frames"
    fr.mkdir(parents=True)
    for i in range(20, 50):
        Image.fromarray(np.full((180, 320, 3), i * 4, np.uint8)).save(fr / ("f_%05d.jpg" % i))
    (tmp_path / "audio").mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=3", str(tmp_path / "audio" / "voice.wav")],
                   check=True)
    r = subprocess.run([sys.executable, os.path.join(S, "film_deliver.py"), str(tmp_path), "--encode", "--from", "20",
                        "--to", "50"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    v = tmp_path / "work" / "range_20-50.mp4"
    got = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=codec_type,nb_read_frames",
                          "-of", "csv=p=0", str(v)], capture_output=True, text=True).stdout
    assert "video,30" in got and "audio" in got, got
    r = subprocess.run([sys.executable, os.path.join(S, "film_deliver.py"), str(tmp_path), "--encode", "--from", "0",
                        "--to", "10"], capture_output=True, text=True)
    assert r.returncode == 2 and "not rendered" in r.stderr, r.stderr
