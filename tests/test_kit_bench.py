"""scripts/kit_bench.py — the cross-engine bench's numbers, without rendering: CIEDE2000 reproduces Sharma, Wu & Dalal's
published test pairs; a synthetic frame of known patch colours measures back to those colours and their known dE; the
ColorChecker table is whole and self-consistent (24 named patches, a neutral ramp, reference -> sRGB -> Lab round trip);
the CLI answers usage errors with 2 and refuses a label that would escape its folder."""
import os
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import kit_bench as kb  # noqa: E402

# Sharma, Wu & Dalal (2005), "The CIEDE2000 color-difference formula: implementation notes, supplementary test data
# and mathematical observations", Color Res. Appl. 30:21-30, Table 1 (pairs 1, 2, 3, 7, 17, 25)
SHARMA = [((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
          ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
          ((50.0, 2.8361, -74.0200), (50.0, 0.0, -82.7485), 3.4412),
          ((50.0, 0.0, 0.0), (50.0, -1.0, 2.0), 2.3669),
          ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
          ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644)]


def test_delta_e2000_matches_the_published_test_pairs():
    a, b, want = (np.array(x) for x in zip(*SHARMA))
    assert np.allclose(kb.delta_e2000(a, b), want, atol=1e-4)
    assert np.allclose(kb.delta_e2000(b, a), want, atol=1e-4), "dE2000 is symmetric"
    assert kb.delta_e2000((50, 10, 10), (50, 10, 10)) == 0


def _frame(colours, w=600, h=400):
    """A synthetic frame: a 6 x 4 grid of flat patches (8-bit sRGB) on black, and their 20 px boxes."""
    img = np.zeros((h, w, 3), np.uint8)
    boxes = []
    for i, c in enumerate(colours):
        r, k = divmod(i, 6)
        x, y = 20 + 95 * k, 20 + 95 * r
        img[y:y + 60, x:x + 60] = c
        boxes.append([x + 20, y + 20, x + 40, y + 40])
    return img, boxes


def test_patch_metrics_measure_a_synthetic_frame_back():
    ref = kb.lab_to_linear_srgb([lab for _, lab in kb.COLORCHECKER])
    exact = np.round(kb.encode_srgb(ref) * 255).astype(np.uint8)
    a, boxes = _frame(exact)
    # the second engine: every patch 10 levels brighter, so engine-vs-engine dE is known patch by patch
    b, _ = _frame(np.clip(exact.astype(int) + 10, 0, 255).astype(np.uint8))
    rows = kb.patch_metrics(a, b, boxes)
    assert [r["patch"] for r in rows] == [n for n, _ in kb.COLORCHECKER]
    for r, c in zip(rows, exact):
        assert r["cycles_srgb"] == pytest.approx(c.tolist())
        want = kb.delta_e2000(kb.srgb8_to_lab(c), kb.srgb8_to_lab(np.clip(c.astype(int) + 10, 0, 255)))
        assert r["de_engines"] == pytest.approx(float(want), abs=0.01)
    # quantised to 8 bits, every in-gamut patch measures within 0.5 of its reference; cyan lies outside sRGB
    for r in rows:
        assert r["de_cycles_ref"] < (4.0 if r["patch"] == "cyan" else 0.5), r
    s = kb.summary(rows, "de_engines")
    assert s["max"] == max(r["de_engines"] for r in rows) and len(s["worst"]) == 3
    with pytest.raises(ValueError):
        kb.region_mean(a, [590, 10, 610, 20])            # off the frame: refused, never a silent partial mean


def test_image_diff_of_identical_and_shifted_frames():
    a, _ = _frame([(120, 60, 30)] * 24)
    d = kb.image_diff(a, a)
    assert d["mean_abs"] == 0 and d["pct_over_10"] == 0 and d["mean_de2000"] == 0
    b = np.clip(a.astype(int) + 20, 0, 255).astype(np.uint8)
    d = kb.image_diff(a, b)
    assert d["mean_abs"] == pytest.approx(20, abs=0.01) and d["pct_over_10"] == 100 and d["luma_b"] > d["luma_a"]
    with pytest.raises(ValueError):
        kb.image_diff(a, a[:10])
    assert kb.crop_box((5, 5), 240) == [0, 0, 240, 240] and kb.crop_box((1915, 1075), 240) == [1680, 840, 1920, 1080]


def test_colorchecker_table_is_whole_and_consistent():
    names = [n for n, _ in kb.COLORCHECKER]
    lab = np.array([v for _, v in kb.COLORCHECKER])
    assert len(names) == 24 and len(set(names)) == 24 and lab.shape == (24, 3)
    neutral = lab[18:]
    assert names[18].startswith("white") and names[23].startswith("black")
    assert np.all(np.diff(neutral[:, 0]) < 0), "the bottom row runs white to black"
    assert np.all(np.hypot(neutral[:, 1], neutral[:, 2]) < 3.2), "the bottom row is neutral"
    assert np.all(np.hypot(lab[:18, 1], lab[:18, 2]) > 10), "the colour patches are chromatic"
    lin = kb.lab_to_linear_srgb(lab)
    assert np.all(lin[:, :] > -0.05) and np.all(lin < 1.0)
    assert lin[17, 0] < 0 and np.all(np.delete(lin, 17, 0) > 0), "only cyan lies outside sRGB"
    back = kb.srgb8_to_lab(kb.encode_srgb(lin) * 255)
    de = kb.delta_e2000(back, lab)
    assert np.all(np.delete(de, 17) < 0.05)
    # 18 % reflectance is L* 49.5; neutral 5 (L* 50.76) is its neighbour on the chart
    assert kb.xyz_to_lab(np.array([kb.GREY_CARD] * 3) * kb.D50)[0] == pytest.approx(49.5, abs=0.01)


def _cli(*args):
    return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "kit_bench.py"), *args],
                          capture_output=True, text=True, timeout=60)


def test_cli_usage_and_exit_codes(tmp_path):
    r = _cli("--help")
    assert r.returncode == 0 and "--label" in r.stdout
    assert _cli(str(tmp_path), "--frobnicate").returncode == 2
    assert _cli(str(tmp_path), "a", "b").returncode == 2
    r = _cli(str(tmp_path), "--label", "../escape")
    assert r.returncode == 2 and "label" in r.stderr
    assert not os.listdir(tmp_path), "a refused run writes nothing"
