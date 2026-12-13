"""blender/kit/fx.py physics helpers, on the host (no Blender): drop sizes, fall speeds, streaks, haze, drag."""
import importlib.util
import math
import os

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("fx", os.path.join(ROOT, "blender", "kit", "fx.py"))
fx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fx)


def test_marshall_palmer_slope_density_and_sampling():
    assert fx.mp_lambda(1.0) == pytest.approx(4.1)
    assert fx.mp_lambda(10.0) < fx.mp_lambda(1.0)                  # heavier rain, bigger drops
    lam = fx.mp_lambda(5.0)
    assert fx.mp_density(5.0, 0.0, 1e9) == pytest.approx(8000 / lam)
    d = fx.mp_sample(5.0, 200_000, np.random.default_rng(0), 1.0, 6.0)
    assert d.min() >= 1.0 and d.max() <= 6.0
    # truncated exponential: mean = d_min + 1/lam - (d_max - d_min) e^{-lam (d_max-d_min)} / (1 - e^{...})
    w = 5.0
    mean = 1.0 + 1 / lam - w * math.exp(-lam * w) / (1 - math.exp(-lam * w))
    assert d.mean() == pytest.approx(mean, rel=0.01)
    a = fx.mp_sample(5.0, 10, np.random.default_rng(7))
    b = fx.mp_sample(5.0, 10, np.random.default_rng(7))
    assert np.array_equal(a, b)                                     # seeded
    with pytest.raises(ValueError):
        fx.mp_lambda(0)


def test_terminal_velocity_matches_gunn_kinzer():
    # Gunn & Kinzer (1949) measured fall speeds, m/s
    for d, v in ((0.2, 0.72), (0.5, 2.06), (1.0, 4.03), (2.0, 6.49), (3.0, 8.06), (5.0, 9.09)):
        assert fx.terminal_velocity(d) == pytest.approx(v, rel=0.08), d
    v = fx.terminal_velocity(np.linspace(0.01, 8, 400))
    assert np.all(np.diff(v) >= -1e-9) and v.max() < 9.7          # monotone, saturating
    assert fx.terminal_velocity(0.05) == pytest.approx(1000 * 9.81 * (0.05e-3) ** 2 / (18 * 1.81e-5))  # Stokes
    dust = fx.terminal_velocity(0.05, rho=2650)
    assert dust > fx.terminal_velocity(0.05)                         # denser falls faster


def test_streak_length_and_flux():
    assert fx.streak_length(6.0, 30, 0.5) == pytest.approx(0.1)
    assert fx.streak_length(6.0, 24, 1.0) == pytest.approx(0.25)
    f5, f10 = fx.drop_flux(5.0, 1.0), fx.drop_flux(10.0, 1.0)
    assert 0 < f5 < f10
    # flux carries the rain rate: volume flux of all drops = R (mm/h -> m/s), within the MP fit's slack
    d = np.linspace(0.0, 6.0, 4000)
    vol = np.trapezoid(8000 * np.exp(-fx.mp_lambda(5.0) * d) * fx.terminal_velocity(d) * np.pi / 6 * (d * 1e-3) ** 3, d)
    assert vol * 3.6e6 == pytest.approx(5.0, rel=0.25)


def test_haze_coefficients():
    assert fx.koschmieder(3912.0) == pytest.approx(1e-3)
    assert fx.transmittance(fx.koschmieder(1000.0), 1000.0) == pytest.approx(0.02, rel=0.001)  # contrast threshold
    assert fx.transmittance(0.01, [0, 100])[1] == pytest.approx(math.exp(-1))
    b = fx.rain_extinction(5.0)
    assert 3.912 / b > 1000 and 3.912 / b < 20000                 # moderate rain: visibility of kilometres
    assert fx.rain_extinction(25.0) > b
    with pytest.raises(ValueError):
        fx.koschmieder(0)


def test_drag_ballistics_and_landing():
    tau = fx.relaxation_time(1.0)
    assert tau == pytest.approx(fx.terminal_velocity(1.0) / 9.81)
    x = fx.drag_position([0, 0, 0], [0, 0, 0], tau, 50 * tau)      # long after release: falling at terminal speed
    v = (fx.drag_position([0, 0, 0], [0, 0, 0], tau, 50 * tau + 1e-3) - x) / 1e-3
    assert v[2] == pytest.approx(-fx.terminal_velocity(1.0), rel=1e-3)
    big = fx.drag_position([0, 0, 0], [3, 0, 4], 1e4, 0.5)          # no drag: plain projectile
    assert big[0] == pytest.approx(1.5, rel=1e-3) and big[2] == pytest.approx(4 * 0.5 - 0.5 * 9.81 * 0.25, rel=1e-3)
    tl = fx.landing_time(0.0, np.array([2.0, 4.0]), np.array([1e4, 1e4]))
    assert tl == pytest.approx([2 * 2 / 9.81, 2 * 4 / 9.81], rel=1e-3)
    assert fx.landing_time(0.0, 4.0, 0.05) < 2 * 4 / 9.81           # drag brings it down sooner


def test_whitecaps_and_plumes():
    assert fx.whitecap_fraction(10.0) == pytest.approx(3.84e-6 * 10 ** 3.41)
    assert 0.005 < fx.whitecap_fraction(10.0) < 0.02 and fx.whitecap_fraction(0) == 0
    assert fx.whitecap_fraction(200) == 1.0
    assert fx.plume_radius(10.0, 0.0, 0.1) == pytest.approx(1.2)
    assert fx.puff_radius(0.3, 0.0, 0.05) == pytest.approx(0.3)
    assert fx.puff_radius(0.3, 2.0, 0.05) == pytest.approx(math.sqrt(0.09 + 0.4))
