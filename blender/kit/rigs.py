"""Named light rigs (rigs.json beside this module), placed from the subject's bounds and the camera. Plain Python, the
same maths as assets/html/stage3d/rigs.js: studio.rig() builds a placement in Blender, st.rig() on the page.

    from blender.kit import rigs
    R = rigs.place(rigs.get("sci_dark"), lo, hi, cam_pos)      # Blender's frame (Z up), metres
    R["lights"]   # [{name, pos, aim, up, w, h, energy, color}]: up = the direction of the light's height side
    R["hdri"], R["hdri_strength"], R["rotation"]["blender"|"three"], R["view"], R["centre"], R["size"]
"""
import copy
import json
import math
import os

from . import hdri

HERE = os.path.dirname(os.path.abspath(__file__))
RIGS = os.path.join(HERE, "rigs.json")
TOP = ("hdri", "hdri_strength", "key_azimuth", "view", "strength")     # what an override may change


def rigs():
    with open(RIGS, encoding="utf-8") as fh:
        return json.load(fh)["rigs"]


def get(name, **overrides):
    """Rig `name` with top-level fields (TOP) overridden; refuses an unknown rig or field."""
    all_ = rigs()
    if name not in all_:
        raise KeyError("no light rig %r (%s)" % (name, ", ".join(all_)))
    bad = set(overrides) - set(TOP)
    if bad:
        raise ValueError("rig %s: cannot override %s (only %s)" % (name, ", ".join(sorted(bad)), ", ".join(TOP)))
    r = copy.deepcopy(all_[name])
    r.update(overrides)
    r["name"] = name
    return r


def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _unit(a):
    n = math.sqrt(_dot(a, a))
    return [x / n for x in a]


def place(rig, lo, hi, cam):
    """The rig's lights around the box lo..hi seen from `cam` (Blender's frame, Z up)."""
    centre = [(a + b) / 2 for a, b in zip(lo, hi)]
    size = max(math.sqrt(_dot(_sub(hi, lo), _sub(hi, lo))), 1e-3)
    f = _sub(cam, centre)
    if rig.get("frame") == "level":                  # a world-placed light (the sun): the frame stands level
        f[2] = 0.0
    f = _unit(f) if _dot(f, f) > 1e-12 else [0.0, -1.0, 0.0]
    up = [0.0, 0.0, 1.0]
    right = _unit(_cross(f, up)) if abs(_dot(f, up)) < 0.98 else [1.0, 0.0, 0.0]
    up = _unit(_cross(right, f))
    out = []
    for L in rig["lights"]:
        a, b, c = L["at"]
        pos = [centre[i] + size * (a * f[i] + b * right[i] + c * up[i]) for i in range(3)]
        d = _unit(_sub(centre, pos))
        z = [0.0, 0.0, 1.0]
        p = _unit(_sub(z, [_dot(z, d) * x for x in d]))     # world up, square to the aim: Blender's to_track_quat
        h = p if L["long"] == "Y" else _cross([-x for x in d], p)
        dist = math.sqrt(_dot(_sub(pos, centre), _sub(pos, centre)))
        out.append(dict(name=L["name"], pos=pos, aim=centre, up=h, w=L["size"][0] * size, h=L["size"][1] * size,
                        energy=rig["strength"] * L["irr"] * dist ** 2, color=L.get("color", [1.0, 1.0, 1.0])))
    # the camera's azimuth from the subject: the lens' right is at phi - 90
    phi = math.degrees(math.atan2(right[1], right[0])) + 90.0
    az = (phi - rig["key_azimuth"]) % 360.0
    return dict(name=rig["name"], centre=centre, size=size, frame_up=up, lights=out, hdri=rig["hdri"],
                hdri_strength=rig["hdri_strength"], view=rig["view"], key_world_azimuth=az,
                rotation={e: hdri.rotation(rig["hdri"], az, e) for e in hdri.ENGINES})
