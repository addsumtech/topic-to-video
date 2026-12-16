// Camera moves as pure functions of t (Stage3D.moves): the same maths as blender/kit/moves.py, so one move gives the
// same pose on the page and in Cycles. Each takes the start pose {pos, look, fov}, the move's size, its duration and
// start (seconds) and returns the render() camera {pos, look, fov, focus} (focus = the distance to look); `up` is the
// world's up ([0, 1, 0] here). No state between calls: seek anywhere.
//   window.seek = (t) => { const c = Stage3D.moves.push_in(t, {pos, look, fov: 21, by: 0.5, duration: 3});
//     c.focus = Stage3D.moves.rack_focus(t, {focus: 1.2, to: 1.7, duration: 1, start: 2}); st.render({...c, lens: 0.01}); };
// The ease is a dolly's: at rest at both ends with no jolt (velocity and acceleration zero there: the quintic
// smootherstep), never a speed corner (a corner makes text and pictures step on screen).
const UP = [0, 1, 0];
export const ease = (u) => { u = Math.min(Math.max(u, 0), 1); return u * u * u * (10 + u * (-15 + 6 * u)); };
const k = (t, duration, start) => {
  if (!(duration > 0)) throw new Error('Stage3D.moves: duration is seconds > 0, not ' + duration);
  return ease((t - (start || 0)) / duration);
};
const add = (a, b, s = 1) => a.map((x, i) => x + s * b[i]), sub = (a, b) => a.map((x, i) => x - b[i]);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => {
  const n = Math.sqrt(dot(a, a));
  if (!(n > 1e-12)) throw new Error('Stage3D.moves: a zero-length direction (pos at look, or a view straight along up)');
  return a.map((x) => x / n);
};
const pose = (pos, look, fov) => ({pos: [...pos], look: [...look], fov, focus: Math.sqrt(dot(sub(pos, look), sub(pos, look)))});
const right = (pos, look, up) => unit(cross(sub(look, pos), up));

// round `look` about the up axis through it, by `degrees` (positive: counter-clockwise seen from above)
export function orbit(t, {pos, look, fov, degrees, duration, start = 0, up = UP}) {
  const th = degrees * Math.PI / 180 * k(t, duration, start), kk = unit(up), v = sub(pos, look);
  const c = Math.cos(th), s = Math.sin(th), kv = cross(kk, v);
  return pose(add(look, v.map((x, i) => x * c + kv[i] * s + kk[i] * dot(kk, v) * (1 - c))), look, fov);
}
// a dolly along the line of sight toward `look`, `by` metres (negative: pull out); look stays
export function push_in(t, {pos, look, fov, by, duration, start = 0}) {
  const d = sub(look, pos);
  if (!(by < Math.sqrt(dot(d, d)))) throw new Error('Stage3D.moves.push_in: by ' + by + ' m would reach or pass look');
  return pose(add(pos, unit(d), by * k(t, duration, start)), look, fov);
}
// sideways along the lens' right, `by` metres (negative: left); the aim moves with it
export function truck(t, {pos, look, fov, by, duration, start = 0, up = UP}) {
  const r = right(pos, look, up), s = by * k(t, duration, start);
  return pose(add(pos, r, s), add(look, r, s), fov);
}
// up the up axis by `rise` metres (negative: down) while the camera tilts to keep `look`
export function crane(t, {pos, look, fov, rise, duration, start = 0, up = UP}) {
  return pose(add(pos, unit(up), rise * k(t, duration, start)), look, fov);
}
// out from behind a foreground edge: start where the edge hides the subject, slide `by` metres along the lens' right
// (negative: left) while the camera stays on `look`, so the edge wipes off the subject
export function reveal(t, {pos, look, fov, by, duration, start = 0, up = UP}) {
  return pose(add(pos, right(pos, look, up), by * k(t, duration, start)), look, fov);
}
// the focus distance pulled from `focus` to `to` metres on the same ease
export function rack_focus(t, {focus, to, duration, start = 0}) {
  return focus + (to - focus) * k(t, duration, start);
}
