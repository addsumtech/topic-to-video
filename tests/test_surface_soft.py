"""surface_qa's SOFT measure (--stills, --film): a picture with no detail at its finest size. WHY (2026-12-23): the
heartbeat film's user saw 28 s of it as slightly out of focus; no check had said so, and the approved keyframe was soft
already."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image
from scipy import ndimage as ndi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import surface_qa  # noqa: E402

FILM = os.path.expanduser("~/code_project/film_work/heartbeat")


def _texture(h=1080, w=1920, seed=1):
    """A picture with detail at every size, as a photograph in focus has (each octave as strong as the next)."""
    rng = np.random.default_rng(seed)
    a = sum(b / b.std() for b in (ndi.gaussian_filter(rng.normal(size=(h, w)), s) for s in (0.6, 1.2, 2.5, 5, 10)))
    return np.clip(110 + 9 * a, 0, 255)


def _rgb(a):
    return np.repeat(a[..., None], 3, axis=2)


def test_a_picture_out_of_focus_is_soft_and_the_same_in_focus_is_not():
    a = _texture()
    assert surface_qa.soft_stats(_rgb(a))["sharp"] > surface_qa.SOFT + 0.1
    assert surface_qa.soft_stats(_rgb(ndi.gaussian_filter(a, 3)))["sharp"] < surface_qa.SOFT


def test_a_4k_still_and_a_portrait_one_are_judged_as_a_1080_film_shows_them():
    big = _texture(2160, 3840)
    small = np.asarray(Image.fromarray(big.astype("uint8")).resize((1920, 1080), Image.LANCZOS))
    assert abs(surface_qa.soft_stats(_rgb(big))["sharp"] - surface_qa.soft_stats(_rgb(small))["sharp"]) < 0.05
    assert surface_qa.soft_stats(_rgb(_texture(1920, 1080)))["sharp"] > surface_qa.SOFT


def test_type_on_a_flat_ground_has_nothing_to_judge():
    a = np.full((1080, 1920, 3), 20.0)
    a[500:560, 700:1100] = 240.0
    assert surface_qa.soft_stats(a)["sharp"] is None


def test_the_film_names_its_soft_shot_only(tmp_path, capsys):
    a = _texture(720, 1280)
    for name, pic in (("sharp", a), ("soft", ndi.gaussian_filter(a, 3))):
        Image.fromarray(pic.astype("uint8")).save(tmp_path / (name + ".png"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "1", "-r", "24", "-i", str(tmp_path / "sharp.png"),
                    "-loop", "1", "-t", "1", "-r", "24", "-i", str(tmp_path / "soft.png"), "-filter_complex",
                    "[0][1]concat=n=2:v=1,format=yuv420p[v]", "-map", "[v]", "-crf", "12", str(tmp_path / "final.mp4")], check=True)
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 24, "frames": 48, "cuts": [24]}))
    assert surface_qa.main(["--film", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "shot 2 (frames 24-48)" in out and "shot 1" not in out


@pytest.mark.skipif(not os.path.isdir(FILM + "/work/crisp/old/s12"), reason="the film's frames are not on this machine")
@pytest.mark.parametrize("shot", ["s09", "s10", "s11", "s12"])
def test_the_shots_the_user_called_soft_against_the_same_shots_made_again(shot):
    old, new = (surface_qa.soft_stats(np.asarray(Image.open("%s/%s/%s/0060.jpg" % (FILM, d, shot))))["sharp"]
                for d in ("work/crisp/old", "final"))
    assert old < surface_qa.SOFT < new, (old, new)
