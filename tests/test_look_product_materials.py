"""The Cinematic Product Look's material roles (assets/looks/cinematic_product/look.json materials) on the stage.
WHY: a Look's materials are measured kinds (blender/kit/measured.json), never eyeballed; a product film builds a part to
the product's real spec from them. Every role must build through Stage3D.measured with its overrides, its colour a
neutral from the palette or a stated hex (the Look has no colour of its own), and the brand colour only through the
`signal` role with the film's own hex."""
import json
import os

import pytest

from test_look_materials import needs_kit, spec  # noqa: F401  (the stage's measured-material spec, in node)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOK = json.load(open(os.path.join(ROOT, "assets", "looks", "cinematic_product", "look.json"), encoding="utf-8"))
ROLES = {k: v for k, v in LOOK["materials"].items() if isinstance(v, dict)}
MEASURED = json.load(open(os.path.join(ROOT, "blender", "kit", "measured.json")))["materials"]


def _over(r):
    pal = LOOK["palette"]
    o = {k: (pal[r[k]]["hex"] if k == "color" and r[k] in pal else r[k]) for k in ("color", "roughness", "transmission") if k in r}
    if r["kind"] in ("glass", "plastic_pmma"):
        o["thickness"] = 0.004
    return o


def test_roles_are_measured_kinds_with_neutral_colours():
    assert {"anodized_aluminium", "polished_metal", "glass", "matte_plastic", "rubber", "signal"} <= set(ROLES)
    for name, r in ROLES.items():
        assert r["kind"] in MEASURED or r["kind"] == "brushed_steel", name
        assert r.get("use"), name
        if "roughness" in r:
            assert r.get("roughness_why"), "a hand-set roughness says why: " + name
        if "color" in r:
            h = LOOK["palette"][r["color"]]["hex"] if r["color"] in LOOK["palette"] else r["color"]
            c = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
            assert max(c) - min(c) <= 12, "a neutral, not a palette colour: " + name
    assert "color" not in ROLES["signal"], "the signal role takes the film's brand hex, the Look has none"


@needs_kit
def test_every_role_builds_on_the_stage(spec):
    names = list(ROLES)
    o = spec([[ROLES[k]["kind"], _over(ROLES[k])] for k in names] + [["plastic_pc", {**_over(ROLES["signal"]), "color": "#6965db"}]])["out"]
    for name, s in zip(names, o):
        assert not isinstance(s, str), (name, s)
        r = ROLES[name]
        if "roughness" in r and r["kind"] != "brushed_steel":
            assert s["roughness"] == r["roughness"], name
        if "color" in r:
            assert s["color"] == {"hex": _over(r)["color"]}, name
        if MEASURED.get(r["kind"], {}).get("metal"):
            assert s["metalness"] == 1, name
    assert o[-1]["color"] == {"hex": "#6965db"} and o[-1]["transmission"] == 0, "the brand hex through the signal role"
