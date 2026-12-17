"""The Cinematic Product Look's generated files, presets and type (assets/looks/cinematic_product, scripts/look.py).
WHY: a Look is a finish layer that must never supply a world or a palette of its own beyond neutrals; its brand colour
comes from the film. look.json is the single source: the generated page preset, type sheet and Blender preset carry its
values; its preset (low_key) is a named partial look.json merged at install, its formats (16:9, 9:16) the shared 0.3 rules, each checked and measured at
build; its type pair sets English and Chinese in full (GB2312) with lining figures. These pin all of that, and that the
look.py generalisation (a palette without signal/secondary, presets) left sci_viz's generated files unchanged."""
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

ID = "cinematic_product"
D = os.path.join(ROOT, "assets", "looks", ID)
L = json.load(open(os.path.join(D, "look.json"), encoding="utf-8"))
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="no node")


def _node(js):
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_generated_files_are_current_and_sci_viz_unchanged():
    assert look.build(ID, write=False)[0] == [], "run: python3 scripts/look.py build %s" % ID
    assert look.build("sci_viz", write=False)[0] == [], "the generalised look.py must leave sci_viz's files as they were"


def test_look_json_has_the_full_field_set():
    for k in ("name", "version", "about", "purpose", "visual_language", "best_for", "avoid_when", "palette", "type",
              "caption", "light", "ground", "materials", "lens", "grade", "engine", "moves", "motion", "transitions",
              "formats", "presets", "assets", "dont", "reference_frames", "preview", "quality_checks", "example_prompt"):
        assert L.get(k), k
    assert isinstance(L["best_for"], dict) and isinstance(L["avoid_when"], dict), "by register"
    for m in ("reveal", "macro_pass", "orbit", "explode", "ui_lift", "beats"):
        assert m in L["moves"], m
    assert set(L["formats"]) == {"16:9", "9:16"}
    for k in ("pool", "wash"):
        assert k in L["ground"] and L["ground"][k + "_why"]
    assert L["light"]["cards"] and L["light"]["cards_why"] and L["engine"]["stage"]["dither"] > 0
    for kind, a in L["assets"].items():
        assert isinstance(a, dict) and a.get("why"), kind
    assert '"id": "%s"' % ID in L["example_prompt"] and L["version"] in L["example_prompt"]
    for f in [r["file"] for r in L["reference_frames"]["frames"]] + [L["preview"]["sheet"]]:
        assert os.path.isfile(os.path.join(D, f)), "the reference frames ship with the Look: " + f


def test_palette_is_neutrals_only_and_measured():
    P = L["palette"]
    colours = {k: v for k, v in P.items() if isinstance(v, dict) and "hex" in v}
    assert set(colours) == {"ground", "ink"}, "no fixed palette beyond neutrals: the brand colour is the film's"
    for v in colours.values():   # neutral: no channel more than a few levels from the others
        c = [int(v["hex"][i:i + 2], 16) for i in (1, 3, 5)]
        assert max(c) - min(c) <= 12, v
    m = look.measure(P)
    assert P["measured"] == m and "de76_signal_secondary" not in m
    assert m["wcag_on_ground"]["ink"] >= 7
    assert "Machado" not in m["method"], "the method names only what was measured"


def test_presets_merge_check_and_measure():
    for name in L["presets"]:
        R = look.resolve(L, [name])
        assert R["preset"] == name
        look._check_refs(R)
        assert R["palette"]["measured"] == look.measure(R["palette"])
        assert not look._refuse(R["palette"]["measured"])
    low = look.resolve(L, ["low_key"])
    assert low["light"]["rig"] == "product_low_key" and low["light"]["hdri"] == "studio_small_05"
    assert low["palette"]["ground"]["hex"] != L["palette"]["ground"]["hex"] and low["caption"] == L["caption"]
    F = L["formats"]["9:16"]
    H = F["caption"]["home"]
    assert F["sensor_mm"] == [20.25, 36], "the sensor turned for the tall frame"
    assert F["caption"]["size_px"] >= 56 and F["label_px"] >= 32 and H[1] + F["caption"]["size_px"] * 1.7 <= 0.81 * F["frame"][1] + 1, \
        "the 9:16 caption ends above the platform's description band (formats['9:16'].why)"
    assert L["formats"]["16:9"]["caption"]["home"] == [L["caption"]["home"]["x"], L["caption"]["home"]["y"]]
    with pytest.raises(SystemExit):
        look.resolve(L, ["no_such"])


def test_merge_is_deep_and_replaces_lists():
    a = {"x": {"y": 1, "z": [1, 2]}, "w": 3}
    assert look.merge(a, {"x": {"z": [9]}}) == {"x": {"y": 1, "z": [9]}, "w": 3}
    assert a == {"x": {"y": 1, "z": [1, 2]}, "w": 3}, "the base is not changed"


def test_css_carries_type_and_the_one_caption_home():
    css = open(os.path.join(D, "look.css"), encoding="utf-8").read()
    T, C = L["type"], L["caption"]
    assert "--look-signal" not in css and "--look-secondary" not in css
    assert "left:%dpx;top:%dpx" % (C["home"]["x"], C["home"]["y"]) in css
    assert (C["home"]["x"] / C["home"]["frame"][0], C["home"]["y"] / C["home"]["frame"][1]) == pytest.approx(caption_spots.HOME)
    assert "background" not in css.split(".look-caption{")[1].split("}")[0], "no band, no capsule"
    assert css.index('"%s"' % T["latin"]["family"]) < css.index('"%s", sans-serif' % T["cjk"]["family"]), "Latin first: lining digits"


def test_type_pair_covers_english_and_chinese():
    from fontTools.ttLib import TTFont
    import cjk_type_qa
    f = TTFont(os.path.join(ROOT, "assets", "fonts", L["type"]["latin"]["file"]))
    cmap = f.getBestCmap()
    latin = "".join(chr(c) for c in range(0x20, 0x7f)) + "·–—‘’“”…€£¥©®™°×±−µ%‰"
    assert [c for c in latin if ord(c) not in cmap] == []
    # lining by default: Inter has no old-style figures to switch to, and its ten digits stand on one height
    assert "onum" not in {r.FeatureTag for r in f["GSUB"].table.FeatureList.FeatureRecord}
    tops = [f["glyf"][cmap[ord(d)]].yMax for d in "0123456789"]
    assert max(tops) - min(tops) <= 0.02 * max(tops), tops
    assert "wght" in {a.axisTag for a in f["fvar"].axes}, "a variable face: every weight"
    gb = "".join(chr(c) for c in range(0x4E00, 0xA000) if _gb2312(chr(c)))
    assert len(gb) == 6763
    assert cjk_type_qa.subset_coverage(gb + "，。、；：？！「」『』（）《》【】—…·") == [], "every GB2312 hanzi and the punctuation"
    cj = TTFont(os.path.join(ROOT, "assets", "fonts", L["type"]["cjk"]["file"]))
    assert "wght" in {a.axisTag for a in cj["fvar"].axes}


def _gb2312(ch):
    try:
        ch.encode("gb2312")
        return True
    except UnicodeEncodeError:
        return False


@needs_node
def test_look_js_is_look_json_and_lenses_are_real():
    got = _node("const L = require(%s); console.log(JSON.stringify({data: L.data, create: L.create,"
                " cams: %s.map((f) => L.camera(f, {metresPerUnit: 1}))}))"
                % (json.dumps(os.path.join(D, "look.js")), json.dumps(list(L["lens"]["framings"]))))
    assert got["data"] == L
    assert got["create"]["background"] == L["palette"]["ground"]["hex"] and got["create"]["toneMapping"] == "agx"
    for (fr, F), c in zip(L["lens"]["framings"].items(), got["cams"]):
        assert c["fov"] == pytest.approx(2 * math.degrees(math.atan(10.125 / F["mm"])))
        assert c["lens"] == pytest.approx(F["mm"] / 1000 / (2 * F["f"]))


def test_look_json_references_resolve():
    rig, lib = look._check_refs(L)
    assert L["light"]["rig"] == "product_soft" and lib["id"] == L["light"]["hdri"]
    assert L["engine"]["stage"]["passes"] >= 32


def test_install_with_presets_writes_the_merged_finish(tmp_path):
    hd = os.path.join(os.path.expanduser("~"), ".topic-to-video", "assets", "polyhaven", "studio_small_05")
    if not os.path.isdir(hd):
        pytest.skip("the low-key HDRI is not cached here")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "look.py"), "install", ID, str(tmp_path),
                        "--preset", "low_key"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    for p in ("look/look.css", "look/look.js", "look/look_blender.py", "look/product.js", "stage3d.js",
              "look/fonts/" + L["type"]["latin"]["file"], "look/fonts/" + L["type"]["cjk"]["file"]):
        assert (tmp_path / p).is_file(), p
    assert not (tmp_path / "look" / "sci.js").exists(), "only this Look's own components"
    css = (tmp_path / "look" / "look.css").read_text()
    F = L["formats"]["9:16"]["caption"]["home"]
    assert "left:%dpx;top:%dpx" % tuple(F) in css and "max-aspect-ratio:1/1" in css and "--look-ground:#141517" in css
    assert '"preset": "low_key"' in (tmp_path / "look" / "look.js").read_text()
    assert list((tmp_path / "assets" / "polyhaven" / "studio_small_05").glob("*.hdr"))
    bad = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "look.py"), "build", ID, "--preset", "low_key"],
                         capture_output=True, text=True)
    assert bad.returncode == 2, "a preset is chosen at install, not at build"
