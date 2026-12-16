// MEASURED MATERIALS ON THE STAGE: Stage3D.measured(kind, over) is blender/kit/materials.measured(kind, **over) as it
// reaches the page through glTF (blender/kit/glb.py + Blender's exporter + three's GLTFLoader), built directly, so a
// page part and a Cycles part of the same kind are the same material. Values from blender/kit/measured.json
// (physicallybased.info v2, CC0, srgb-linear; sources in the file). What each field becomes:
//   metal       base colour = F0 (clamped to 1, as Blender's socket), metalness 1; specularColor = the F82 edge tint, as
//               the exporter writes it (KHR_materials_specular), though three's metal Fresnel is Schlick to white and
//               ignores it (materials.py says the same)
//   dielectric  base colour, specularColor white, transmission (+ thickness: KHR_materials_volume, the part's smallest
//               extent, which glb.py exports; required with transmission) and the measured ior when it transmits;
//               an opaque one arrives at glTF's 1.5: Blender's exporter writes KHR_materials_ior only beside
//               transmission, volume or specular (io_scene_gltf2 ior.py, Blender 5.2), so an opaque PC part is 1.5
//               in the GLB, not 1.5848
//   car_paint   the entry is the clear topcoat: clearcoat 1 at the given roughness over a base of roughness 0.5
//   porcelain   the glaze as clearcoat (IOR 1.5, roughness 0) over the body at 0.5; its subsurface has no glTF form
//   brushed_steel  stainless steel's F0 with FINISH's constant roughness and anisotropy, mapped to glTF's alphas as
//               glb.py does (Cycles stretches the lobe both ways, glTF only along the tangent); the hairline grain
//               scan is Cycles-only until materials.bake
// Overrides, as materials.measured: color ('#rrggbb' sRGB, the thing's own colour), roughness (a finish; unmeasured,
// cite it), transmission (0 makes a clear plastic an opaque pigmented part); thickness for a transmissive part.
// Dispersion is a Cycles-only second output: not here. carbon_fibre has no glTF form (a procedural twill): refused.
import {materials as M} from '../../../blender/kit/measured.json';

// = blender/kit/materials.py FINISHES["brushed_steel"] (tests/test_look_materials.py pins the two together)
export const FINISH = {brushed_steel: {rough: 0.22, aniso: 0.75}};

const clamp3 = (c) => c.map((x) => Math.min(1, Math.max(0, +x)));

export function kinds() { return Object.keys(M).concat(['brushed_steel']).sort(); }

// the plain numbers the material is made of (no three): what the tests compare with Blender's export
export function spec(kind, over) {
  over = over || {};
  const bad = Object.keys(over).filter((k) => !['color', 'roughness', 'transmission', 'thickness'].includes(k));
  if (bad.length) throw new Error('Stage3D.measured: unknown override(s) ' + bad.join(', ') + ' (color, roughness, transmission, thickness)');
  if (kind === 'carbon_fibre') throw new Error('Stage3D.measured: carbon_fibre is a Cycles-only procedural twill (bake it in Blender and load the GLB)');
  const e = M[kind === 'brushed_steel' ? 'stainless_steel' : kind];
  if (!e) throw new Error('Stage3D.measured: unknown kind ' + JSON.stringify(kind) + ' (' + kinds().join(', ') + ')');
  const metal = !!e.metal;
  if ('transmission' in over && (metal || !('transmission' in e))) throw new Error('Stage3D.measured: ' + kind + ' is not a transmissive entry');
  const s = {kind, metalness: metal ? 1 : 0, roughness: over.roughness == null ? +e.roughness : +over.roughness,
    color: over.color ? {hex: over.color} : clamp3(e.color)};
  if (metal) {
    s.specularColor = clamp3(e.f82_tint);
    if (kind === 'brushed_steel') {
      // glb.py: Cycles' alpha / aspect along the tangent and alpha * aspect across; glTF alphaT = ay + s^2 (1 - ay)
      const F = FINISH.brushed_steel, r = over.roughness == null ? F.rough : +over.roughness;
      const alpha = r * r, aspect = Math.sqrt(1 - 0.9 * Math.min(F.aniso, 1)), ax = alpha / aspect, ay = alpha * aspect;
      s.roughness = Math.sqrt(ay); s.anisotropy = Math.sqrt(Math.max(ax - ay, 0) / (1 - ay));
    }
    return s;
  }
  s.specularColor = [1, 1, 1];
  s.transmission = over.transmission == null ? +(e.transmission || 0) : +over.transmission;
  s.ior = s.transmission > 0 ? +e.ior : 1.5;
  if (s.transmission > 0) {
    if (!(over.thickness > 0)) throw new Error('Stage3D.measured: ' + kind + ' transmits: give thickness (the part\'s smallest extent, scene units), as glb.py exports it');
    s.thickness = +over.thickness;
  }
  if (kind === 'car_paint') { s.clearcoat = 1; s.clearcoatRoughness = s.roughness; s.roughness = 0.5; }
  else if (kind === 'porcelain') { s.clearcoat = 1; s.clearcoatRoughness = s.roughness; s.roughness = 0.5; }
  return s;
}

export function measured(THREE, kind, over) {
  const s = spec(kind, over), m = new THREE.MeshPhysicalMaterial();
  m.name = kind;
  if (s.color.hex) m.color.set(s.color.hex); else m.color.setRGB(...s.color, THREE.LinearSRGBColorSpace);
  m.metalness = s.metalness; m.roughness = s.roughness;
  m.specularColor.setRGB(...s.specularColor, THREE.LinearSRGBColorSpace); m.specularIntensity = 1;
  if (s.ior != null) m.ior = s.ior;
  if (s.transmission) { m.transmission = s.transmission; m.thickness = s.thickness; }
  if (s.clearcoat) { m.clearcoat = s.clearcoat; m.clearcoatRoughness = s.clearcoatRoughness; }
  if (s.anisotropy) m.anisotropy = s.anisotropy;
  m.userData.measured = s;
  return m;
}
