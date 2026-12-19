"""surface_qa's CLAY measure (scripts/surface_qa.py --stills): a lit region of a still that carries no fine texture at
all is a flat uniform material with no detail at its screen size. WHY: three bench rounds (2026-12) built heroes as
bare boxes in one flat colour; every review said "clay". The numbers are the bench's own keyframes, good against bad:
the elevator page judged finished against the rail page judged clay."""
import os
import sys

import numpy as np
import pytest
from PIL import Image
from scipy import ndimage as ndi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import surface_qa  # noqa: E402

BENCH = os.path.expanduser("~/code_project/film_work/visual_system/review")


def _frame(fill):
    """A 1920x1080 dark frame with a 900x500 lit slab drawn by fill(h, w) -> luma."""
    a = np.full((1080, 1920, 3), 12.0)
    a[150:650, 500:1400] = fill(500, 900)[..., None]
    return a


def test_a_flat_slab_and_a_smoothly_shaded_one_are_clay_and_a_textured_one_is_not():
    flat = _frame(lambda h, w: np.full((h, w), 150.0))
    ramp = _frame(lambda h, w: np.tile(np.linspace(110, 190, w), (h, 1)))           # lit, but no material
    rng = np.random.default_rng(3)
    tex = _frame(lambda h, w: np.tile(np.linspace(110, 190, w), (h, 1)) + 4 * ndi.gaussian_filter(rng.normal(size=(h, w)), 2) / 0.14)
    assert surface_qa.clay_stats(flat)["clay"] > 0.15
    assert surface_qa.clay_stats(ramp)["clay"] > 0.15
    assert surface_qa.clay_stats(tex)["clay"] == 0


def test_the_stage_dither_does_not_pass_for_texture():
    rng = np.random.default_rng(1)
    dith = _frame(lambda h, w: 150 + rng.triangular(-1, 0, 1, size=(h, w)))           # st's TPDF dither, 1 level
    assert surface_qa.clay_stats(dith)["clay"] > 0.15


def test_a_sky_gradient_behind_the_scene_is_not_clay():
    a = np.full((1080, 1920, 3), 12.0)
    a[:300] = np.linspace(168, 176, 300)[:, None, None]                              # the rail page's sky: rows only
    assert surface_qa.clay_stats(a)["clay"] == 0


def test_a_portrait_still_is_measured_at_the_same_scale():
    a = np.full((1920, 1080, 3), 12.0)
    a[300:1200, 200:900] = 150.0
    assert surface_qa.clay_stats(a)["clay"] > 0.15


@pytest.mark.skipif(not os.path.isdir(BENCH), reason="the bench keyframes are not on this machine")
@pytest.mark.parametrize("still,clay", [
    ("ab/elevator/y/design/keyframes/k1_hook.png", False),
    ("ab/elevator/y/design/keyframes/k2_clamp.png", False),
    ("ab/elevator/y/design/keyframes/k3_close.png", False),
    ("ab2/rail/x/design/keyframes/sig_nolength_44.6s.jpg", True),
    ("ab2/rail/y/design/keyframes/k2_l11_signature_cells.png", True),
    ("ab2/rail/x/design/keyframes/h3_breather_55.5s.jpg", True),
    ("ab2/rail/y/design/keyframes/k3_l13_lock_midway.png", True),
])
def test_the_bench_stills_finished_against_clay(still, clay):
    s = surface_qa.clay_stats(np.asarray(Image.open(os.path.join(BENCH, still)).convert("RGB"), dtype="float32"))
    assert (s["clay"] >= surface_qa.CLAY_SHARE) is clay, s
