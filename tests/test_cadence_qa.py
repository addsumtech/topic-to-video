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


def _readout(path, fps=30, secs=3, w=960, h=540, slide=0.0):
    """A number drawn in place, counting up one step every 2.5 frames (an integer readout of a value moving smoothly:
    the diamond film's "入射角 N°", 2026-12-18); `slide` px a frame also moves the readout, sampled at 12 fps."""
    from PIL import Image, ImageDraw, ImageFont
    font = None
    for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.isfile(f):
            font = ImageFont.truetype(f, 44)
            break
    assert font, "no font to draw the readout with"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (w, h),
                          "-r", str(fps), "-i", "-", "-vf", "noise=c0s=3:c0f=t+u", "-c:v", "libx264", "-crf", "17",
                          "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for i in range(secs * fps):
        im = Image.new("L", (w, h), 40)
        x = 100 + slide * (np.floor(i / fps * 12) / 12 * fps)
        ImageDraw.Draw(im).text((x, 300), "angle %d deg" % int(i / 2.5), fill=230, font=font)
        p.stdin.write(im.tobytes())
    p.stdin.close()
    assert p.wait() == 0
    return str(path)


def test_a_readout_ticking_in_place_is_not_a_stutter(tmp_path):
    """A number changing where it stands moves nothing: its regular changes are not motion held on a coarse clock."""
    v = _readout(tmp_path / "r.mp4")
    r = subprocess.run([sys.executable, SCRIPT, v], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "OK" in r.stdout, r.stdout + r.stderr


def test_a_readout_that_slides_at_12_fps_is_still_a_stutter(tmp_path):
    """The same readout carried across the frame on a 12 fps clock: the words move, held every few frames."""
    v = _readout(tmp_path / "r.mp4", slide=6.0)
    r = subprocess.run([sys.executable, SCRIPT, v], capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and "STUTTER" in r.stdout, r.stdout + r.stderr


def _pan(path, xs, cut_at=None, fps=30, w=960, h=540):
    """A street of houses under a flat sky, panned to x = xs[i] px on frame i (another picture from `cut_at` on)."""
    rng = np.random.default_rng(1)
    big = np.kron(rng.uniform(30, 220, (h // 60 + 1, 60)), np.ones((60, 60)))[:h]
    big[:140] = 200
    other = np.full((h, w), 90.0)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (w, h),
                          "-r", str(fps), "-i", "-", "-vf", "noise=c0s=3:c0f=t+u", "-c:v", "libx264", "-crf", "17",
                          "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for i, x in enumerate(xs):
        f = other if cut_at is not None and i >= cut_at else big[:, int(round(x)):int(round(x)) + w]
        p.stdin.write(f.astype(np.uint8).tobytes())
    p.stdin.close()
    assert p.wait() == 0
    return str(path)


def _judge(v):
    r = subprocess.run([sys.executable, SCRIPT, v], capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


@pytest.mark.parametrize("held", [4, 36])
def test_frames_repeated_in_a_moving_shot_are_a_freeze(tmp_path, held):
    """36 repeated frames in a moving shot passed every check (seeded into the Costco film, 2026-12-29)."""
    xs = [6.0 * i for i in range(120)]
    xs[40:40 + held] = [xs[39]] * held                              # drawn once, shown again, then the clock goes on
    code, out = _judge(_pan(tmp_path / "f.mp4", xs))
    assert code == 1 and "FREEZE" in out and "stands still for %d frames" % held in out, out


def test_a_clip_that_ran_out_before_its_cut_is_named_and_a_move_that_lands_is_not(tmp_path):
    code, out = _judge(_pan(tmp_path / "f.mp4", [6.0 * min(i, 50) for i in range(120)], cut_at=80))
    assert code == 0 and "WARN" in out and "stops dead" in out, out
    ease = lambda u: 3 * u * u - 2 * u ** 3                          # noqa: E731   the same move, landed, held, and gone on
    xs = [300 * ease(min(1, i / 50)) + 300 * ease(min(1, max(0, (i - 80) / 40))) for i in range(120)]
    code, out = _judge(_pan(tmp_path / "g.mp4", xs))
    assert code == 0 and "WARN" not in out and "FREEZE" not in out, out
