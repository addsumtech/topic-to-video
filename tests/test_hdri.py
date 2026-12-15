"""blender/kit/hdri.py + scripts/hdri.py — the HDRI library. WHY: every film was lit by the one studio the kit shipped,
a measured cause of samey pictures floating in a void; the library gives ~12 vetted CC0 HDRIs, each with metadata
measured from its file and one azimuth both engines agree on. These pin: the manifest is complete, CC0 and credited;
the measurement finds a known sun where it is and calls a flat-topped one clipped; one world azimuth turns into each
engine's rotation and back (the mapping measured by rendering, 2026-12-15, in the module docstring); and a missing
file offline is an error, never a silent fallback. No rendering, no network."""
import json
import math
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from blender.kit import hdri  # noqa: E402
import asset_fetch  # noqa: E402
import imagefetch  # noqa: E402

FIELDS = {"id", "title", "category", "use", "avoid", "why", "license", "license_url", "artist", "credit", "source",
          "resolution", "file", "size_mb", "sha256", "measured"}
MEASURED = {"key", "key_to_ambient", "key_flux_share", "mean_luminance", "key_cct_K", "ambient_cct_K", "key_xy",
            "ambient_xy", "key_peak_plateau_px", "key_clips"}


def test_manifest_entries_are_complete_cc0_and_credited():
    lib = hdri.library()
    assert 10 <= len(lib) <= 14
    cats = set()
    for hid, e in lib.items():
        assert set(e) == FIELDS, (hid, set(e) ^ FIELDS)
        assert e["license"] == "CC0" and e["license_url"] == "https://polyhaven.com/license", hid
        assert e["artist"] and e["credit"] == "Poly Haven" and e["source"] == "https://polyhaven.com/a/" + hid, hid
        assert imagefetch._license_ok(e["license"])
        assert e["file"] == "%s_%s.hdr" % (hid, e["resolution"]) and len(e["sha256"]) == 64, hid
        assert all(e[k].strip() for k in ("title", "category", "use", "avoid", "why")), hid
        m = e["measured"]
        assert set(m) == MEASURED, (hid, set(m) ^ MEASURED)
        k = m["key"]
        assert 0 <= k["azimuth_u"] < 360 and -90 <= k["elevation"] <= 90 and 0 < k["solid_angle_sr"] < 4 * math.pi
        assert m["key_to_ambient"] > 0 and 0 < m["key_flux_share"] <= 1 and m["mean_luminance"] > 0
        assert 1000 < m["key_cct_K"] < 25000 and 1000 < m["ambient_cct_K"] < 25000
        cats.add(e["category"].split(" / ")[0])
    assert {"studio", "interior", "exterior"} <= cats


def _sky(w, u_deg, el_deg, radius_deg, peak, flat):
    """A dim sky (0.05) with a sun at (u_deg, el_deg): a flat disc (a clipped capture) or a cone peaking at its
    centre (an unclipped one)."""
    h = w // 2
    el = (0.5 - (np.arange(h) + 0.5) / h) * math.pi
    az = (np.arange(w) + 0.5) / w * 2 * math.pi
    d = np.stack([np.cos(el)[:, None] * np.cos(az)[None], np.cos(el)[:, None] * np.sin(az)[None],
                  np.sin(el)[:, None] * np.ones((1, w))], -1)
    a, e = math.radians(u_deg), math.radians(el_deg)
    ang = np.degrees(np.arccos(np.clip(d @ [math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)], -1, 1)))
    sun = np.where(ang < radius_deg, peak if flat else peak * (1 - ang / radius_deg), 0.0)
    return np.repeat((0.05 + sun)[..., None], 3, axis=2).astype(np.float32)


@pytest.mark.parametrize("u, el", [(90, 30), (355, 10), (200, 60)])
def test_measure_finds_a_known_sun(u, el):
    m = hdri.measure(_sky(1024, u, el, 2.0, 5000.0, flat=False))
    k = m["key"]
    assert abs((k["azimuth_u"] - u + 180) % 360 - 180) < 0.5 and abs(k["elevation"] - el) < 0.5, k
    cap = 2 * math.pi * (1 - math.cos(math.radians(2.0)))
    assert 0.1 * cap < k["solid_angle_sr"] < cap, k           # the half-peak core of the cone, inside its cap
    assert m["key_to_ambient"] > 1 and not m["key_clips"], m


def test_measure_calls_a_flat_topped_sun_clipped_and_a_sun_on_the_seam_one_source():
    assert hdri.measure(_sky(1024, 140, 25, 2.0, 5000.0, flat=True))["key_clips"]
    m = hdri.measure(_sky(1024, 0.0, 5, 2.0, 5000.0, flat=True))   # straddles the left/right edge
    cap = 2 * math.pi * (1 - math.cos(math.radians(2.0)))
    assert abs(m["key"]["solid_angle_sr"] - cap) < 0.15 * cap, m["key"]
    assert abs((m["key"]["azimuth_u"] + 180) % 360 - 180) < 0.5


@pytest.mark.parametrize("engine", hdri.ENGINES)
@pytest.mark.parametrize("u, a", [(0, 0), (216.2, 225), (33.6, 90), (359, 1), (120, 300)])
def test_azimuth_round_trip(engine, u, a):
    r = hdri.rotation_for(u, a, engine)
    assert -math.pi <= r < math.pi
    assert abs((hdri.world_azimuth(u, r, engine) - a + 180) % 360 - 180) < 1e-9


def test_the_measured_mapping_and_its_opposite_senses():
    # the renders (2026-12-15): Blender R=0 put u=90 at A=90 and u=30 at A=150; R=+60 moved both by -60; three.js
    # R=0 put them at the same A and R=+60 moved them by +60
    for engine, sense in (("blender", -1), ("three", 1)):
        for u, a0 in ((90, 90), (30, 150)):
            assert hdri.world_azimuth(u, 0.0, engine) == pytest.approx(a0)
            assert hdri.world_azimuth(u, math.radians(60), engine) == pytest.approx((a0 + sense * 60) % 360)
    hid = next(iter(hdri.library()))
    assert hdri.rotation(hid, 140, "blender") == pytest.approx(-hdri.rotation(hid, 140, "three"))
    with pytest.raises(ValueError):
        hdri.rotation_for(0, 0, "unity")


def test_read_hdr_reads_flat_and_rle_scanlines(tmp_path):
    w, h = 16, 2
    flat = bytes([128, 64, 32, 129]) * w                         # (0.5, 0.25, 0.125) * 2
    runs = bytes([2, 2, 0, w]) + b"".join(bytes([128 + w, v]) for v in (128, 64, 32, 129))
    p = tmp_path / "t.hdr"
    p.write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (h, w) + flat + runs)
    img = hdri.read_hdr(str(p))
    assert img.shape == (h, w, 3) and np.allclose(img, [1.0, 0.5, 0.25])


def test_path_is_loud_when_missing_and_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(hdri, "CACHE", str(tmp_path / "assets" / "polyhaven"))
    hid = next(iter(hdri.library()))

    def offline(url):
        raise imagefetch.FetchError("network: no route to host", "network")
    monkeypatch.setattr(asset_fetch, "_fetch", offline)
    with pytest.raises(RuntimeError, match="not cached .* could not be fetched"):
        hdri.path(hid)
    with pytest.raises(KeyError, match="no HDRI"):
        hdri.path("no_such_hdri")


def test_path_fetches_into_the_cache_and_refuses_a_different_file(tmp_path, monkeypatch):
    cache = tmp_path / "assets" / "polyhaven"
    monkeypatch.setattr(hdri, "CACHE", str(cache))
    hid, e = next(iter(hdri.library().items()))
    url = "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/%s/%s" % (e["resolution"], e["file"])
    pages = {asset_fetch.PH + "/info/" + hid: {"type": 0, "name": e["title"], "authors": {e["artist"]: "All"}},
             asset_fetch.PH + "/files/" + hid: {"hdri": {e["resolution"]: {"hdr": {"url": url}}}},
             url: b"not the measured file"}
    monkeypatch.setattr(asset_fetch, "_fetch", lambda u: pages[u] if isinstance(pages[u], bytes) else json.dumps(pages[u]).encode())
    with pytest.raises(RuntimeError, match="not the one the library measured"):
        hdri.path(hid)
    rec = json.load(open(cache / hid / (e["file"] + ".json")))       # asset_fetch's licence record, as usual
    assert rec["license"] == "CC0" and rec["source"] == e["source"]


def test_get_copies_the_file_and_its_licence_where_film_deliver_credits_it(tmp_path, monkeypatch):
    cache = tmp_path / "cache" / "assets" / "polyhaven"
    hid, e = next(iter(hdri.library().items()))
    (cache / hid).mkdir(parents=True)
    (cache / hid / e["file"]).write_bytes(b"hdr")
    rec = {"title": e["title"], "license": "CC0", "artist": e["artist"], "credit": "Poly Haven", "source": e["source"],
           "provider": "Poly Haven", "fetched_by": "asset_fetch"}
    (cache / hid / (e["file"] + ".json")).write_text(json.dumps(rec))
    monkeypatch.setattr(hdri, "CACHE", str(cache))
    film = tmp_path / "film"
    p = hdri.get(hid, str(film))
    assert p == str(film / "assets" / "polyhaven" / hid / e["file"]) and os.path.isfile(p + ".json")
    lines = asset_fetch.credit_lines(str(film))
    assert len(lines) == 1 and e["source"] in lines[0] and "CC0" in lines[0]
