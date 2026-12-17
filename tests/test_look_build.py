"""A Look's generated files and measured palette (scripts/look.py, assets/looks/README.md).
WHY: look.json is the single source of a Look (assets/looks/sci_viz): the page preset (look.js), the type sheet
(look.css) and the Blender preset (look_blender.py) are generated from it, so a value changed in one place reaches the
page and Cycles alike. These pin that the generated files are current and carry look.json's values, that the
palette's contrast and colour-blind separation are measured (not claimed), that the ground cyclorama is the same shape in
both engines, and that the lens is a real focal length and f-number."""
import json
import math
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import caption_spots  # noqa: E402
import look  # noqa: E402

D = os.path.join(ROOT, "assets", "looks", "sci_viz")
L = json.load(open(os.path.join(D, "look.json"), encoding="utf-8"))
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="no node")


def _node(js):
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_generated_files_are_current():
    stale, _ = look.build("sci_viz", write=False)
    assert stale == [], "run: python3 scripts/look.py build sci_viz (%s)" % stale


def test_palette_is_measured_and_holds_its_floors():
    m = look.measure(L["palette"])
    assert L["palette"]["measured"] == m, "palette.measured is what look.py measures"
    assert min(m["wcag_on_ground"].values()) >= look.MIN_CONTRAST
    assert min(m["de76_signal_secondary"].values()) >= look.MIN_CVD_DE
    # a pair that collapses for a deuteranope (red vs green of equal lightness) is refused
    bad = json.loads(json.dumps(L["palette"]))
    bad["signal"]["hex"], bad["secondary"]["hex"] = "#c0392b", "#6b8e23"
    assert any("deutan" in b or "protan" in b for b in look._refuse(look.measure(bad)))


def test_contrast_matches_wcag_reference_values():
    assert look.contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert look.contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


def test_css_carries_the_type_and_caption_home():
    css = open(os.path.join(D, "look.css"), encoding="utf-8").read()
    T, C = L["type"], L["caption"]
    assert "--look-caption-size:%dpx" % T["sizes_px_1080p"]["caption"] in css
    assert T["sizes_px_1080p"]["caption"] >= 56 and T["sizes_px_1080p"]["label"] >= 32
    assert (C["home"]["x"] / C["home"]["frame"][0], C["home"]["y"] / C["home"]["frame"][1]) == pytest.approx(caption_spots.HOME)
    assert "left:%dpx;top:%dpx" % (C["home"]["x"], C["home"]["y"]) in css
    assert "lining-nums tabular-nums" in css and "lining-nums proportional-nums" in css
    for k in ("latin", "cjk"):
        assert 'url("fonts/%s")' % T[k]["file"] in css
        assert os.path.isfile(os.path.join(ROOT, "assets", "fonts", T[k]["file"]))
    assert css.index('"%s"' % T["latin"]["family"]) < css.index('"%s", sans-serif' % T["cjk"]["family"]), "Latin face first: lining digits"


def test_latin_face_has_lining_figures_and_the_signs_readouts_use():
    from fontTools.ttLib import TTFont
    f = TTFont(os.path.join(ROOT, "assets", "fonts", L["type"]["latin"]["file"]))
    cmap = f.getBestCmap()
    assert all(ord(c) in cmap for c in "0123456789−°µμ")
    feats = {r.FeatureTag for r in f["GSUB"].table.FeatureList.FeatureRecord}
    assert "lnum" in feats


@needs_node
def test_look_js_is_look_json():
    got = _node("const L = require(%s); console.log(JSON.stringify({data: L.data, create: L.create, prof: L.cycProfile(2.5),"
                " cams: ['wide', 'medium', 'close', 'macro'].map((f) => L.camera(f, {metresPerUnit: 0.01}))}))"
                % json.dumps(os.path.join(D, "look.js")))
    assert got["data"] == L
    E = L["engine"]["stage"]
    assert got["create"] == {"toneMapping": E["toneMapping"], "passes": E["passes"], "pixelRatio": E["pixelRatio"],
                             "dither": E["dither"], "background": L["palette"]["ground"]["hex"]}
    sys.path.insert(0, D)
    import look_blender
    py = look_blender.cyc_profile(2.5)
    assert len(got["prof"]) == len(py)
    assert [v for p in got["prof"] for v in p] == pytest.approx([v for p in py for v in p], abs=1e-12), "one cyclorama in both engines"
    for fr, c in zip(("wide", "medium", "close", "macro"), got["cams"]):
        F = L["lens"]["framings"][fr]
        assert c["fov"] == pytest.approx(2 * math.degrees(math.atan(10.125 / F["mm"])))
        assert c["lens"] == pytest.approx(F["mm"] / 1000 / (2 * F["f"]) / 0.01)


def test_cyclorama_profile_is_a_closed_shell_with_no_crease():
    """WHY: v0's open sweep showed its far edge and its floor-wall line from some cameras. The shell turned from this
    profile starts on the axis facing up and ends on the axis facing down (closed), and its normal turns smoothly
    through every seam (no crease to light as a line)."""
    import math
    sys.path.insert(0, D)
    import look_blender
    S, size = L["ground"]["cyc_sizes"], 2.0
    p = look_blender.cyc_profile(size)
    assert len(p) == 2 + S["segments"][0] + S["segments"][1]
    assert p[0] == (0.0, 0.0, 0.0, 1.0) and p[1] == (S["floor"] * size, 0.0, 0.0, 1.0), "the floor disc, facing up"
    assert p[-1] == pytest.approx((0, (S["cove"] + S["dome"]) * size, 0, -1), abs=1e-9), "the dome closes on the axis, facing down"
    turns = [math.degrees(math.acos(max(-1.0, min(1.0, a[2] * b[2] + a[3] * b[3])))) for a, b in zip(p, p[1:])]
    assert max(turns) < 6.0, "the normal turns a few degrees a ring at most (%.2f)" % max(turns)
    assert all(abs(math.hypot(q[2], q[3]) - 1) < 1e-12 for q in p)
    for (r0, u0, a0, b0), (r1, u1, a1, b1) in zip(p[1:], p[2:]):   # the normal is the surface's: square to each chord
        assert abs(((r1 - r0) * (a0 + a1) + (u1 - u0) * (b0 + b1)) / 2 / math.hypot(r1 - r0, u1 - u0)) < 0.01


def test_look_json_references_resolve():
    rig, lib = look._check_refs(L)
    assert L["light"]["rig"] == "sci_dark" and lib["id"] == L["light"]["hdri"]
    assert L["grade"]["tone_mapping"] == L["engine"]["stage"]["toneMapping"] == rig["view"]
    assert L["engine"]["stage"]["passes"] >= 32, "the probe's occluded environment and the lens need 32+ passes"


def test_list_gives_each_look_its_fit_and_frames():
    out = "\n".join(look.listing())
    for look_id in ("sci_viz", "cinematic_product"):
        assert out.count("\n%s " % look_id) + out.startswith(look_id + " ") == 1, look_id
    assert "avoid_when · product launch / promo:" in out and "presets: low_key (the dark studio" in out
    for f in L["reference_frames"]["frames"]:
        assert "assets/looks/sci_viz/" + f["file"] in out and os.path.isfile(os.path.join(D, f["file"]))


def test_install_copies_what_the_page_loads(tmp_path):
    hd = os.path.join(os.path.expanduser("~"), ".topic-to-video", "assets", "polyhaven", L["light"]["hdri"])
    if not os.path.isdir(hd):
        pytest.skip("the Look's HDRI is not cached here")
    look.install("sci_viz", str(tmp_path))
    for p in ("look/look.css", "look/look.js", "look/sci.js", "stage3d.js",
              "look/fonts/" + L["type"]["latin"]["file"], "look/fonts/" + L["type"]["cjk"]["file"]):
        assert (tmp_path / p).is_file(), p
    assert list((tmp_path / "assets" / "polyhaven" / L["light"]["hdri"]).glob("*.hdr"))
