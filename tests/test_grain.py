"""blender/kit/grain.py: noise is read in flat dark tiles only (structure ignored), luma and chroma apart, and match()
makes a clean picture measure like a noisy reference whatever its content."""
import importlib.util
import os

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("grain", os.path.join(ROOT, "blender", "kit", "grain.py"))
grain = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(grain)


def _scene(seed, h=540, w=960):
    """a dark night-like picture: a smooth gradient sky, a few bright lamps and hard edges (structure, no noise)."""
    rng = np.random.default_rng(seed)
    y = np.linspace(0.03, 0.12, h)[:, None] * np.ones((1, w))
    img = np.stack([y * 1.1, y, y * 0.9], -1).astype(np.float32)
    for _ in range(30):
        cy, cx = rng.integers(20, h - 20), rng.integers(20, w - 20)
        img[cy - 3:cy + 3, cx - 3:cx + 3] = (1.0, 0.8, 0.5)
    img[h // 2:, : w // 3] *= 0.4                     # a hard-edged dark block
    return img


def test_measure_reads_added_noise_not_structure():
    clean = grain.measure(_scene(0))
    assert clean["luma"] < 1e-3 and clean["chroma"] < 1e-3
    a = grain.measure(grain.add(_scene(0), 0.01, 0.0, seed=1))
    b = grain.measure(grain.add(_scene(0), 0.02, 0.0, seed=1))
    assert b["luma"] / a["luma"] == pytest.approx(2.0, rel=0.1)
    assert a["chroma"] < 0.2 * a["luma"]              # luma-only grain reads as luma
    c = grain.measure(grain.add(_scene(0), 0.0, 0.01, seed=1))
    assert c["luma"] < 0.2 * c["chroma"]


def test_match_reproduces_a_reference_on_another_picture():
    ref = grain.measure(grain.add(_scene(3), 0.012, 0.004, seed=7, blur=1.0))   # another picture, other grain shape
    out, info = grain.match(_scene(5), ref, seed=2)
    got = grain.measure(out)
    assert got["luma"] == pytest.approx(ref["luma"], rel=0.12)
    assert got["chroma"] == pytest.approx(ref["chroma"], rel=0.2)
    noisy = grain.add(_scene(5), 0.05, 0.0, seed=4)
    _, info = grain.match(noisy, ref)
    assert info["short"] == ["luma"] and info["added"]["luma"] == 0.0


def test_measure_refuses_a_picture_without_dark_tiles():
    with pytest.raises(ValueError):
        grain.measure(np.full((256, 256, 3), 0.8, np.float32))


def test_a_picture_in_the_wrong_form_is_named_not_misread():
    # audit 2026-12-18: uint8 0..255 said "0 tiles in band" (wrong cause), a 2-D grey gave IndexError, an empty
    # array a numpy pad error
    rgb = np.full((64, 64, 3), 0.1, np.float32)
    cases = {"uint8": ((rgb * 255).astype(np.uint8), "uint8"), "2-D": (rgb[..., 0], r"\(64, 64\)"),
             "empty": (np.zeros((0, 0, 3)), "0x0"), "0..255 floats": (rgb * 255, "25.5"),
             # not built for: a 16-bit PNG read as uint16, an RGBA frame, a 5x5 crop smaller than a tile
             "uint16": ((rgb * 65535).astype(np.uint16), "uint16"), "RGBA": (np.dstack([rgb, rgb[..., :1]]), "4"),
             "tiny": (rgb[:5, :5], r"5x5")}
    for tag, (a, says) in cases.items():
        with pytest.raises(ValueError, match=says) as e:
            grain.measure(a)
        assert "(H, W, 3)" in str(e.value) or "0..1" in str(e.value) or "tile" in str(e.value), (tag, e.value)
    with pytest.raises(ValueError, match="uint8"):
        grain.add((rgb * 255).astype(np.uint8), 0.01, 0.01)
