"""film_siblings (2026-12-22): keyframes beside the delivered frames they resemble, and how much of each is void."""
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import film_siblings as fs  # noqa: E402


def _ball(ground, ball, size=(480, 270)):
    im = np.zeros((size[1], size[0], 3), np.uint8) + np.array(ground, np.uint8)
    y, x = np.mgrid[:size[1], :size[0]]
    im[(x - size[0] / 2) ** 2 + (y - size[1] / 2.4) ** 2 < (size[1] / 5) ** 2] = ball
    return Image.fromarray(im)


def _scene(size=(480, 270)):
    r = np.random.default_rng(1)
    g = np.linspace(60, 190, size[1])[:, None, None] * np.array([1.0, 0.75, 0.5]) + r.standard_normal((size[1], size[0], 3)) * 14
    return Image.fromarray(np.clip(g, 0, 255).astype(np.uint8))


def test_a_subject_floating_on_navy_or_paper_is_mostly_void_and_a_filled_frame_is_not():
    assert fs.void(_ball((10, 16, 28), (220, 120, 60))) > 0.7
    assert fs.void(_ball((245, 245, 242), (30, 60, 200))) > 0.7
    assert fs.void(_scene()) < 0.05
    assert fs.void(_ball((10, 16, 28), (220, 120, 60), (270, 480))) > 0.6          # vertical: the ball itself is larger


def test_the_sheet_names_the_delivered_film_a_frame_repeats(tmp_path, capsys):
    lib, kf = tmp_path / "films", tmp_path / "film" / "design" / "keyframes"
    lib.mkdir()
    kf.mkdir(parents=True)
    for name, im in (("core", _ball((10, 16, 28), (200, 110, 60))), ("desert", _scene())):
        strip = Image.new("RGB", (1440, 540))
        for k in range(6):
            strip.paste(im, (480 * (k % 3), 270 * (k // 3)))
        strip.save(lib / (name + ".jpg"), quality=95)
    _ball((12, 18, 30), (220, 120, 60)).save(kf / "k1.png")
    assert fs.main([str(tmp_path / "film"), "--films", str(lib)]) == 0
    out = capsys.readouterr().out
    assert "looks like core" in out and "desert" not in out.split("looks like")[1].splitlines()[0]
    assert (tmp_path / "film" / "design" / "siblings.jpg").is_file()


def test_no_keyframes_is_a_usage_error_and_no_library_is_not(tmp_path):
    (tmp_path / "design" / "keyframes").mkdir(parents=True)
    assert fs.main([str(tmp_path)]) == 2
    _scene().save(tmp_path / "design" / "keyframes" / "k.png")
    assert fs.main([str(tmp_path), "--films", str(tmp_path / "none")]) == 0
