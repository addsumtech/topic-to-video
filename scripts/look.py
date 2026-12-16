#!/usr/bin/env python3
"""look — a Look's generated files and its hand-off into a film (assets/looks/README.md).

    python3 scripts/look.py build <id>              # assets/looks/<id>/look.json -> look.css, look.js, look_blender.py
    python3 scripts/look.py check <id>              # exit 1 if a generated file or palette.measured is out of date
    python3 scripts/look.py install <id> <film_dir> # copy the Look, its fonts, stage3d.js and its HDRI into the film

look.json is the single source; nothing in the three generated files is written by hand (the page logic and the
Blender logic are templates here, the values come from look.json). `build` also MEASURES the palette — WCAG 2.x
contrast of ink, signal and secondary on the ground, and CIE76 dE between signal and secondary (and each against the
ground) under protan, deutan and tritan vision (Machado, Oliveira & Fernandes 2009, severity 1, on linear RGB) — into
look.json's palette.measured, and refuses a palette under 4.5:1 or a signal/secondary pair under dE 20 in any of them.
`install` puts everything a film page loads under <film_dir>/look/ (look.css finds its fonts at look/fonts/) and the
rig's HDRI where st.rig looks for it (<film_dir>/assets/polyhaven/<hdri>/, via hdri.py get).
Exit 0 done, 1 a check failed, 2 usage.
"""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOKS = os.path.join(ROOT, "assets", "looks")
FONTS = os.path.join(ROOT, "assets", "fonts")
_USAGE = "usage: look.py build <id> | check <id> | install <id> <film_dir>"

MIN_CONTRAST = 4.5        # WCAG 2.x AA for text; the ink and both colours must hold it on the ground
MIN_CVD_DE = 20.0         # CIE76: signal vs secondary must stay clearly apart under every simulated deficiency
MACHADO = {               # Machado, Oliveira & Fernandes 2009, severity 1.0, linear RGB
    "protan": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
    "deutan": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
    "tritan": [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]],
}


def lin(hexc):
    h = hexc.lstrip("#")
    if len(h) != 6:
        raise ValueError("look: colour must be #rrggbb, got %r" % hexc)
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]


def _lum(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    ya, yb = sorted((_lum(lin(a)), _lum(lin(b))))
    return (yb + 0.05) / (ya + 0.05)


def _lab(c):
    c = [min(1.0, max(0.0, v)) for v in c]
    X = [0.4124 * c[0] + 0.3576 * c[1] + 0.1805 * c[2], 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2],
         0.0193 * c[0] + 0.1192 * c[1] + 0.9505 * c[2]]
    f = [(v / w) ** (1 / 3) if v / w > (6 / 29) ** 3 else v / w / (3 * (6 / 29) ** 2) + 4 / 29
         for v, w in zip(X, (0.95047, 1.0, 1.08883))]
    return [116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])]


def _de(a, b):
    return sum((x - y) ** 2 for x, y in zip(_lab(a), _lab(b))) ** 0.5


def _sim(m, c):
    return [sum(m[i][j] * c[j] for j in range(3)) for i in range(3)]


def measure(pal):
    """The palette's measured block (rounded as written to look.json)."""
    g, ink, s, s2 = (pal[k]["hex"] for k in ("ground", "ink", "signal", "secondary"))
    out = {"wcag_on_ground": {k: round(contrast(pal[k]["hex"], g), 2) for k in ("ink", "signal", "secondary")},
           "de76_signal_secondary": {"normal": round(_de(lin(s), lin(s2)), 1)},
           "de76_signal_ground": {"normal": round(_de(lin(s), lin(g)), 1)}}
    for name, m in MACHADO.items():
        out["de76_signal_secondary"][name] = round(_de(_sim(m, lin(s)), _sim(m, lin(s2))), 1)
        out["de76_signal_ground"][name] = round(_de(_sim(m, lin(s)), _sim(m, lin(g))), 1)
    out["method"] = ("WCAG 2.x relative-luminance contrast; CIE76 dE in L*a*b* (D65) after Machado, Oliveira & "
                     "Fernandes 2009 (severity 1) on linear RGB; written by scripts/look.py build")
    return out


def _refuse(m):
    bad = ["%s %.2f:1 on the ground" % (k, v) for k, v in m["wcag_on_ground"].items() if v < MIN_CONTRAST]
    bad += ["signal/secondary dE %.1f (%s)" % (v, k) for k, v in m["de76_signal_secondary"].items() if v < MIN_CVD_DE]
    return bad


def _hex(pal, name):
    return pal[name]["hex"] if name in pal else name


def _check_refs(L):
    """Every cross-reference in look.json resolves: rig and HDRI in the kit, fonts bundled, material kinds measured."""
    rigs = json.load(open(os.path.join(ROOT, "blender", "kit", "rigs.json")))["rigs"]
    lib = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "blender", "kit", "hdri", "library.json")))["hdris"]}
    meas = json.load(open(os.path.join(ROOT, "blender", "kit", "measured.json")))["materials"]
    lt = L["light"]
    if lt["rig"] not in rigs:
        raise SystemExit("look: light.rig %r is not in blender/kit/rigs.json" % lt["rig"])
    if lt["hdri"] not in lib:
        raise SystemExit("look: light.hdri %r is not in blender/kit/hdri/library.json" % lt["hdri"])
    for k in ("latin", "cjk"):
        if not os.path.isfile(os.path.join(FONTS, L["type"][k]["file"])):
            raise SystemExit("look: type.%s.file %s is not in assets/fonts" % (k, L["type"][k]["file"]))
    for role, r in L["materials"].items():
        if isinstance(r, dict) and r["kind"] not in meas and r["kind"] != "brushed_steel":
            raise SystemExit("look: materials.%s kind %r is not measured (blender/kit/measured.json)" % (role, r["kind"]))
    return rigs[lt["rig"]], lib[lt["hdri"]]


# ------------------------------------------------------------------------------------------------------ look.css
def css(L):
    P, T, C = L["palette"], L["type"], L["caption"]
    sz, w = T["sizes_px_1080p"], T["weights"]
    ink, ground = _hex(P, C["ink"]), _hex(P, C["outline"])
    stack = '"%s", "%s", sans-serif' % (T["latin"]["family"], T["cjk"]["family"])
    o = C["outline_em"]
    # the outline: the ground's own colour round each glyph (eight offsets), invisible on clear ground
    shadow = ", ".join("%gem %gem 0 %s" % (round(o * dx, 3), round(o * dy, 3), ground)
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)))
    hx, hy = C["home"]["x"], C["home"]["y"]
    return f"""/* GENERATED by scripts/look.py from look.json ({L['id']} {L['version']}) — edit look.json, then:
   python3 scripts/look.py build {L['id']}. Fonts resolve at fonts/ beside this file (look.py install copies them). */
@font-face{{font-family:"{T['latin']['family']}";src:url("fonts/{T['latin']['file']}");font-weight:{T['latin']['weights']};font-display:block}}
@font-face{{font-family:"{T['cjk']['family']}";src:url("fonts/{T['cjk']['file']}");font-weight:{T['cjk']['weights']};font-display:block}}
:root{{
  --look-ground:{P['ground']['hex']};
  --look-ink:{P['ink']['hex']};
  --look-signal:{P['signal']['hex']};
  --look-secondary:{P['secondary']['hex']};
  --look-font:{stack};
  --look-caption-size:{sz['caption']}px;
  --look-readout-size:{sz['readout']}px;
  --look-readout-unit-size:{sz['readout_unit']}px;
  --look-label-size:{sz['label']}px;
}}
html,body{{margin:0;background:var(--look-ground);overflow:hidden}}
.look-type{{font-family:var(--look-font);color:var(--look-ink);font-variant-numeric:lining-nums proportional-nums;letter-spacing:0}}
/* the one caption home (give the element data-caption: the film's captions, read by film_deliver and not judged as labels), bottom centre ({hx}, {hy} of {C['home']['frame'][0]}x{C['home']['frame'][1]}): on the frame's own ground, no band */
.look-caption{{position:absolute;left:{hx}px;top:{hy}px;transform:translate(-50%,-50%);width:max-content;max-width:{C['max_width_px']}px;
  font-family:var(--look-font);font-size:var(--look-caption-size);font-weight:{w['caption']};line-height:{T['caption_line_height']};
  color:{ink};text-align:center;letter-spacing:0;font-variant-numeric:lining-nums proportional-nums;
  text-shadow:{shadow};white-space:pre-line;pointer-events:none}}
/* a value beside its 3D point (SciKit.readout): tabular lining figures so a changing value holds still */
.look-readout{{position:absolute;left:0;top:0;font-family:var(--look-font);color:var(--look-ink);white-space:nowrap;
  font-variant-numeric:lining-nums tabular-nums;letter-spacing:0;text-shadow:{shadow};pointer-events:none}}
.look-readout-label{{display:block;font-size:var(--look-label-size);font-weight:{w['label']};opacity:.78;line-height:1.25}}
.look-readout-value{{display:block;font-size:var(--look-readout-size);font-weight:{w['readout']};line-height:1.2}}
.look-label{{position:absolute;font-family:var(--look-font);font-size:var(--look-label-size);font-weight:{w['label']};color:{ink};
  font-variant-numeric:lining-nums tabular-nums;text-shadow:{shadow};pointer-events:none}}
"""


# ------------------------------------------------------------------------------------------------------- look.js
_JS = r"""// GENERATED by scripts/look.py from look.json (__ID__ __VERSION__) — edit look.json, then: python3 scripts/look.py build __ID__
// The Look's stage preset. Load after stage3d.js; window.Look:
//   const st = Stage3D.create({canvas, ...Look.create});            // AgX, the Look's passes and pixel ratio, its ground
//   await Look.applyLook(st, {subject, cam});                        // ground sweep + rig + HDRI + probe + grade, once
//   mesh.material = Look.material('instrument_metal');               // a measured material by role (Stage3D.measured)
//   const c = Look.camera('close', {metresPerUnit: 0.01});           // {fov, lens}: a real focal length and f-number
(function (root) {
  'use strict';
  const LOOK = __DATA__;
  const hex = (name) => (LOOK.palette[name] ? LOOK.palette[name].hex : name);
  const E = LOOK.engine.stage, G = LOOK.grade;
  const create = {toneMapping: E.toneMapping, passes: E.passes, pixelRatio: E.pixelRatio, background: hex(LOOK.ground.color)};

  // the sweep's profile [forward, up] in scene units for a subject of `size` (bounds diagonal): the floor from the lens
  // side to `back` behind the subject's centre, a quarter circle of `rise`, the wall (look_blender.sweep_profile: the same)
  function sweepProfile(size) {
    const S = LOOK.ground.sweep_sizes, [nf, nr, nw] = S.segments;
    const front = S.front * size, back = S.back * size, rise = S.rise * size, wall = S.wall * size, p = [];
    for (let i = 0; i <= nf; i++) p.push([-front + i * (front + back) / nf, 0]);
    for (let i = 1; i <= nr; i++) { const a = Math.PI / 2 * i / nr; p.push([back + rise * Math.sin(a), rise * (1 - Math.cos(a))]); }
    for (let i = 1; i <= nw; i++) p.push([back + rise, rise + i * wall / nw]);
    return p;
  }

  function sweep(T, centre, y0, fwd, size) {
    const hw = LOOK.ground.sweep_sizes.half_width * size, prof = sweepProfile(size), right = [-fwd[2], 0, fwd[0]];
    const pos = [], idx = [];
    for (const [f, u] of prof) for (const x of [-hw, hw])
      pos.push(centre[0] + fwd[0] * f + right[0] * x, y0 + u, centre[2] + fwd[2] * f + right[2] * x);
    for (let j = 0; j < prof.length - 1; j++) { const a = 2 * j; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }   // facing up / toward the lens
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
    const m = new T.MeshPhysicalMaterial({color: hex(LOOK.ground.color), roughness: LOOK.ground.roughness, metalness: 0});
    const mesh = new T.Mesh(g, m); mesh.name = 'look_ground'; mesh.receiveShadow = true;
    mesh.userData.ground = true;   // stage_contacts_qa: words may sit on the ground; bodies crossing it are still caught
    return mesh;
  }

  // the whole finish, once per film: subject (an Object3D, or its promise) is what the light is placed round and what
  // stands on the ground; cam the film's master camera position. Resolves to {ground, rig, size, box}.
  async function applyLook(st, o) {
    const T = st.THREE;
    if (!o || !o.cam) throw new Error('Look.applyLook: give {subject, cam} (cam: the film\'s master camera position)');
    if (st.renderer.toneMapping !== T.CustomToneMapping) throw new Error('Look.applyLook: create the stage with ...Look.create (AgX tone mapping)');
    const subject = await o.subject;
    if (!subject || !subject.isObject3D) throw new Error('Look.applyLook: subject is the Object3D the film is about');
    subject.updateMatrixWorld(true);
    subject.traverse((m) => { if (m.isMesh) m.castShadow = m.receiveShadow = true; });
    const box = new T.Box3().setFromObject(subject), c = box.getCenter(new T.Vector3()), size = box.min.distanceTo(box.max);
    const f = [c.x - o.cam[0], 0, c.z - o.cam[2]], fl = Math.hypot(f[0], f[2]);
    if (!(fl > 1e-9)) throw new Error('Look.applyLook: the master camera stands straight over the subject; give a camera with a horizontal view');
    const ground = sweep(T, [c.x, 0, c.z], box.min.y, [f[0] / fl, 0, f[2] / fl], size);
    st.scene.add(ground);
    st.scene.background = new T.Color(hex(LOOK.ground.color));
    st.renderer.toneMappingExposure = G.exposure;
    const rig = await st.rig(LOOK.light.rig, {min: box.min.toArray(), max: box.max.toArray()},
      {cam: o.cam, room: ground, hdri: LOOK.light.hdri, key_azimuth: LOOK.light.key_azimuth, url: o.hdriUrl});
    if (G.lift !== 0 || G.gamma !== 1 || G.gain !== 1 || G.saturation !== 1)
      st.finish({grade: {lift: G.lift, gamma: G.gamma, gain: G.gain, saturation: G.saturation}});
    return {ground, rig, size, box};
  }

  // a measured material by role (look.json materials): Stage3D.measured(kind, the role's overrides + over)
  function material(role, over) {
    const r = LOOK.materials[role];
    if (!r || typeof r !== 'object' || !r.kind) throw new Error('Look.material: no role ' + JSON.stringify(role) + ' (' + Object.keys(LOOK.materials).filter((k) => typeof LOOK.materials[k] === 'object').join(', ') + ')');
    const o = {};
    for (const k of ['color', 'roughness', 'transmission']) if (k in r) o[k] = k === 'color' ? hex(r[k]) : r[k];
    const m = root.Stage3D.measured(r.kind, Object.assign(o, over || {}));
    m.name = role;
    return m;
  }

  // a framing's lens: vertical fov (degrees) from the focal length on the Look's sensor, and the aperture radius in
  // scene units (focal length / 2N at the scene's real scale) for st.render({lens, focus})
  function camera(framing, o) {
    const F = LOOK.lens.framings[framing];
    if (!F) throw new Error('Look.camera: framing is one of ' + Object.keys(LOOK.lens.framings).join(', '));
    if (!(o && o.metresPerUnit > 0)) throw new Error('Look.camera: give {metresPerUnit} (the scene\'s scale)');
    return {fov: 2 * Math.atan(LOOK.lens.sensor_mm[1] / 2 / F.mm) * 180 / Math.PI, lens: F.mm / 1000 / (2 * F.f) / o.metresPerUnit};
  }

  const api = {id: LOOK.id, version: LOOK.version, data: LOOK, create, hex, sweepProfile, applyLook, material, camera};
  if (typeof module === 'object' && module.exports) module.exports = api; else root.Look = api;
})(typeof self !== 'undefined' ? self : this);
"""


def js(L):
    return (_JS.replace("__ID__", L["id"]).replace("__VERSION__", L["version"])
            .replace("__DATA__", json.dumps(L, ensure_ascii=False, sort_keys=True)))


# ----------------------------------------------------------------------------------------------- look_blender.py
_PY = r'''"""GENERATED by scripts/look.py from look.json (__ID__ __VERSION__) — edit look.json, then: python3 scripts/look.py build __ID__

The Look's Blender preset, so a Cycles hero clip matches the page (look.js): the same ground sweep, light rig, HDRI,
view transform and measured materials by role.

    import sys; sys.path.insert(0, "<skill>/assets/looks/__ID__"); import look_blender as look
    look.apply_look(objs, cam)                      # once: sweep + rig + world + AgX view
    ob.data.materials.append(look.material("instrument_metal"))
    look.lens(cam, "close")                         # the framing's focal length on the Look's sensor
"""
import json
import math

LOOK = json.loads(r"""__DATA__""")


def hexc(name):
    return LOOK["palette"][name]["hex"] if name in LOOK["palette"] else name


def sweep_profile(size):
    """[forward, up] in scene units for a subject of `size` (bounds diagonal); look.js sweepProfile: the same."""
    S = LOOK["ground"]["sweep_sizes"]
    nf, nr, nw = S["segments"]
    front, back, rise, wall = (S[k] * size for k in ("front", "back", "rise", "wall"))
    p = [(-front + i * (front + back) / nf, 0.0) for i in range(nf + 1)]
    p += [(back + rise * math.sin(math.pi / 2 * i / nr), rise * (1 - math.cos(math.pi / 2 * i / nr))) for i in range(1, nr + 1)]
    p += [(back + rise, rise + i * wall / nw) for i in range(1, nw + 1)]
    return p


def material(role, **over):
    """kit materials.measured(kind) with the role's overrides (look.json materials) and `over`."""
    from blender.kit import materials
    r = LOOK["materials"].get(role)
    if not isinstance(r, dict):
        raise ValueError("look.material: no role %r" % role)
    o = {k: (hexc(r[k]) if k == "color" else r[k]) for k in ("color", "roughness", "transmission") if k in r}
    o.update(over)
    return materials.measured(r["kind"], name=role, **o)


def lens(cam, framing):
    F = LOOK["lens"]["framings"][framing]
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = LOOK["lens"]["sensor_mm"][0]
    cam.data.lens = F["mm"]
    return F


def apply_look(objs, cam):
    """The sweep at the subject's lowest point facing the camera, the rig placed from it, the world and the view."""
    import bpy
    from mathutils import Vector
    from blender.kit import studio
    objs = [o for o in objs if o.type == "MESH"]
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    size, c = (hi - lo).length, (lo + hi) / 2
    f = Vector((c.x - cam.location.x, c.y - cam.location.y, 0.0))
    if f.length < 1e-9:
        raise ValueError("look.apply_look: the camera stands straight over the subject")
    f.normalize()
    right = Vector((f.y, -f.x, 0.0))
    hw = LOOK["ground"]["sweep_sizes"]["half_width"] * size
    verts, faces = [], []
    prof = sweep_profile(size)
    for fw, up in prof:
        for x in (-hw, hw):
            verts.append((c.x + f.x * fw + right.x * x, c.y + f.y * fw + right.y * x, lo.z + up))
    for j in range(len(prof) - 1):
        a = 2 * j
        faces.append((a, a + 1, a + 3, a + 2))
    me = bpy.data.meshes.new("look_ground")
    me.from_pydata(verts, [], faces)
    me.update()
    for poly in me.polygons:
        poly.use_smooth = True
    ob = bpy.data.objects.new("look_ground", me)
    bpy.context.scene.collection.objects.link(ob)
    m = bpy.data.materials.new("look_ground")
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    h = hexc(LOOK["ground"]["color"]).lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    p.inputs["Base Color"].default_value = (*[v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in srgb], 1)
    p.inputs["Roughness"].default_value = LOOK["ground"]["roughness"]
    me.materials.append(m)
    lights = studio.rig(LOOK["light"]["rig"], objs, cam, hdri=LOOK["light"]["hdri"], key_azimuth=LOOK["light"]["key_azimuth"])
    sc = bpy.context.scene
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = LOOK["grade"]["look"]
    sc.view_settings.exposure = math.log2(LOOK["grade"]["exposure"])
    return {"ground": ob, "lights": lights, "size": size}
'''


def blender_py(L):
    return (_PY.replace("__ID__", L["id"]).replace("__VERSION__", L["version"])
            .replace("__DATA__", json.dumps(L, ensure_ascii=False, sort_keys=True, indent=1)))


# ------------------------------------------------------------------------------------------------------- commands
def _paths(look_id):
    d = os.path.join(LOOKS, look_id)
    if not os.path.isfile(os.path.join(d, "look.json")):
        raise SystemExit("look: no assets/looks/%s/look.json" % look_id)
    return d


def outputs(L):
    if L["grade"]["tone_mapping"] != L["engine"]["stage"]["toneMapping"]:
        raise SystemExit("look: grade.tone_mapping and engine.stage.toneMapping disagree")
    return {"look.css": css(L), "look.js": js(L), "look_blender.py": blender_py(L)}


def build(look_id, write=True):
    d = _paths(look_id)
    src = os.path.join(d, "look.json")
    L = json.load(open(src, encoding="utf-8"))
    rig, _ = _check_refs(L)
    if L["light"]["hdri"] != rig["hdri"] or L["light"]["key_azimuth"] != rig["key_azimuth"]:
        print("look: note — light differs from rig %s's own HDRI/key (%s, %s): passed as overrides"
              % (L["light"]["rig"], rig["hdri"], rig["key_azimuth"]))
    m = measure(L["palette"])
    bad = _refuse(m)
    if bad:
        raise SystemExit("look: palette refused: " + "; ".join(bad))
    stale = []
    if L["palette"].get("measured") != m:
        stale.append("look.json palette.measured")
        L["palette"]["measured"] = m
        if write:
            with open(src, "w", encoding="utf-8") as fh:
                json.dump(L, fh, ensure_ascii=False, indent=1)
                fh.write("\n")
    for name, text in outputs(L).items():
        p = os.path.join(d, name)
        if not os.path.isfile(p) or open(p, encoding="utf-8").read() != text:
            stale.append(name)
            if write:
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(text)
    return stale, m


def install(look_id, film_dir):
    d = _paths(look_id)
    stale, _ = build(look_id, write=False)
    if stale:
        raise SystemExit("look: %s out of date (run: python3 scripts/look.py build %s)" % (", ".join(stale), look_id))
    L = json.load(open(os.path.join(d, "look.json"), encoding="utf-8"))
    out = os.path.join(film_dir, "look")
    os.makedirs(os.path.join(out, "fonts"), exist_ok=True)
    for name in ("look.css", "look.js", "sci.js"):
        shutil.copy(os.path.join(d, name), out)
    for k in ("latin", "cjk"):
        shutil.copy(os.path.join(FONTS, L["type"][k]["file"]), os.path.join(out, "fonts"))
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), film_dir)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "hdri.py"), "get", L["light"]["hdri"], film_dir],
                   check=True, stdout=subprocess.DEVNULL)
    print("look: %s %s installed in %s (look/, stage3d.js, assets/polyhaven/%s/)" % (look_id, L["version"], film_dir, L["light"]["hdri"]))


def main(argv):
    if len(argv) < 2 or argv[0] not in ("build", "check", "install") or (argv[0] == "install" and len(argv) != 3):
        print(_USAGE, file=sys.stderr)
        return 2
    if argv[0] == "install":
        install(argv[1], argv[2])
        return 0
    stale, m = build(argv[1], write=argv[0] == "build")
    if argv[0] == "check":
        if stale:
            print("look: out of date: " + ", ".join(stale))
            return 1
        print("look: %s up to date" % argv[1])
        return 0
    print("look: %s built (%s); contrast on ground %s; signal/secondary dE76 %s" % (
        argv[1], ", ".join(stale) or "no change", m["wcag_on_ground"], m["de76_signal_secondary"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
