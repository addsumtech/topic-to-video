// Named light rigs (blender/kit/rigs.json), placed from the subject's bounds and the camera: the same maths as
// blender/kit/rigs.py, run in Blender's frame (Z up) so the two engines cannot drift; the page's Y-up points go in and
// come out through the glTF hand-off (Blender (x, y, z) = three (x, -z, y)). Pure: st.rig builds the lights from it.
const TOP = ['hdri', 'hdri_strength', 'key_azimuth', 'view', 'strength'];
const toB = (v) => [v[0], -v[2], v[1]], toT = (v) => [v[0], v[2], -v[1]];
const sub = (a, b) => a.map((x, i) => x - b[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => { const n = Math.sqrt(dot(a, a)); return a.map((x) => x / n); };

export function get(all, name, overrides) {
  if (!all[name]) throw new Error('Stage3D.rig: no light rig ' + JSON.stringify(name) + ' (' + Object.keys(all).join(', ') + ')');
  const o = overrides || {}, bad = Object.keys(o).filter((k) => !TOP.includes(k));
  if (bad.length) throw new Error('Stage3D.rig ' + name + ': cannot override ' + bad.join(', ') + ' (only ' + TOP.join(', ') + ')');
  return {...JSON.parse(JSON.stringify(all[name])), ...o, name};
}

// rig around the box lo..hi seen from cam (three's frame, Y up); keyU: the rig HDRI's measured key azimuth_u (library)
export function place(rig, lo3, hi3, cam3, keyU) {
  const lo = toB(lo3), hi = toB(hi3), a0 = lo.map((v, i) => Math.min(v, hi[i])), a1 = lo.map((v, i) => Math.max(v, hi[i]));
  const centre = a0.map((v, i) => (v + a1[i]) / 2), size = Math.max(Math.sqrt(dot(sub(a1, a0), sub(a1, a0))), 1e-3);
  let f = sub(toB(cam3), centre);
  if (rig.frame === 'level') f[2] = 0;                       // a world-placed light (the sun): the frame stands level
  f = dot(f, f) > 1e-12 ? unit(f) : [0, -1, 0];
  let up = [0, 0, 1];
  const right = Math.abs(dot(f, up)) < 0.98 ? unit(cross(f, up)) : [1, 0, 0];
  up = unit(cross(right, f));
  const lights = rig.lights.map((L) => {
    const [a, b, c] = L.at, pos = centre.map((v, i) => v + size * (a * f[i] + b * right[i] + c * up[i]));
    const d = unit(sub(centre, pos)), z = [0, 0, 1];
    const p = unit(sub(z, d.map((x) => dot(z, d) * x)));      // world up, square to the aim: Blender's to_track_quat
    const h = L.long === 'Y' ? p : cross(d.map((x) => -x), p), dist = Math.sqrt(dot(sub(pos, centre), sub(pos, centre)));
    return {name: L.name, pos: toT(pos), aim: toT(centre), up: toT(h), w: L.size[0] * size, h: L.size[1] * size,
      energy: rig.strength * L.irr * dist * dist, color: L.color || [1, 1, 1]};
  });
  const phi = Math.atan2(right[1], right[0]) * 180 / Math.PI + 90, az = (((phi - rig.key_azimuth) % 360) + 360) % 360;
  const r = az - 180 + keyU;                                   // hdri.rotation_for(u, az, "three")
  return {name: rig.name, centre: toT(centre), size, lights, hdri: rig.hdri, hdri_strength: rig.hdri_strength, view: rig.view,
    key_world_azimuth: az, rotation: ((((r + 180) % 360) + 360) % 360 - 180) * Math.PI / 180};
}
