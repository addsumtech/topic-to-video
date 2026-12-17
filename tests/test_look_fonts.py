"""The sci_viz Look's type pair, read from the bundled font files themselves.
WHY: a glyph the face cannot draw is an empty box beside correct type and reads as a rendering bug. look.json claims
the zh face covers GB2312's 6763 hanzi and the en face the signs a science caption uses; this asks the files (the
subset is DERIVED from the gb2312 codec, assets/fonts/NOTO-SC-SUBSET-NOTE.txt, so a re-subset that dropped a row would
pass silently otherwise). Also the per-format type rules (16:9 and 9:16) land in look.css."""
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "assets", "looks", "sci_viz")
LOOK = json.load(open(os.path.join(D, "look.json"), encoding="utf-8"))
FONTS = os.path.join(ROOT, "assets", "fonts")
TTFont = pytest.importorskip("fontTools.ttLib").TTFont


def _cmap(key):
    return set(TTFont(os.path.join(FONTS, LOOK["type"][key]["file"]), lazy=True).getBestCmap())


def _gb2312_hanzi():
    """every hanzi GB2312 encodes: rows 16-87 (lead bytes 0xB0-0xF7), each cell 0xA1-0xFE that decodes"""
    out = []
    for hi in range(0xB0, 0xF8):
        for lo in range(0xA1, 0xFF):
            try:
                out.append(ord(bytes([hi, lo]).decode("gb2312")))
            except UnicodeDecodeError:
                pass
    return out


def test_the_zh_face_draws_every_gb2312_hanzi_and_cjk_punctuation():
    cm, han = _cmap("cjk"), _gb2312_hanzi()
    assert len(han) == 6763, "GB2312 defines 6763 hanzi"
    missing = [chr(c) for c in han if c not in cm]
    assert not missing, "%d GB2312 hanzi missing, e.g. %s" % (len(missing), "".join(missing[:20]))
    punct = "，。、：；！？“”‘’（）《》【】—…·～"
    assert all(ord(c) in cm for c in punct), [c for c in punct if ord(c) not in cm]
    assert LOOK["type"]["cjk"]["coverage"].startswith("GB2312's 6763")


def test_the_en_face_draws_ascii_and_the_signs_a_science_caption_uses():
    cm = _cmap("latin")
    assert all(c in cm for c in range(0x20, 0x7F)), "printable ASCII"
    signs = "°µ×−–—‰μΩ²³ ≈→±·"
    assert all(ord(c) in cm for c in signs), [c for c in signs if ord(c) not in cm]


def test_both_formats_set_their_type_and_caption_home_in_the_css():
    css = open(os.path.join(D, "look.css"), encoding="utf-8").read()
    F = LOOK["formats"]
    h, v = F["16:9"], F["9:16"]
    assert h["caption"]["home"] == [LOOK["caption"]["home"]["x"], LOOK["caption"]["home"]["y"]]
    assert "left:%dpx;top:%dpx" % tuple(h["caption"]["home"]) in css and "--look-caption-size:%dpx" % h["caption"]["size_px"] in css
    portrait = css[css.index("@media (max-aspect-ratio:1/1)"):]
    assert "left:%dpx;top:%dpx;max-width:%dpx" % (*v["caption"]["home"], v["caption"]["max_width_px"]) in portrait
    assert "--look-caption-size:%dpx" % v["caption"]["size_px"] in portrait
    # the 9:16 caption clears the platform's bands (remotion/src/runtime/safeZone.ts SOCIAL: bottom 19 %, right 14 %
    # from 40 % of the height down): two lines at the caption's line height end above 81 % and stay left of 86 %
    W, H = v["frame"]
    half = v["caption"]["size_px"] * LOOK["type"]["caption_line_height"]   # two lines: half their height = one line
    assert v["caption"]["home"][1] + half <= 0.81 * H
    assert v["caption"]["home"][0] + v["caption"]["max_width_px"] / 2 <= 0.86 * W and v["caption"]["home"][0] - v["caption"]["max_width_px"] / 2 >= 0.04 * W
