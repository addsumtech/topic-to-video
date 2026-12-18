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


def test_drop_phase_is_garg_nayar_drop_optics():
    """A drop transmits most light through refraction inside a ~165 deg field (2 (i - r) <= 82.8 deg), the rainbow
    caustic of one internal reflection sits near 138 deg, and the drop loses almost nothing (no absorption)."""
    th, K = fx.drop_phase()
    dw = 2 * np.pi * (np.cos(th - np.pi / 360) - np.cos(th + np.pi / 360))
    assert (K * dw).sum() == pytest.approx(1.0, abs=0.01)
    deg = np.degrees(th)
    forward = (K * dw)[deg < 83].sum()
    assert 0.90 < forward < 0.96              # refraction (88 % of the disc) + the rim's surface glint: their ~94 %
    assert (K * dw)[(deg > 84) & (deg < 136)].sum() < 0.025          # past the field of view: surface reflection only
    assert deg[np.argmax(np.where(deg > 100, K, 0))] == pytest.approx(138, abs=2)       # the rainbow
    paraxial = (1 - fx._fresnel(1.0)) ** 2 / (np.pi * (2 - 2 / fx.WATER_IOR) ** 2)    # 2 (i - r) ~ 2 b (1 - 1/n)
    assert paraxial < K[0] < paraxial + 0.1                         # + the grazing rim's reflection


def test_drop_radiance_weights_the_environment():
    env = np.ones((32, 64, 3))
    v = np.array([[1.0, 0, 0], [0, 0.6, -0.8], [0.2, -0.3, 0.9]])
    assert np.allclose(fx.drop_radiance(env, v), 1.0, atol=0.02)     # uniform world: the drop is that world
    lamp = np.zeros((32, 64, 1))
    lamp[16, 32] = 1000.0                                            # one bright texel just above +X
    d = fx.equirect_dirs(64, 32)[16, 32]
    assert d[0] > 0.99
    behind, side, back = fx.drop_radiance(lamp, [d, [np.cos(1.9), np.sin(1.9), 0.0], -d])[:, 0]
    assert behind > 20 * side and behind > 20 * back                  # the lamp behind the drop lights it most
    th, K = fx.drop_phase()
    dOmega = (2 * np.pi / 64) * (np.pi / 32) * np.sqrt(1 - d[2] ** 2)
    assert behind == pytest.approx(K[0] * 1000.0 * dOmega, rel=0.05)


def test_streak_px():
    """A drop falling 8 m/s for 1/60 s (13.3 cm) 10 m ahead of a 50 mm full-frame camera (th = 18/50) on a 1920 px
    frame draws 0.1333/10 / 0.36 x 960 = 35.6 px; 300 m out, 1.2 px; behind the lens, nothing."""
    M = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)   # camera at 0 looking +Y
    th = 18 / 50
    P = np.array([[0.0, 10.0, 0.0], [0.0, 300.0, 0.0], [0.0, -5.0, 0.0]])
    V = np.array([[0.0, 0.0, -8.0]] * 3)
    L, ok = fx.streak_px(P, V, M, th, 1920, 1 / 60)
    assert L[0] == pytest.approx(0.13333 / 10 / th * 960, rel=1e-3)
    assert L[1] == pytest.approx(0.13333 / 300 / th * 960, rel=1e-3) and L[1] < 2
    assert not ok[2] and L[2] == 0


def _rain_box(lo, hi, rate=8.0, d_min=1.0, seed=0):
    rng = np.random.default_rng(seed)
    lo, hi = np.array(lo, float), np.array(hi, float)
    n = int(fx.mp_density(rate, d_min, 6.0) * np.prod(hi - lo))
    P = lo + rng.random((n, 3)) * (hi - lo)
    D = fx.mp_sample(rate, n, rng, d_min, 6.0)
    V = np.zeros((n, 3)); V[:, 2] = -fx.terminal_velocity(D)
    return P, V, D * 1e-3


def _visible(P, V, D, lens, fstop, focus, lamps, pitch=0.0):
    """the runway shot's conditions: background 0.0143 (scene-linear median of its rain-pass probe, measured on the
    v2 and v3 builds), exposure +0.9, 1920 x 1080, 1/60 s; camera at the origin looking +Y, tilted up `pitch` deg."""
    a = math.radians(pitch)
    look = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
    tilt = np.array([[1, 0, 0], [0, math.cos(a), math.sin(a)], [0, -math.sin(a), math.cos(a)]])
    M = np.eye(4); M[:3, :3] = tilt @ look
    r = fx.rain_visibility(P, V, D, M, 18 / lens, 1920, 1 / 60, lamps, 0.0143, lens_m=lens / 1000, fstop=fstop,
                           focus_m=focus, exposure=0.9)
    return int((r["contrast"] >= fx.VISIBLE_STREAK).sum()), r


def test_rain_visibility_flags_what_viewers_did_not_see():
    """v2 (85 mm f/2.8 focused on the aircraft 250 m out; the lit drops 15-22 m away round a 10 000 cd edge light,
    184 W spot aimed at the lens) and v3 (85 mm f/4 focused 150 m; drops 2-8 m away over green inset threshold lights
    8 m out) both drew lit streaks 20-40 px long -- a length test passed them -- and no viewer saw rain. Drops 2-5 m
    from a 10 000 cd light and in focus (50 mm f/8 focused at 4 m) are rain."""
    edge = 4 * math.pi * 10000 / 683
    P, V, D = _rain_box((-5, 14, -0.6), (-2, 22, 0.6))
    n2, r2 = _visible(P, V, D, 85, 2.8, 250.0, [((-3.5, 22.0, -0.6), edge, (0, -1, 0.06), math.cos(math.radians(12.5)), 0.85)],
                      pitch=1.0)
    assert np.median(r2["length_px"][r2["radiance"] > 0.1 * r2["radiance"].max()]) > 4   # long enough by length...
    assert n2 < fx.READS_MIN, n2                                                       # ...and still not seen
    P, V, D = _rain_box((-4, 2, -1.0), (4, 8, 0.5))
    green = [((x, 8.0, -1.0), edge, (0, -1, 0.06), math.cos(math.radians(12.5)), 0.77) for x in (-3.0, 0.0, 3.0)]
    n3, _ = _visible(P, V, D, 85, 4.0, 150.0, green, pitch=0.5)     # tilted to the aircraft, as v3 was
    assert n3 < fx.READS_MIN, n3
    P, V, D = _rain_box((-1.5, 2, -0.8), (2.0, 5, 0.8))
    n4, _ = _visible(P, V, D, 50, 8.0, 4.0, [((0.5, 5.5, -0.6), edge, (0, -1, 0.06), math.cos(math.radians(12.5)), 0.85)])
    assert n4 >= fx.READS_MIN, n4


def test_rain_visibility_lights_a_drop_as_the_rain_pass_shader_does():
    """audit 2026-12-18: the report modelled point and spot lamps only, so area- or sun-lit rain read 0 visible
    streaks and got a false 'noise' warning. Each lamp kind now lights a drop as _drop_shader does (Cycles units)."""
    P = np.array([[0.0, 4.0, 1.5]]); V = np.array([[0.0, 0.0, -6.0]]); D = np.array([2e-3])
    M = np.eye(4); M[:3, :3] = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
    def rad(lamps):
        return fx.rain_visibility(P, V, D, M, 0.2, 1920, 1 / 60, lamps, 0.0143)["radiance"][0]
    at, axis = (0.0, 6.0, 1.5), (0.0, -1.0, 0.0)           # 2 m beyond the drop, shining back along -Y
    point = rad([dict(kind="POINT", pos=at, power=400.0, axis=axis, cos_cone=-1.0, lum=1.0)])
    assert point > 0
    # an area lamp emits P cos / pi d^2 straight ahead: 100 W of area = 400 W of point on its axis
    assert rad([dict(kind="AREA", pos=at, power=100.0, axis=axis, cos_cone=-1.0, lum=1.0)]) == pytest.approx(point)
    # ...and nothing behind it
    assert rad([dict(kind="AREA", pos=at, power=100.0, axis=(0, 1, 0), cos_cone=-1.0, lum=1.0)]) == 0.0
    # a sun's strength is the irradiance itself, from -axis: 400 / (4 pi 2^2) W/m^2 matches the point lamp here
    assert rad([dict(kind="SUN", pos=(0, 0, 0), power=400 / (16 * math.pi), axis=axis, cos_cone=-1.0, lum=1.0)]) \
        == pytest.approx(point)
    # a spot's edge is the shader's smoothstep over its blend, not a hard cut
    c0 = math.cos(math.radians(5))
    inside = dict(kind="SPOT", pos=at, power=400.0, axis=axis, cos_cone=c0, blend=0.0, lum=1.0)
    assert rad([inside]) == pytest.approx(point)
    edge = dict(inside, axis=(math.sin(math.radians(4)), -math.cos(math.radians(4)), 0.0), blend=0.6)
    assert 0 < rad([edge]) < point
    # the legacy 5-tuple still means a point (axis None) or a hard spot
    assert rad([(at, 400.0, None, -1.0, 1.0)]) == pytest.approx(point)
    with pytest.raises(ValueError, match="only POINT, SPOT, AREA, SUN"):
        rad([dict(kind="MESH", pos=at, power=1.0, axis=axis, cos_cone=-1.0, lum=1.0)])


def test_rain_visibility_adds_the_probe_along_the_view():
    """The rain pass adds the probe's drop radiance along each camera ray; a bright sky behind the camera lights rain
    that no lamp touches."""
    P = np.array([[0.0, 4.0, 0.0]]); V = np.array([[0.0, 0.0, -6.0]]); D = np.array([2e-3])
    M = np.eye(4); M[:3, :3] = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
    h, w = 8, 16
    env = np.zeros((h, w, 3)); env[h // 2 - 1:h // 2 + 1, :] = 2.0          # the horizon band: the view is level
    r0 = fx.rain_visibility(P, V, D, M, 0.2, 1920, 1 / 60, [], 0.0143)
    r1 = fx.rain_visibility(P, V, D, M, 0.2, 1920, 1 / 60, [], 0.0143, env=env)
    assert r0["radiance"][0] == 0 and r1["radiance"][0] == pytest.approx(2.0)
    assert r1["contrast"][0] > r0["contrast"][0]
