"""scripts/blender_clip.py: the director path's door to Blender — the plate runner and kit without a storyboard."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import blender_clip as bc  # noqa: E402


def test_command_renders_every_frame_whole_with_the_plate_runner():
    cmd = bc.command("/B", "s.py", "/out", 60, 30, 1920, 1080, "cycles", 48, False, "{}")
    assert cmd[:2] == ["/B", "-b"] and "--python-exit-code" in cmd
    assert cmd[cmd.index("--python") + 1] == bc.RUNNER and os.path.basename(bc.RUNNER) == "runner.py"
    assert "--no-reuse" in cmd                         # patch frames would need blender_plate's assembly
    assert cmd[cmd.index("--mode") + 1] == "rgba" and cmd[cmd.index("--engine") + 1] == "cycles"
    assert cmd[cmd.index("--frames") + 1] == "60" and "--still" not in cmd


def test_env_and_still_flags():
    cmd = bc.command("/B", "s.py", "/out", 60, 30, 640, 360, "eevee", 16, True, '{"a": 1}', still=12)
    assert cmd[cmd.index("--mode") + 1] == "env" and cmd[cmd.index("--still") + 1] == "12"
    assert cmd[cmd.index("--params") + 1] == '{"a": 1}'


def test_usage_errors_exit_2(tmp_path, capsys):
    assert bc.main([str(tmp_path), str(tmp_path / "missing.py"), "--seconds", "1"]) == 2
    scene = tmp_path / "s.py"
    scene.write_text("def build(k): pass\ndef pose(k, t): pass\n")
    assert bc.main([str(tmp_path), str(scene), "--seconds", "1", "--size", "big"]) == 2


def test_still_outside_the_clip_is_refused_before_blender_runs(tmp_path, capsys):
    # frames are numbered from 1: --still 0 used to be falsy and rendered the whole clip (2026-12-15)
    scene = tmp_path / "s.py"
    scene.write_text("")
    for f in ("0", "61"):
        assert bc.main([str(tmp_path), str(scene), "--seconds", "2", "--still", f]) == 2
        assert "--still" in capsys.readouterr().err
    assert not (tmp_path / "clips").exists()


# ---- the probe: a second process's word on the clip (2026-12-23: one Cycles process lost an object for 57 of 129 frames
# without a word in its log)

def _picture(n, lost=()):
    """n frames as 9 x 16 blocks: a light that swells and a thing that moves by itself, an object (blocks 2:5, 4:10,
    at 150) missing in `lost`."""
    import numpy as np
    B = np.zeros((n, 9, 16))
    for i in range(n):
        B[i] += 30 + 10 * np.sin(i / 20)
        B[i, 7, min(15, i * 16 // n)] += 40                              # its own small jumps, no fault
        if i + 1 not in lost:
            B[i, 2:5, 4:10] += 150
    return B


def test_a_lost_object_is_found_and_its_whole_stretch_thrown_away():
    lost = range(14, 72)
    B, right = _picture(129, lost), _picture(129)
    js = bc.jumps(B)
    assert {f for _x, f in js[:2]} == {14, 72}                          # lost at 14, back at 72
    ask = bc.probe_frames(js, 129, 4)
    far = {f: abs(B[f - 1] - right[f - 1]).max() for f in ask}
    good = [f for f in ask if far[f] <= bc.DIFFERS]
    wrong = {g for f in ask if f not in good for g in bc.stretch(f, far[f], js, good, 129)}
    assert set(lost) <= wrong and len(wrong) <= len(lost) + 2


def test_the_probe_asks_inside_any_clip_and_never_twice_for_a_frame():
    assert bc.probe_frames([], 2, 4) == [1, 2]
    for n in (2, 3, 10, 129):
        ask = bc.probe_frames([(90.0, n)], n, 4)
        assert len(set(ask)) == len(ask) <= 4 and min(ask) >= 1 and max(ask) == n


def test_a_changed_scene_or_setting_is_another_clip(tmp_path):
    scene = tmp_path / "s.py"
    scene.write_text("def build(k): pass\ndef pose(k, t): pass\n")
    a = bc.clip_key(str(scene), None, 60, 24)
    assert bc.clip_key(str(scene), None, 60, 24) == a and bc.clip_key(str(scene), None, 60, 30) != a
    scene.write_text("def build(k): pass\ndef pose(k, t): return 1\n")
    assert bc.clip_key(str(scene), None, 60, 24) != a


def test_it_waits_for_memory_only_beside_another_render(monkeypatch):
    seen, naps = iter([(0.2, 1), (0.2, 1), (0.6, 1)]), []
    monkeypatch.setattr(bc, "room", lambda: next(seen))
    monkeypatch.setattr(bc.time, "sleep", naps.append)
    bc.wait_for_room()
    assert len(naps) == 2
    monkeypatch.setattr(bc, "room", lambda: (0.05, 0))                  # alone on the machine: starts
    bc.wait_for_room()
    monkeypatch.setattr(bc, "room", lambda: (None, 3))                  # the system does not say: starts
    bc.wait_for_room()
    assert len(naps) == 2


SCENE = '''
import os, sys, bpy
sys.path.insert(0, %r)
import cube_scene
FIRST = not os.path.exists(%r)                      # the first process loses the cube for frames 5-9, as Blender did
open(%r, "a").close()
def build(k): return cube_scene.build(k)
def pose(k, t):
    cube_scene.pose(k, t)
    f = round(t * k.fps) + 1
    bpy.data.objects["Cube"].hide_render = FIRST and 5 <= f <= 9
'''


@pytest.mark.skipif(not __import__("blender_plate").blender_bin(), reason="no Blender")
def test_a_clip_whose_process_lost_an_object_comes_out_whole_and_an_edit_draws_it_anew(tmp_path, capsys):
    folder, flag = tmp_path / "scene", str(tmp_path / "flag")
    folder.mkdir()
    scene = folder / "s.py"
    scene.write_text(SCENE % (os.path.join(os.path.dirname(__file__), "fixtures", "blender"), flag, flag))
    args = [str(tmp_path), str(scene), "--seconds", "0.5", "--fps", "24", "--size", "160x90", "--samples", "4"]
    assert bc.main(args) == 0
    said = capsys.readouterr().out
    assert "drawing 5 again" in said and "probe OK" in said
    B = [bc.blocks(str(tmp_path / "clips" / "s" / "rgba" / ("%04d.png" % f))) for f in range(1, 13)]
    assert min(b.max() for b in B) > 30                                  # the cube is in every frame
    p = tmp_path / "clips" / "s" / "rgba" / "0003.png"
    before = p.stat().st_mtime_ns
    assert bc.main(args + ["--probe", "0"]) == 0 and p.stat().st_mtime_ns == before     # the same scene: kept
    scene.write_text(scene.read_text() + "\nMARK = 1\n")
    assert bc.main(args + ["--probe", "0"]) == 0 and p.stat().st_mtime_ns != before     # an edited one: drawn anew
