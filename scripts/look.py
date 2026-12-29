#!/usr/bin/env python3
"""look — a Look's generated files and its hand-off into a film (assets/looks/README.md).

    python3 scripts/look.py list                    # every Look: purpose, best_for / avoid_when, presets, reference frames
    python3 scripts/look.py build <id>              # assets/looks/<id>/look.json -> look.css, look.js, look_blender.py
    python3 scripts/look.py check <id>              # exit 1 if a generated file or palette.measured is out of date
    python3 scripts/look.py install <id> <film_dir> [--preset a,b]   # copy the Look, its fonts, stage3d.js and HDRI into the film

look.json is the single source; nothing in the three generated files is written by hand (the page logic and the
Blender logic are templates here, the values come from look.json). `build` also MEASURES the palette — WCAG 2.x
contrast of ink, signal and secondary on the ground, and CIE76 dE between signal and secondary (and each against the
ground) under protan, deutan and tritan vision (Machado, Oliveira & Fernandes 2009, severity 1, on linear RGB) — into
look.json's palette.measured, and refuses a palette under 4.5:1 or a signal/secondary pair under dE 20 in any of them.
A Look may have no signal/secondary (a Look whose palette is neutrals only: the film brings its own signal colour);
then only the contrast of its colours on the ground is measured. `presets` in look.json are named partial look.jsons
merged over the base (a dict merges key by key, anything else replaces): build checks and measures each one (its
palette.measured written inside the preset), and `install --preset low_key,vertical` merges them in that order and
writes the merged look.css, look.js and look_blender.py into the film (one finish per film, chosen at install).
`install` puts everything a film page loads under <film_dir>/look/ (look.css finds its fonts at look/fonts/; the
Look's hand-written components, every .js in its folder but look.js, beside it) and the rig's HDRI where st.rig looks
for it (<film_dir>/assets/polyhaven/<hdri>/, via hdri.py get).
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
_USAGE = "usage: look.py list | build <id> | check <id> | install <id> <film_dir> [--preset a,b]"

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
    """The palette's measured block (rounded as written to look.json): every colour's contrast on the ground; the
    signal/secondary separation only for a palette that has them."""
    g = pal["ground"]["hex"]
    out = {"wcag_on_ground": {k: round(contrast(v["hex"], g), 2) for k, v in pal.items()
                              if k != "ground" and isinstance(v, dict) and "hex" in v}}
    if "signal" in pal and "secondary" in pal:
        s, s2 = pal["signal"]["hex"], pal["secondary"]["hex"]
        out["de76_signal_secondary"] = {"normal": round(_de(lin(s), lin(s2)), 1)}
        out["de76_signal_ground"] = {"normal": round(_de(lin(s), lin(g)), 1)}
        for name, m in MACHADO.items():
            out["de76_signal_secondary"][name] = round(_de(_sim(m, lin(s)), _sim(m, lin(s2))), 1)
            out["de76_signal_ground"][name] = round(_de(_sim(m, lin(s)), _sim(m, lin(g))), 1)
    out["method"] = ("WCAG 2.x relative-luminance contrast; CIE76 dE in L*a*b* (D65) after Machado, Oliveira & "
                     "Fernandes 2009 (severity 1) on linear RGB; written by scripts/look.py build"
                     if "de76_signal_secondary" in out else "WCAG 2.x relative-luminance contrast; written by scripts/look.py build")
    return out


def _refuse(m):
    bad = ["%s %.2f:1 on the ground" % (k, v) for k, v in m["wcag_on_ground"].items() if v < MIN_CONTRAST]
    bad += ["signal/secondary dE %.1f (%s)" % (v, k) for k, v in m.get("de76_signal_secondary", {}).items() if v < MIN_CVD_DE]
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
    for kind, a in L.get("assets", {}).items():
        for f in a.get("files", []) + ([a["licence"]] if isinstance(a.get("licence"), str) else a.get("licence", [])):
            if f.startswith("assets/") and not os.path.isfile(os.path.join(ROOT, f)):
                raise SystemExit("look: assets.%s file %s is not in the skill" % (kind, f))
    d = os.path.join(LOOKS, L["id"])
    for f in [r["file"] for r in L.get("reference_frames", {}).get("frames", [])] + [L.get("preview", {}).get("sheet")]:
        if f and not os.path.isfile(os.path.join(d, f)):
            raise SystemExit("look: reference frame %s is not in assets/looks/%s" % (f, L["id"]))
    for fmt in ("16:9", "9:16"):
        if fmt not in L.get("formats", {}):
            raise SystemExit("look: formats has no %s rule (type size, caption home)" % fmt)
    if L["formats"]["16:9"]["caption"]["home"] != [L["caption"]["home"]["x"], L["caption"]["home"]["y"]]:
        raise SystemExit("look: formats['16:9'].caption.home and caption.home disagree")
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
    marks = "".join("  --look-%s:%s;\n" % (k, P[k]["hex"]) for k in ("signal", "secondary") if k in P)
    return f"""/* GENERATED by scripts/look.py from look.json ({L['id']} {L['version']}) — edit look.json, then:
   python3 scripts/look.py build {L['id']}. Fonts resolve at fonts/ beside this file (look.py install copies them). */
@font-face{{font-family:"{T['latin']['family']}";src:url("fonts/{T['latin']['file']}");font-weight:{T['latin']['weights']};font-display:block}}
@font-face{{font-family:"{T['cjk']['family']}";src:url("fonts/{T['cjk']['file']}");font-weight:{T['cjk']['weights']};font-display:block}}
:root{{
  --look-ground:{P['ground']['hex']};
  --look-ink:{P['ink']['hex']};
{marks}  --look-font:{stack};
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
{_portrait(L)}"""


def _portrait(L):
    """formats['9:16']: the caption home, its size and width, readouts and labels on an upright page"""
    F = L["formats"]["9:16"]
    (x, y), c = F["caption"]["home"], F["caption"]
    return (f"/* 9:16 ({F['frame'][0]}x{F['frame'][1]}): the caption above the platform's description band and clear of its "
            f"button column (look.json formats) */\n"
            f"@media (max-aspect-ratio:1/1){{\n"
            f"  :root{{--look-caption-size:{c['size_px']}px;--look-readout-size:{F['readout_px']}px;--look-label-size:{F['label_px']}px}}\n"
            f"  .look-caption{{left:{x}px;top:{y}px;max-width:{c['max_width_px']}px}}\n}}\n")


# ------------------------------------------------------------------------------------------------------- look.js
_JS = r"""// GENERATED by scripts/look.py from look.json (__ID__ __VERSION__) — edit look.json, then: python3 scripts/look.py build __ID__
// The Look's stage preset. Load after stage3d.js; window.Look:
//   const st = Stage3D.create({canvas, ...Look.create});            // AgX, the Look's passes and pixel ratio, its ground
//   await Look.applyLook(st, {subject, cam});                        // ground cyclorama + rig + HDRI + probe + grade, once
//   mesh.material = Look.material('instrument_metal');               // a measured material by role (Stage3D.measured)
//   const c = Look.camera('close', {metresPerUnit: 0.01});           // {fov, lens}: a real focal length and f-number
//                                                                    // ({format: '9:16'}: the same lens turned upright)
(function (root) {
  'use strict';
  const LOOK = __DATA__;
  const hex = (name) => (LOOK.palette[name] ? LOOK.palette[name].hex : name);
  const E = LOOK.engine.stage, G = LOOK.grade;
  const create = {toneMapping: E.toneMapping, passes: E.passes, pixelRatio: E.pixelRatio, dither: E.dither || 0, background: hex(LOOK.ground.color)};
  // the rig key's irradiance at the subject (blender/kit/rigs.json strength x key irr), the unit of ground.wash
  const KEY_IRR = __KEY_IRR__;

  // the cyclorama's profile [r, up, n_r, n_up] in scene units for a subject of `size` (bounds diagonal), turned about
  // the vertical through the subject's centre: the floor disc to `floor`, a quarter-circle cove of radius `cove`, a dome
  // (a quarter ellipse floor + cove across, `dome` high) closing over it; [n_r, n_up] the inward normal, continuous
  // across every seam (look_blender.cyc_profile: the same)
  function cycProfile(size) {
    const S = LOOK.ground.cyc_sizes, [nc, nd] = S.segments, R0 = S.floor * size, Rc = S.cove * size, Rd = R0 + Rc, Hd = S.dome * size;
    const p = [[0, 0, 0, 1], [R0, 0, 0, 1]];
    for (let i = 1; i <= nc; i++) { const a = Math.PI / 2 * i / nc; p.push([R0 + Rc * Math.sin(a), Rc - Rc * Math.cos(a), -Math.sin(a), Math.cos(a)]); }
    for (let i = 1; i <= nd; i++) {
      const b = Math.PI / 2 * i / nd, nr = -Math.cos(b) / Rd, nu = -Math.sin(b) / Hd, l = Math.hypot(nr, nu);
      p.push([Rd * Math.cos(b), Rc + Hd * Math.sin(b), nr / l, nu / l]);
    }
    return p;
  }

  // inside the shell, over its floor disc: a camera anywhere else would see the shell from outside or past its edge
  function insideGround(ground, pos) {
    const {centre: c, size} = ground.userData.cyc, S = LOOK.ground.cyc_sizes, R0 = S.floor * size, Rc = S.cove * size, Rd = R0 + Rc;
    const r = Math.hypot(pos[0] - c[0], pos[2] - c[2]), h = pos[1] - c[1];
    return r <= R0 && h > 0 && h < Rc + S.dome * size * Math.sqrt(1 - (r / Rd) ** 2) - 0.05 * size;
  }

  function cyclorama(T, centre, size, box) {
    const pool = LOOK.ground.pool, wash = LOOK.ground.wash, gain = LOOK.ground.pool_gain;
    if (!(pool && pool[0] >= 0 && pool[1] > pool[0])) throw new Error('Look: ground.pool is [inner, outer] subject sizes, outer > inner');
    const prof = cycProfile(size), n = LOOK.ground.cyc_sizes.segments[2], pos = [], nor = [], idx = [];
    for (const [r, u, nr, nu] of prof) for (let i = 0; i <= n; i++) {
      const a = 2 * Math.PI * i / n, ca = Math.cos(a), sa = Math.sin(a);
      pos.push(centre[0] + r * ca, centre[1] + u, centre[2] + r * sa); nor.push(nr * ca, nu, nr * sa);
    }
    for (let j = 0; j < prof.length - 1; j++) for (let i = 0; i < n; i++) {
      const A = j * (n + 1) + i, B = A + 1, C = A + n + 1, D = C + 1;
      idx.push(A, B, C, B, D, C);   // facing in (up on the floor): the camera is inside
    }
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(nor, 3)); g.setIndex(idx);
    // opaque, drawn first and pushed back in depth by a hair (not in space): a face resting on the floor wins the depth
    // test, and transparent or instanced subjects, drawn after every opaque thing, always land over the floor
    const m = new T.MeshPhysicalMaterial({color: hex(LOOK.ground.albedo), roughness: LOOK.ground.roughness, metalness: 0,
      specularIntensity: LOOK.ground.specular, transparent: false, depthWrite: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1});
    // no specular at all (ground.specular 0, a flocked backdrop): the stage's soft-box specular (LTC) keeps a Fresnel
    // edge of 1 whatever the material's specular, so the ground compiles without the rect lights (specular-only there)
    // the floor's light a POOL (ground.pool): its diffuse light, direct and environment, weighted by a smoothstep w from
    // 1 within pool[0] subject sizes of the subject's bounds to 0 past pool[1] (a pool that hugs the subject's own
    // footprint, a long row of parts or one round thing alike) and scaled by ground.pool_gain; the shell's
    // wash (ground.wash: an even, unshadowed light, as emission albedo x E / pi) weighted by 1 - w: inside the pool the
    // floor has only its own, shadowed light (an unshadowed wash there filled the contact shadows), past it only the wash
    const B0 = box.min.clone(), B1 = box.max.clone(), P = new T.Vector2(pool[0] * size, pool[1] * size);
    m.emissive.copy(m.color).multiplyScalar(wash * KEY_IRR / Math.PI);
    m.onBeforeCompile = (sh) => {
      const need = ['#include <lights_fragment_begin>', '#include <lights_fragment_end>'];
      if (!need.every((k) => sh.fragmentShader.includes(k)) || !sh.vertexShader.includes('#include <project_vertex>')) throw new Error('Look: three\'s physical shader changed; re-check the ground\'s no-specular and pool patches');
      sh.uniforms.lookBox0 = {value: B0}; sh.uniforms.lookBox1 = {value: B1}; sh.uniforms.lookPool = {value: P}; sh.uniforms.lookGain = {value: gain};
      sh.vertexShader = 'varying vec3 vLookW;\n' + sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\n\tvLookW = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;');
      sh.fragmentShader = 'uniform vec3 lookBox0, lookBox1;\nuniform vec2 lookPool;\nuniform float lookGain;\nvarying vec3 vLookW;\n' + sh.fragmentShader
        .replace('#include <lights_fragment_begin>', '#undef RE_Direct_RectArea\n#include <lights_fragment_begin>')
        .replace('#include <lights_fragment_end>', '#include <lights_fragment_end>\n\t{ float lookW = 1.0 - smoothstep( lookPool.x, lookPool.y, length( max( max( lookBox0 - vLookW, vLookW - lookBox1 ), 0.0 ) ) );\n'
          + '\t  reflectedLight.directDiffuse *= lookW * lookGain; reflectedLight.indirectDiffuse *= lookW * lookGain; totalEmissiveRadiance *= 1.0 - lookW; }');
    };
    const mesh = new T.Mesh(g, m); mesh.name = 'look_ground'; mesh.receiveShadow = true; mesh.renderOrder = -1;
    mesh.userData.ground = true;   // stage_contacts_qa: words may sit on the ground; bodies crossing it are still caught
    mesh.userData.cyc = {centre, size};
    return mesh;
  }

  // REFLECTION CARDS (light.cards): soft white cards round the subject that only reflections see (Stage3D probe
  // `reflect`): placed once from the master camera — az degrees round the subject from the camera's side (+ to its
  // right), el above the horizon, dist and size in subject sizes — each facing the subject's centre, its radiance
  // falling smoothly to 0 over cards_edge of each side
  let cardTex = null;
  function cardTexture(T) {
    if (cardTex) return cardTex;
    const N = 64, e = LOOK.light.cards_edge, d = new Uint8Array(N * N * 4), ss = (x) => { const t = Math.min(1, Math.max(0, x)); return t * t * (3 - 2 * t); };
    for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
      const u = (i + 0.5) / N, v = (j + 0.5) / N, w = ss(u / e) * ss((1 - u) / e) * ss(v / e) * ss((1 - v) / e), k = 4 * (j * N + i);
      d[k] = d[k + 1] = d[k + 2] = Math.round(255 * w); d[k + 3] = 255;
    }
    cardTex = new T.DataTexture(d, N, N, T.RGBAFormat); cardTex.colorSpace = T.NoColorSpace;
    cardTex.magFilter = cardTex.minFilter = T.LinearFilter; cardTex.needsUpdate = true;
    return cardTex;
  }
  // A FLOOR card ({floor: true, az, az_width, el: [lowest, highest]}, degrees) lies flat on the ground, an annular
  // sector round the subject's floor centre spanning those elevations below the probe's centre: what an upright metal
  // part, seen from above, mirrors (a white card on the table in front of it, out of shot). Its radiance falls off
  // smoothly over cards_edge of its angular and radial extent (vertex colours).
  function floorCard(T, k, c, floorY, size, f) {
    const hc = c.y - floorY, e = LOOK.light.cards_edge, n = 48, m = 12, rad = Math.PI / 180;
    if (!(hc > 0 && k.el[0] < k.el[1] && k.el[1] < 0)) throw new Error('Look: floor card ' + k.name + ' needs el [lowest, highest] below 0 and a subject above its floor');
    const r0 = hc / Math.tan(-k.el[0] * rad), r1 = hc / Math.tan(-k.el[1] * rad), phi = Math.atan2(f.z, f.x) - k.az * rad, w = k.az_width * rad;
    const ss = (x) => { const t = Math.min(1, Math.max(0, x)); return t * t * (3 - 2 * t); };
    const pos = [], col = [], idx = [], y = floorY + 1e-3 * size;
    for (let j = 0; j <= m; j++) for (let i = 0; i <= n; i++) {
      const u = i / n, v = j / m, a = phi - w / 2 + w * u, r = r0 + (r1 - r0) * v, g = k.radiance * ss(u / e) * ss((1 - u) / e) * ss(v / e) * ss((1 - v) / e);
      pos.push(c.x + r * Math.cos(a), y, c.z + r * Math.sin(a)); col.push(g, g, g);
      if (i < n && j < m) { const A = j * (n + 1) + i; idx.push(A, A + n + 1, A + 1, A + 1, A + n + 1, A + n + 2); }
    }
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new T.Float32BufferAttribute(col, 3)); g.setIndex(idx);
    const mesh = new T.Mesh(g, new T.MeshBasicMaterial({vertexColors: true, side: T.DoubleSide, toneMapped: false, fog: false}));
    mesh.name = 'look_card_' + k.name; mesh.userData.lookCard = true;
    return mesh;
  }
  function cards(T, centre, size, cam, floorY) {
    const f = new T.Vector3(cam[0] - centre[0], 0, cam[2] - centre[2]).normalize(), up = new T.Vector3(0, 1, 0);
    const right = new T.Vector3().crossVectors(f.clone().negate(), up).normalize(), c = new T.Vector3(...centre), out = [];
    for (const k of LOOK.light.cards || []) {
      if (k.floor) { out.push(floorCard(T, k, c, floorY, size, f)); continue; }
      const az = k.az * Math.PI / 180, el = k.el * Math.PI / 180;
      const d = f.clone().multiplyScalar(Math.cos(az)).addScaledVector(right, Math.sin(az)).multiplyScalar(Math.cos(el)).addScaledVector(up, Math.sin(el));
      const m = new T.MeshBasicMaterial({map: cardTexture(T), side: T.DoubleSide, toneMapped: false, fog: false});
      m.color.setRGB(k.radiance, k.radiance, k.radiance, T.LinearSRGBColorSpace);
      const mesh = new T.Mesh(new T.PlaneGeometry(k.size[0] * size, k.size[1] * size), m);
      mesh.position.copy(c).addScaledVector(d, k.dist * size);
      // its height side upright as seen from the subject (square to the aim), its face toward the subject
      const aim = c.clone().sub(mesh.position).normalize(), h = up.clone().addScaledVector(aim, -up.dot(aim));
      mesh.up.copy(h.lengthSq() > 1e-6 ? h.normalize() : f.clone().negate()); mesh.lookAt(c);
      mesh.name = 'look_card_' + k.name; mesh.userData.lookCard = true;
      out.push(mesh);
    }
    return out;
  }

  // the subject's world bounds from its VERTICES: a rotated part's real extent (not its rotated box, which put the floor
  // under a gap), every instance of an InstancedMesh by its own matrix now (not a box cached before the instances moved).
  // What three cannot bound (instanced attributes, a shader that moves vertices) is refused: give applyLook {bounds}.
  function bounds(T, subject) {
    const box = new T.Box3(), v = new T.Vector3(), M = new T.Matrix4();
    subject.updateMatrixWorld(true);
    subject.traverse((o) => {
      if (!o.geometry || !(o.isMesh || o.isLine || o.isPoints)) return;
      const P = o.geometry.getAttribute('position'), name = o.name || o.type;
      if (o.geometry.isInstancedBufferGeometry && !o.isInstancedMesh) throw new Error('Look.applyLook: ' + name + ' is placed by instanced attributes, which three cannot bound; give applyLook {bounds: {min, max}}');
      if (o.isSkinnedMesh || o.morphTargetInfluences && o.morphTargetInfluences.some((w) => w)) { box.union(new T.Box3().setFromObject(o)); return; }
      if (!P) return;
      if (o.isInstancedMesh) {
        for (let k = 0; k < o.count; k++) {
          o.getMatrixAt(k, M); M.premultiply(o.matrixWorld);
          for (let i = 0; i < P.count; i++) box.expandByPoint(v.fromBufferAttribute(P, i).applyMatrix4(M));
        }
      } else for (let i = 0; i < P.count; i++) box.expandByPoint(v.fromBufferAttribute(P, i).applyMatrix4(o.matrixWorld));
    });
    if (box.isEmpty()) throw new Error('Look.applyLook: the subject has no geometry to stand on the ground');
    return box;
  }

  // the whole finish, once per film: subject (an Object3D, or its promise) is what the light is placed round and what
  // stands on the ground; cam the film's master camera position; bounds {min, max} only for a subject three cannot
  // bound (instanced attributes, vertex shaders). Resolves to {ground, rig, size, box}. From then on st.render refuses a
  // camera outside the cyclorama (it would see the shell's outside or past its edge).
  async function applyLook(st, o) {
    const T = st.THREE;
    if (!o || !o.cam) throw new Error('Look.applyLook: give {subject, cam} (cam: the film\'s master camera position)');
    if (st.renderer.toneMapping !== T.CustomToneMapping) throw new Error('Look.applyLook: create the stage with ...Look.create (AgX tone mapping)');
    const subject = await o.subject;
    if (!subject || !subject.isObject3D) throw new Error('Look.applyLook: subject is the Object3D the film is about');
    const box = o.bounds ? new T.Box3(new T.Vector3(...o.bounds.min), new T.Vector3(...o.bounds.max)) : bounds(T, subject);
    subject.traverse((m) => { if (m.isMesh) m.castShadow = m.receiveShadow = true; });
    const c = box.getCenter(new T.Vector3()), size = box.min.distanceTo(box.max);
    if (!(Math.hypot(c.x - o.cam[0], c.z - o.cam[2]) > 1e-9)) throw new Error('Look.applyLook: the master camera stands straight over the subject; give a camera with a horizontal view');
    const ground = cyclorama(T, [c.x, box.min.y, c.z], size, box), S = LOOK.ground.cyc_sizes, reach = (S.floor + S.cove + S.dome) * size;
    if (!insideGround(ground, o.cam)) throw new Error('Look.applyLook: the master camera stands outside the cyclorama (' + (S.floor * size).toFixed(2) + ' units round the subject, above the floor)');
    st.scene.add(ground);
    st.scene.background = new T.Color(hex(LOOK.ground.color));
    st.camera.far = Math.max(st.camera.far, 2.5 * reach); st.camera.updateProjectionMatrix();
    const render = st.render;
    st.render = function (cam) {
      const p = cam && cam.pos ? cam.pos : st.camera.position.toArray();
      if (!insideGround(ground, p)) throw new Error('Look: camera at [' + p.map((x) => +x.toFixed(3)) + '] is outside the cyclorama (' + (S.floor * size).toFixed(2) + ' units round the subject, above the floor)');
      return render.call(this, cam);
    };
    st.renderer.toneMappingExposure = G.exposure;
    const before = new Set(); st.scene.traverse((x) => { if (x.isSpotLight) before.add(x); });
    const reflect = cards(T, [c.x, c.y, c.z], size, o.cam, box.min.y);
    for (const k of reflect) { st.scene.add(k); if (!k.geometry.attributes.color && !insideGround(ground, k.position.toArray())) throw new Error('Look: card ' + k.name + ' stands outside the cyclorama (light.cards dist)'); }
    const rig = await st.rig(LOOK.light.rig, {min: box.min.toArray(), max: box.max.toArray()},
      {cam: o.cam, room: ground, reflect, hdri: LOOK.light.hdri, key_azimuth: LOOK.light.key_azimuth, url: o.hdriUrl});
    // barn doors (light.flag): each of the rig's soft boxes lights the subject's sphere fully and fades out past it
    const sph = box.getBoundingSphere(new T.Sphere());
    st.scene.traverse((x) => {
      if (!x.isSpotLight || before.has(x) || !x.userData.stageArea) return;
      const th = Math.asin(Math.min(1, sph.radius / x.position.distanceTo(sph.center))), a = Math.min(x.angle, LOOK.light.flag * th);
      x.angle = a; x.penumbra = Math.max(0, 1 - th / a);
    });
    if (G.lift !== 0 || G.gamma !== 1 || G.gain !== 1 || G.saturation !== 1)
      st.finish({grade: {lift: G.lift, gamma: G.gamma, gain: G.gain, saturation: G.saturation}});
    return {ground, rig, size, box, cards: reflect};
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
    const fm = LOOK.formats[o.format || '16:9'];
    if (!fm) throw new Error('Look.camera: format is one of ' + Object.keys(LOOK.formats).join(', '));
    return {fov: 2 * Math.atan(fm.sensor_mm[1] / 2 / F.mm) * 180 / Math.PI, lens: F.mm / 1000 / (2 * F.f) / o.metresPerUnit};
  }

  const api = {id: LOOK.id, version: LOOK.version, data: LOOK, create, hex, cycProfile, insideGround, bounds, applyLook, material, camera, KEY_IRR};
  if (typeof module === 'object' && module.exports) module.exports = api; else root.Look = api;
})(typeof self !== 'undefined' ? self : this);
"""


def key_irr(L):
    """the rig key's irradiance at the subject (rigs.json strength x the key light's irr): ground.wash's unit"""
    rig = json.load(open(os.path.join(ROOT, "blender", "kit", "rigs.json")))["rigs"][L["light"]["rig"]]
    key = [x for x in rig["lights"] if x["name"] == "key"]
    if len(key) != 1:
        raise SystemExit("look: rig %s has no one light named key (ground.wash is a share of its irradiance)" % L["light"]["rig"])
    return rig["strength"] * key[0]["irr"]


def js(L):
    return (_JS.replace("__ID__", L["id"]).replace("__VERSION__", L["version"]).replace("__KEY_IRR__", repr(key_irr(L)))
            .replace("__DATA__", json.dumps(L, ensure_ascii=False, sort_keys=True)))


# ----------------------------------------------------------------------------------------------- look_blender.py
_PY = r'''"""GENERATED by scripts/look.py from look.json (__ID__ __VERSION__) — edit look.json, then: python3 scripts/look.py build __ID__

The Look's Blender preset, so a Cycles hero clip matches the page (look.js): the same ground cyclorama, light rig, HDRI,
view transform and measured materials by role.

    import sys; sys.path.insert(0, "<skill>/assets/looks/__ID__"); import look_blender as look
    look.apply_look(objs, cam)                      # once: cyclorama + rig + world + AgX view
    ob.data.materials.append(look.material("instrument_metal"))
    look.lens(cam, "close")                         # the framing's focal length on the Look's sensor
"""
import json
import math

LOOK = json.loads(r"""__DATA__""")
KEY_IRR = __KEY_IRR__   # the rig key's irradiance at the subject (rigs.json strength x key irr): ground.wash's unit


def hexc(name):
    return LOOK["palette"][name]["hex"] if name in LOOK["palette"] else name


def cyc_profile(size):
    """[(r, up, n_r, n_up)] in scene units for a subject of `size` (bounds diagonal); look.js cycProfile: the same."""
    S = LOOK["ground"]["cyc_sizes"]
    nc, nd = S["segments"][:2]
    R0, Rc, Hd = S["floor"] * size, S["cove"] * size, S["dome"] * size
    Rd = R0 + Rc
    p = [(0.0, 0.0, 0.0, 1.0), (R0, 0.0, 0.0, 1.0)]
    for i in range(1, nc + 1):
        a = math.pi / 2 * i / nc
        p.append((R0 + Rc * math.sin(a), Rc - Rc * math.cos(a), -math.sin(a), math.cos(a)))
    for i in range(1, nd + 1):
        b = math.pi / 2 * i / nd
        nr, nu = -math.cos(b) / Rd, -math.sin(b) / Hd
        n = math.hypot(nr, nu)
        p.append((Rd * math.cos(b), Rc + Hd * math.sin(b), nr / n, nu / n))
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
    """The cyclorama under the subject's lowest vertex, the rig placed from the camera, the world and the view."""
    import bpy
    from mathutils import Vector
    from blender.kit import studio
    objs = [o for o in objs if o.type == "MESH"]
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:   # the vertices (a rotated part's real extent, modifiers applied), not its rotated bound box
        ev = o.evaluated_get(dg)
        pts += [ev.matrix_world @ v.co for v in ev.to_mesh().vertices]
        ev.to_mesh_clear()
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    size, c = (hi - lo).length, (lo + hi) / 2
    if Vector((c.x - cam.location.x, c.y - cam.location.y)).length < 1e-9:
        raise ValueError("look.apply_look: the camera stands straight over the subject")
    n = LOOK["ground"]["cyc_sizes"]["segments"][2]
    prof = cyc_profile(size)
    verts, faces = [], []
    # look.js's ring order turned into Blender's Z-up (three's x, -z -> Blender's x, y): faces point inward
    for r, up, _, _ in prof:
        for i in range(n + 1):
            a = 2 * math.pi * i / n
            verts.append((c.x + r * math.cos(a), c.y - r * math.sin(a), lo.z + up))
    for j in range(len(prof) - 1):
        for i in range(n):
            A = j * (n + 1) + i
            faces.append((A, A + 1, A + n + 2, A + n + 1))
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
    h = hexc(LOOK["ground"]["albedo"]).lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    albedo = (*[v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in srgb], 1)
    p.inputs["Base Color"].default_value = albedo
    p.inputs["Roughness"].default_value = LOOK["ground"]["roughness"]
    p.inputs["Specular IOR Level"].default_value = LOOK["ground"]["specular"] * 0.5   # Blender's 0.5 is the plain dielectric
    _ground_pool_and_wash(m, p, albedo, lo, hi, size)
    me.materials.append(m)
    lights = studio.rig(LOOK["light"]["rig"], objs, cam, hdri=LOOK["light"]["hdri"], key_azimuth=LOOK["light"]["key_azimuth"])
    cards = _cards((c.x, c.y, c.z), size, cam, lo.z)
    # barn doors (light.flag): each soft box spreads over flag x the angle the subject's bounding sphere fills from it
    for L in lights:
        if L.type == "LIGHT" and L.data.type == "AREA":
            th = math.asin(min(1.0, (size / 2) / (L.matrix_world.translation - c).length))
            L.data.spread = min(math.pi, 2 * LOOK["light"]["flag"] * th)
    sc = bpy.context.scene
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = LOOK["grade"]["look"]
    sc.view_settings.exposure = math.log2(LOOK["grade"]["exposure"])
    return {"ground": ob, "lights": lights, "size": size, "cards": cards}


def _ground_pool_and_wash(m, bsdf, albedo, lo, hi, size):
    """look.js's ground patch in Cycles: one mix by the same smoothstep pool weight w (by the distance to the subject's
    bounds) of the floor's diffuse light x pool_gain (its albedo x pool_gain: the same for a floor with no specular) and
    the even wash, an emission of radiance albedo x E / pi: diffuse x w x G + wash x (1 - w)"""
    nt, pool, wash, gain = m.node_tree, LOOK["ground"]["pool"], LOOK["ground"]["wash"], LOOK["ground"]["pool_gain"]
    out = nt.nodes["Material Output"]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    a = nt.nodes.new("ShaderNodeVectorMath")          # max(lo - p, p - hi, 0): the offset outside the box
    a.operation = "SUBTRACT"
    a.inputs[0].default_value = tuple(lo)
    nt.links.new(geo.outputs["Position"], a.inputs[1])
    b = nt.nodes.new("ShaderNodeVectorMath")
    b.operation = "SUBTRACT"
    b.inputs[1].default_value = tuple(hi)
    nt.links.new(geo.outputs["Position"], b.inputs[0])
    mx = nt.nodes.new("ShaderNodeVectorMath")
    mx.operation = "MAXIMUM"
    nt.links.new(a.outputs["Vector"], mx.inputs[0])
    nt.links.new(b.outputs["Vector"], mx.inputs[1])
    mx0 = nt.nodes.new("ShaderNodeVectorMath")
    mx0.operation = "MAXIMUM"
    mx0.inputs[1].default_value = (0.0, 0.0, 0.0)
    nt.links.new(mx.outputs["Vector"], mx0.inputs[0])
    dist = nt.nodes.new("ShaderNodeVectorMath")
    dist.operation = "LENGTH"
    nt.links.new(mx0.outputs["Vector"], dist.inputs[0])
    w = nt.nodes.new("ShaderNodeMapRange")
    w.interpolation_type = "SMOOTHSTEP"
    w.inputs["From Min"].default_value, w.inputs["From Max"].default_value = pool[0] * size, pool[1] * size
    w.inputs["To Min"].default_value, w.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(dist.outputs["Value"], w.inputs["Value"])
    bsdf.inputs["Base Color"].default_value = (*[v * gain for v in albedo[:3]], 1)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = albedo
    em.inputs["Strength"].default_value = wash * KEY_IRR / math.pi
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(w.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(em.outputs["Emission"], mix.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def _ss(x):
    t = min(1.0, max(0.0, x))
    return t * t * (3 - 2 * t)


def _floor_card(k, c, floor_z, size, f, right):
    """look.js floorCard(): an annular sector flat on the ground, its radiance in a colour attribute"""
    import bpy
    hc, e, n, m = c.z - floor_z, LOOK["light"]["cards_edge"], 48, 12
    if not (hc > 0 and k["el"][0] < k["el"][1] < 0):
        raise ValueError("look: floor card %s needs el [lowest, highest] below 0 and a subject above its floor" % k["name"])
    r0, r1 = hc / math.tan(math.radians(-k["el"][0])), hc / math.tan(math.radians(-k["el"][1]))
    w, verts, faces, cols = math.radians(k["az_width"]), [], [], []
    for j in range(m + 1):
        for i in range(n + 1):
            u, v = i / n, j / m
            a = math.radians(k["az"]) - w / 2 + w * u          # round from the camera's side, + to its right
            d = f * math.cos(a) + right * math.sin(a)
            r = r0 + (r1 - r0) * v
            verts.append((c.x + r * d.x, c.y + r * d.y, floor_z + 1e-3 * size))
            cols.append(k["radiance"] * _ss(u / e) * _ss((1 - u) / e) * _ss(v / e) * _ss((1 - v) / e))
            if i < n and j < m:
                A = j * (n + 1) + i
                faces.append((A, A + 1, A + n + 2, A + n + 1))
    me = bpy.data.meshes.new("look_card_" + k["name"])
    me.from_pydata(verts, [], faces)
    at = me.color_attributes.new("radiance", "FLOAT_COLOR", "POINT")
    for i, g in enumerate(cols):
        at.data[i].color = (g, g, g, 1)
    ob = bpy.data.objects.new("look_card_" + k["name"], me)
    bpy.context.scene.collection.objects.link(ob)
    mt = bpy.data.materials.new(ob.name)
    mt.use_nodes = True
    nt = mt.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    att = nt.nodes.new("ShaderNodeAttribute")
    att.attribute_name = "radiance"
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(att.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    me.materials.append(mt)
    return ob


def _cards(centre, size, cam, floor_z):
    """look.js cards(): the reflection cards as emission planes only glossy and transmission rays see (no camera,
    no diffuse light, no shadow), placed from the camera the same way (Blender Z up)"""
    import bpy
    from mathutils import Vector
    c = Vector(centre)
    f = Vector((cam.location.x - c.x, cam.location.y - c.y, 0)).normalized()
    up = Vector((0, 0, 1))
    right = (-f).cross(up).normalized()
    e, out = LOOK["light"]["cards_edge"], []
    for k in LOOK["light"].get("cards", []):
        if k.get("floor"):
            ob = _floor_card(k, c, floor_z, size, f, right)
            ob.visible_camera = ob.visible_diffuse = ob.visible_shadow = ob.visible_volume_scatter = False
            ob.visible_glossy = ob.visible_transmission = True
            out.append(ob)
            continue
        az, el = math.radians(k["az"]), math.radians(k["el"])
        d = (f * math.cos(az) + right * math.sin(az)) * math.cos(el) + up * math.sin(el)
        bpy.ops.mesh.primitive_plane_add(size=1)
        ob = bpy.context.active_object
        ob.name = "look_card_" + k["name"]
        ob.scale = (k["size"][0] * size, k["size"][1] * size, 1)
        ob.location = c + d * (k["dist"] * size)
        aim = (c - ob.location).normalized()
        ob.rotation_euler = aim.to_track_quat("Z", "Y").to_euler()     # its face (+Z) toward the subject, height upright
        m = bpy.data.materials.new(ob.name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.remove(nt.nodes["Principled BSDF"])
        uv = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(uv.outputs["UV"], sep.inputs[0])
        win = None
        for axis in ("X", "Y"):
            for lo_, hi_ in ((0.0, e), (1.0, 1.0 - e)):
                r = nt.nodes.new("ShaderNodeMapRange")
                r.interpolation_type = "SMOOTHSTEP"
                r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = lo_, hi_
                nt.links.new(sep.outputs[axis], r.inputs["Value"])
                if win is None:
                    win = r.outputs["Result"]
                else:
                    mul = nt.nodes.new("ShaderNodeMath")
                    mul.operation = "MULTIPLY"
                    nt.links.new(win, mul.inputs[0])
                    nt.links.new(r.outputs["Result"], mul.inputs[1])
                    win = mul.outputs["Value"]
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (1, 1, 1, 1)
        s = nt.nodes.new("ShaderNodeMath")
        s.operation = "MULTIPLY"
        s.inputs[1].default_value = k["radiance"]
        nt.links.new(win, s.inputs[0])
        nt.links.new(s.outputs["Value"], em.inputs["Strength"])
        nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
        ob.data.materials.append(m)
        ob.visible_camera = ob.visible_diffuse = ob.visible_shadow = ob.visible_volume_scatter = False
        ob.visible_glossy = ob.visible_transmission = True
        out.append(ob)
    bpy.context.view_layer.update()   # the last card's matrix_world is stale until the scene is evaluated
    return out
'''


def blender_py(L):
    return (_PY.replace("__ID__", L["id"]).replace("__VERSION__", L["version"]).replace("__KEY_IRR__", repr(key_irr(L)))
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


def merge(base, over):
    """`over` (a partial look.json) merged over `base`: a dict merges key by key, anything else replaces."""
    out = dict(base)
    for k, v in over.items():
        out[k] = merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def resolve(L, presets):
    """The Look with the named presets merged over it, in order; its `preset` says which ("" for the base)."""
    for name in presets:
        if name not in L.get("presets", {}):
            raise SystemExit("look: %s has no preset %r (%s)" % (L["id"], name, ", ".join(L.get("presets", {})) or "none"))
        L = merge(L, {k: v for k, v in L["presets"][name].items() if k not in ("about",)})
    return dict(L, preset="+".join(presets)) if presets else L


def _measured(L, where):
    rig, _ = _check_refs(L)
    g = L["ground"].get("pool_gain")
    if isinstance(g, bool) or not isinstance(g, (int, float)) or not g > 0:
        raise SystemExit("look: %s ground.pool_gain is required, a number > 0 (the floor's light x G inside the pool); got %r" % (where, g))
    if L["light"]["hdri"] != rig["hdri"] or L["light"]["key_azimuth"] != rig["key_azimuth"]:
        print("look: note — %s light differs from rig %s's own HDRI/key (%s, %s): passed as overrides"
              % (where, L["light"]["rig"], rig["hdri"], rig["key_azimuth"]))
    m = measure(L["palette"])
    bad = _refuse(m)
    if bad:
        raise SystemExit("look: %s palette refused: " % where + "; ".join(bad))
    return m


def build(look_id, write=True):
    d = _paths(look_id)
    src = os.path.join(d, "look.json")
    L = json.load(open(src, encoding="utf-8"))
    m = _measured(L, "the base")
    stale = []
    if L["palette"].get("measured") != m:
        stale.append("look.json palette.measured")
        L["palette"]["measured"] = m
    for name, P in L.get("presets", {}).items():   # each preset alone over the base, checked and measured
        pm = _measured(resolve(L, [name]), "preset " + name)
        if "palette" in P and P["palette"].get("measured") != pm:
            stale.append("look.json presets.%s.palette.measured" % name)
            P["palette"]["measured"] = pm
    if stale and stale[0].startswith("look.json"):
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


def install(look_id, film_dir, presets=()):
    d = _paths(look_id)
    stale, _ = build(look_id, write=False)
    if stale:
        raise SystemExit("look: %s out of date (run: python3 scripts/look.py build %s)" % (", ".join(stale), look_id))
    L = resolve(json.load(open(os.path.join(d, "look.json"), encoding="utf-8")), list(presets))
    out = os.path.join(film_dir, "look")
    os.makedirs(os.path.join(out, "fonts"), exist_ok=True)
    for name, text in outputs(L).items():   # the base's files exactly (build checked them), or the merged presets'
        with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    for name in sorted(os.listdir(d)):      # the Look's hand-written components
        if name.endswith(".js") and name != "look.js":
            shutil.copy(os.path.join(d, name), out)
    for k in ("latin", "cjk"):
        shutil.copy(os.path.join(FONTS, L["type"][k]["file"]), os.path.join(out, "fonts"))
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), film_dir)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "hdri.py"), "get", L["light"]["hdri"], film_dir],
                   check=True, stdout=subprocess.DEVNULL)
    print("look: %s %s%s installed in %s (look/, stage3d.js, assets/polyhaven/%s/)" % (
        look_id, L["version"], " (" + L["preset"] + ")" if presets else "", film_dir, L["light"]["hdri"]))


def listing():
    """What a designer needs to pick a Look or none: each one's purpose, best_for / avoid_when, presets and frames."""
    out = []
    for look_id in sorted(os.listdir(LOOKS)):
        p = os.path.join(LOOKS, look_id, "look.json")
        if not os.path.isfile(p):
            continue
        L = json.load(open(p, encoding="utf-8"))
        out.append("%s %s (%s): %s" % (look_id, L["version"], L["name"], L["purpose"]))
        for k in ("best_for", "avoid_when"):
            out += ["  %s · %s: %s" % (k, a, b) for a, b in L.get(k, {}).items()]
        out.append("  presets: " + ("; ".join("%s (%s)" % (n, P.get("about", "tunable params"))
                                             for n, P in L.get("presets", {}).items()) or "none"))
        frames = [f["file"] for f in L.get("reference_frames", {}).get("frames", [])]
        sheet = (L.get("preview") or {}).get("sheet")
        out.append("  frames: " + ", ".join(os.path.join("assets/looks", look_id, f) for f in frames + ([sheet] if sheet else [])))
    return out


def main(argv):
    if argv == ["list"]:
        print("\n".join(listing()))
        return 0
    presets = []
    if "--preset" in argv:
        i = argv.index("--preset")
        presets = [p for p in (argv[i + 1] if i + 1 < len(argv) else "").split(",") if p]
        argv = argv[:i] + argv[i + 2:]
        if not presets:
            print(_USAGE, file=sys.stderr)
            return 2
    if len(argv) < 2 or argv[0] not in ("build", "check", "install") or (argv[0] == "install" and len(argv) != 3) \
            or (presets and argv[0] != "install"):
        print(_USAGE, file=sys.stderr)
        return 2
    if argv[0] == "install":
        install(argv[1], argv[2], presets)
        return 0
    stale, m = build(argv[1], write=argv[0] == "build")
    if argv[0] == "check":
        if stale:
            print("look: out of date: " + ", ".join(stale))
            return 1
        print("look: %s up to date" % argv[1])
        return 0
    print("look: %s built (%s); contrast on ground %s; signal/secondary dE76 %s" % (
        argv[1], ", ".join(stale) or "no change", m["wcag_on_ground"], m.get("de76_signal_secondary", "none")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
