"""cadence_qa: moving content on a lower cadence than the film's fps is a stutter ("hands at 24 fps in a 60 fps
video"); a held shot and motion at the film's own rate are not. Calibrated on five delivered films (all clean, see the
script's docstring); here on synthesized films encoded as film_deliver encodes (CRF 17, temporal grain)."""
import os
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import cadence_qa as cq  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "cadence_qa.py")


def _film(path, cadence, fps=30, secs=3, w=960, h=540):
    """A square held still for a second (a deliberate hold), then sliding 250 px/s, its position sampled at `cadence`."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (w, h),
                          "-r", str(fps), "-i", "-", "-vf", "noise=c0s=3:c0f=t+u", "-c:v", "libx264", "-crf", "17",
                          "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    yy, xx = np.mgrid[0:h, 0:w]
    bg = (40 + 20 * np.sin(xx / 45.0) + 15 * np.cos(yy / 35.0)).astype(np.uint8)
    for i in range(secs * fps):
        t = np.floor(i / fps * cadence) / cadence
        f = bg.copy()
        x = int(100 + 250 * max(0.0, t - 1.0))
        f[200:320, x:x + 120] = 220
        p.stdin.write(f.tobytes())
    p.stdin.close()
    assert p.wait() == 0
    return str(path)


@pytest.mark.parametrize("cadence,fps", [(24, 30), (15, 30), (24, 60)])
def test_content_stepped_below_the_film_rate_is_red(tmp_path, cadence, fps):
    v = _film(tmp_path / "s.mp4", cadence, fps)
    r = subprocess.run([sys.executable, SCRIPT, v], capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and "STUTTER" in r.stdout, r.stdout + r.stderr
    got = cq.stutters(cq.tile_diffs(v)[1], fps)
    assert all(e["from"] >= 0.9 for e in got), got                     # the held first second is not a stutter
    assert abs(np.median([e["content_fps"] for e in got]) - cadence) <= 3, got


@pytest.mark.parametrize("fps", [30, 60])
def test_motion_at_the_film_rate_and_a_held_shot_are_clean(tmp_path, fps):
    v = _film(tmp_path / "s.mp4", fps, fps)
    r = subprocess.run([sys.executable, SCRIPT, v], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "OK" in r.stdout, r.stdout + r.stderr


def test_a_montage_flipping_stills_on_a_beat_is_cuts_not_a_stutter():
    """slide_maker_promo_v3 (delivered): full-frame deck stills flipped every 4 frames read as regular holds until
    whole-frame changes were taken as cuts."""
    rng = np.random.default_rng(0)
    D = np.full((90, 16, 30), 0.05)
    for i in range(0, 90, 4):
        D[i] = rng.uniform(20, 120, (16, 30))
    assert cq.stutters(D, 30.0) == []
