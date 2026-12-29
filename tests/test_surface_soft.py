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


def _night(figure, lamp):
    """A black frame: one figure on the right, and at the top a bright lamp whose hard rim runs along tile borders."""
    a = np.full((1080, 1920), 6.0)
    y, x = np.mgrid[:180, :1730]
    a[:180, 180:1910] = 236 + lamp * np.sin(x / 9.0) * np.sin(y / 9.0)
    a[270:810, 1440:1800] = figure[270:810, 1440:1800]
    return np.clip(a, 0, 255)


def test_black_beside_a_bright_edge_is_not_a_soft_texture():
    """The Bly film, s14 (2026-12-28): the black tiles beside a lamp's rim were counted for the edge next door."""
    r = surface_qa.soft_stats(_rgb(_night(_texture(), 0)))
    assert r["tiles"] < 48 and not [b for b in r["at"] if b[1] > 0.17 and b[2] < 0.75], r           # none of the black
    assert r["sharp"] > surface_qa.SOFT + 0.1


def test_a_soft_still_says_which_part_is_soft(tmp_path, capsys):
    """A lamp that glows is smooth and fine, a figure out of focus is not: only the place tells them apart."""
    lamp, blurred = _night(_texture(), 18), _night(ndi.gaussian_filter(_texture(), 3), 0)
    for name, a in (("lamp", lamp), ("figure", blurred)):
        Image.fromarray(a.astype("uint8")).save(tmp_path / (name + ".png"))
    r = surface_qa.soft_stats(_rgb(lamp))
    assert r["sharp"] < surface_qa.SOFT and all(b[3] < 0.18 for b in r["at"]), r["at"]
    r = surface_qa.soft_stats(_rgb(blurred))
    assert r["sharp"] < surface_qa.SOFT and all(b[0] > 0.7 and b[1] > 0.2 for b in r["at"]), r["at"]
    surface_qa.main(["--stills", str(tmp_path)])
    out = capsys.readouterr().out
    assert out.count("textured tiles, within") == 2 and "y 0-8 %" in out


def test_what_makes_a_picture_soft_names_a_scan_past_its_own_pixels(tmp_path, capsys):
    """The Bly film, s24: a newspaper scan enlarged 2.5 times. SOFT was right, and was waved off because the text named
    only the lens, the denoiser and the material."""
    scan = Image.fromarray(_texture(360, 640).astype("uint8")).resize((1920, 1080), Image.BICUBIC)
    scan.save(tmp_path / "scan.png")
    surface_qa.main(["--stills", str(tmp_path / "scan.png")])
    out = capsys.readouterr().out
    assert "SOFT" in out and "own pixels" in out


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


def test_a_film_with_nothing_to_measure_is_not_called_sharp(tmp_path, capsys):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x203040:s=1280x720:d=1:r=24",
                    "-pix_fmt", "yuv420p", str(tmp_path / "final.mp4")], check=True)
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 24, "frames": 24, "cuts": []}))
    assert surface_qa.main(["--film", str(tmp_path)]) == 2
    assert "NOTHING TO JUDGE" in capsys.readouterr().out              # film_qc.py reads it as "nothing to judge", not OK
