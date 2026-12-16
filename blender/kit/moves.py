"""Camera moves as pure functions of t: the same maths as assets/html/stage3d/moves.js (Stage3D.moves), so one move
gives the same pose in Cycles and on the page. Each takes the start pose (pos, look, fov), the move's size, its
`duration` and `start` (seconds) and returns the pose {pos, look, fov, focus} (focus = the distance to look); `up` is
the world's up (Blender (0, 0, 1); the page passes its own [0, 1, 0]). No state between calls: seek anywhere.

    pose = moves.push_in(t, pos=(0, -1.6, 0.46), look=(0, 0.04, 0.07), fov=21.3, by=0.5, duration=3)
    pose["focus"] = moves.rack_focus(t, focus=1.2, to=1.7, duration=1, start=2)
    moves.aim(cam, pose)                     # in Blender: location, aim, lens (from the vertical fov), focus distance

The ease is a dolly's or a crane's: at rest at both ends with no jolt (velocity AND acceleration zero there, the
quintic smootherstep), one smooth rise and fall of speed between, never a speed corner (a corner makes text and
pictures step on screen).
"""
import math

UP = (0.0, 0.0, 1.0)


def ease(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * u * (10.0 + u * (-15.0 + 6.0 * u))


def _k(t, duration, start):
    if not duration > 0:
        raise ValueError("moves: duration is seconds > 0, not %r" % (duration,))
    return ease((t - start) / duration)


def _add(a, b, s=1.0):
    return [x + s * y for x, y in zip(a, b)]


def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _unit(a):
    n = math.sqrt(_dot(a, a))
    if not n > 1e-12:
        raise ValueError("moves: a zero-length direction (pos at look, or a view straight along up)")
    return [x / n for x in a]


def _pose(pos, look, fov):
    return {"pos": list(pos), "look": list(look), "fov": fov, "focus": math.sqrt(_dot(_sub(pos, look), _sub(pos, look)))}


def orbit(t, pos, look, fov, degrees, duration, start=0.0, up=UP):
    """Round `look` about the up axis through it, by `degrees` (positive: counter-clockwise seen from above)."""
    th = math.radians(degrees) * _k(t, duration, start)
    k, v = _unit(up), _sub(pos, look)
    c, s = math.cos(th), math.sin(th)
    kv = _cross(k, v)
    w = [v[i] * c + kv[i] * s + k[i] * _dot(k, v) * (1 - c) for i in range(3)]
    return _pose(_add(look, w), look, fov)


def push_in(t, pos, look, fov, by, duration, start=0.0, up=UP):
    """A dolly along the line of sight toward `look`, `by` metres (negative: pull out); look stays."""
    d = _sub(look, pos)
    if not by < math.sqrt(_dot(d, d)):
        raise ValueError("moves.push_in: by %.3g m would reach or pass look" % by)
    return _pose(_add(pos, _unit(d), by * _k(t, duration, start)), look, fov)


def _right(pos, look, up):
    return _unit(_cross(_sub(look, pos), up))


def truck(t, pos, look, fov, by, duration, start=0.0, up=UP):
    """Sideways along the lens' right, `by` metres (negative: left); the aim moves with it (the view slides)."""
    r, k = _right(pos, look, up), by * _k(t, duration, start)
    return _pose(_add(pos, r, k), _add(look, r, k), fov)


def crane(t, pos, look, fov, rise, duration, start=0.0, up=UP):
    """Up the up axis by `rise` metres (negative: down) while the camera tilts to keep `look`."""
    return _pose(_add(pos, _unit(up), rise * _k(t, duration, start)), look, fov)


def reveal(t, pos, look, fov, by, duration, start=0.0, up=UP):
    """Out from behind a foreground edge: start where the edge hides the subject, slide `by` metres along the lens'
    right (negative: left) while the camera stays on `look`, so the edge wipes off the subject."""
    return _pose(_add(pos, _right(pos, look, up), by * _k(t, duration, start)), look, fov)


def rack_focus(t, focus, to, duration, start=0.0):
    """The focus distance pulled from `focus` to `to` metres on the same ease."""
    return focus + (to - focus) * _k(t, duration, start)


def aim(cam, pose):
    """Set a Blender camera to a pose: location, -Z at look with Y toward world up, the lens that gives the vertical
    fov at the scene's frame size and the camera's sensor fit, and the depth-of-field focus distance."""
    import bpy
    from mathutils import Vector
    sc = bpy.context.scene
    cam.location = pose["pos"]
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (Vector(pose["look"]) - Vector(pose["pos"])).to_track_quat("-Z", "Y")
    W = sc.render.resolution_x * sc.render.pixel_aspect_x
    H = sc.render.resolution_y * sc.render.pixel_aspect_y
    d, half = cam.data, math.tan(math.radians(pose["fov"]) / 2)
    if d.sensor_fit == "VERTICAL":
        d.lens = d.sensor_height / 2 / half
    elif d.sensor_fit == "HORIZONTAL" or W >= H:          # AUTO: the sensor width spans the longer side
        d.lens = d.sensor_width / 2 / (half * W / H)
    else:
        d.lens = d.sensor_width / 2 / half
    d.dof.focus_distance = pose["focus"]
