"""scripts/render_queue.py and gpu_turn.py: one final-quality frame of every shot before the hours, and a look never waits for a
long render (the heartbeat film: 5.8 h drawn again for a softness one frame would have shown; 29 min in line for one still)."""
import json
import os
import subprocess
import sys
import threading
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import blender_clip as bc  # noqa: E402
import gpu_turn  # noqa: E402
import render_queue as rq  # noqa: E402

DRAW = '''
import os, sys, time
from PIL import Image, ImageDraw
A = dict(x.split("=", 1) for x in sys.argv[1:])
open("starts", "a").write("x")
for f in eval(A["frames"]):
    p = "%s/%04d.png" % (A["dir"], f)
    if os.path.exists(p): continue
    im = Image.new("RGB", (320, 180), (40, 40, LEVEL)); ImageDraw.Draw(im).rectangle([f * 5, 60, f * 5 + 60, 120], fill=(200, 160, 90))
    time.sleep(float(A.get("nap", 0))); im.save(p)
'''


@pytest.fixture
def film(tmp_path, monkeypatch):
    monkeypatch.setenv("TTV_GPU_DIR", str(tmp_path / "gpu"))
    monkeypatch.setattr(bc, "wait_for_room", lambda: None)
    f = tmp_path / "film"
    (f / "renders").mkdir(parents=True)
    (f / "work").mkdir()
    (f / "work" / "draw.py").write_text(DRAW.replace("LEVEL", "60"))
    (f / "timeline.json").write_text('{"fps": 24, "duration": 5}')
    return f


def shot(film, name, frames=(0, 11), nap=0, **more):
    d = {"command": "%s work/draw.py dir={out} frames=[{frames}] nap=%s" % (sys.executable, nap), "frames": list(frames),
         "size": "320x180", "code": ["work/draw.py"], **more}
    (film / "renders" / (name + ".json")).write_text(json.dumps(d))


def frames(film, name):
    return sorted(p.name for p in (film / "clips" / name / "rgba").glob("*.png")) if (film / "clips" / name / "rgba").is_dir() else []


def go(film, *a):
    return rq.main([str(film), *a])


def test_every_shot_shows_one_frame_and_only_a_seen_shot_is_drawn_whole(film, capsys):
    shot(film, "s1", look=3)
    shot(film, "s2")
    assert go(film, "run", "s1") == 3 and not frames(film, "s1")         # nobody has seen it
    assert go(film, "stills") == 0
    said = capsys.readouterr().out
    assert "SHOW THE USER" in said and (film / "design" / "final_stills_1.jpg").is_file()
    assert not frames(film, "s1") and not frames(film, "s2")
    assert go(film, "run", "s1") == 0
    assert len(frames(film, "s1")) == 12 and not frames(film, "s2")       # s2 was not approved
    assert (film / "clips" / "s1.mp4").is_file()
    assert rq.state(rq.shots(str(film))["s1"])[0] == "done"
    at = (film / "clips" / "s1" / "rgba" / "0005.png").stat().st_mtime_ns
    assert go(film, "run", "all") == 0 and len(frames(film, "s2")) == 12
    assert (film / "clips" / "s1" / "rgba" / "0005.png").stat().st_mtime_ns == at      # done once is done
    n = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=nb_read_frames,r_frame_rate", "-of", "csv=p=0",
                        str(film / "clips" / "s1.mp4")], capture_output=True, text=True).stdout.strip()
    assert n == "24/1,12"                                                 # the preview holds every frame at the film's rate


def test_an_edit_after_the_yes_needs_a_new_still_and_one_that_changes_nothing_keeps_the_hours(film, capsys):
    shot(film, "s1")
    code = film / "work" / "draw.py"
    assert go(film, "stills") == 0
    code.write_text(DRAW.replace("LEVEL", "61 - 1"))                      # edited after the user saw the still
    assert go(film, "run", "all") == 3 and not frames(film, "s1")
    assert go(film, "stills") == 0 and go(film, "run", "s1") == 0
    code.write_text(DRAW.replace("LEVEL", "62 - 2"))                      # an edit for another shot: the same picture
    assert rq.state(rq.shots(str(film))["s1"])[0] == "earlier"
    at = (film / "clips" / "s1" / "rgba" / "0005.png").stat().st_mtime_ns
    assert go(film, "same", "all") == 0
    assert rq.state(rq.shots(str(film))["s1"])[0] == "done"
    assert (film / "clips" / "s1" / "rgba" / "0005.png").stat().st_mtime_ns == at
    code.write_text(DRAW.replace("LEVEL", "90"))                          # another picture: said, and kept until its new still is seen
    capsys.readouterr()
    assert go(film, "same", "all") == 3 and "ANOTHER picture" in capsys.readouterr().out
    assert go(film, "run", "s1") == 3 and len(frames(film, "s1")) == 12
    assert go(film, "stills", "s1") == 0 and go(film, "run", "s1") == 0
    from PIL import Image
    assert Image.open(film / "clips" / "s1" / "rgba" / "0005.png").getpixel((1, 1))[2] == 90


def test_a_look_goes_ahead_of_a_long_render_which_then_goes_on(film):
    shot(film, "s1", frames=(0, 19), nap=0.25)
    assert go(film, "stills") == 0
    (film / "starts").unlink()
    t = threading.Thread(target=go, args=(film, "run", "all"))
    t.start()
    while len(frames(film, "s1")) < 5:
        time.sleep(0.05)
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "gpu_turn.py"), "--", sys.executable, "-c", "print('looked')"],
                       capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != gpu_turn.HELD})
    waited, there = time.time() - t0, len(frames(film, "s1"))
    t.join()
    assert "looked" in r.stdout and there < 20, (waited, there)           # it did not wait for the clip's end
    assert len(frames(film, "s1")) == 20
    assert len((film / "starts").read_text()) == 3                        # begun, gone on once, and the probe


def test_film_status_says_where_the_blender_shots_stand(film):
    import film_status
    row = lambda: next((s for s in film_status.status(str(film))["steps"] if s["step"] == "6 Blender shots"), None)     # noqa: E731
    assert row() is None                                                  # a film without any has no such step
    shot(film, "s1")
    assert row()["state"] == "todo" and "no still" in row()["note"] and "s1" in row()["note"]
    assert go(film, "stills") == 0 and "to show the user" in row()["note"]
    assert go(film, "run", "all") == 0 and row()["state"] == "done"
    (film / "renders" / "s2.json").write_text("{}")
    assert row()["state"] == "todo" and "s2.json" in row()["note"]


def test_a_run_that_is_stopped_takes_its_render_with_it_and_goes_on_later(film):
    shot(film, "s1", frames=(0, 19), nap=0.25)
    assert go(film, "stills") == 0
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "scripts", "render_queue.py"), str(film), "run", "all"], stdout=subprocess.DEVNULL)
    while len(frames(film, "s1")) < 5:
        time.sleep(0.05)
    p.terminate()
    p.wait()
    there = len(frames(film, "s1"))
    time.sleep(1)
    assert len(frames(film, "s1")) == there < 20                          # nothing draws on behind its back
    assert go(film, "run", "all") == 0 and len(frames(film, "s1")) == 20


def test_looks_are_served_in_the_order_they_came(film):
    """A batch of looks (`stills`) lets go of the GPU for an instant between two of its shots: it must not take the turn
    of a look that came before its next one. On 2026-12-27 one small picture stood behind 25 shots for 15 minutes."""
    env = {k: v for k, v in os.environ.items() if k != gpu_turn.HELD}
    batch = "import gpu_turn, time\nfor k in range(12):\n    with gpu_turn.turn(what='shot %d' % k):\n        print('shot', time.time(), flush=True)\n        time.sleep(.6)"
    b = subprocess.Popen([sys.executable, "-c", batch], cwd=os.path.join(ROOT, "scripts"), env=env, stdout=subprocess.PIPE, text=True)
    first = b.stdout.readline()
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "gpu_turn.py"), "--", sys.executable, "-c",
                        "import time; print('look', time.time())"], capture_output=True, text=True, env=env)
    shots = [float(x.split()[1]) for x in [first] + b.stdout.read().splitlines()]
    b.wait()
    seen = float(r.stdout.split()[-1])
    assert len(shots) == 12 and sum(s < seen for s in shots) <= 3, (seen - shots[0], [s - shots[0] for s in shots])


def test_a_look_of_a_dead_process_holds_nobody_up_and_a_turn_inside_a_turn_is_one(film):
    p = subprocess.Popen([sys.executable, "-c", ""])
    p.wait()
    open(os.path.join(gpu_turn.folder(), "looks", str(p.pid)), "w").close()
    assert gpu_turn.looks() == 0
    with gpu_turn.turn(long=True):
        with gpu_turn.turn():
            assert gpu_turn.looks() == 0


def test_a_failing_shot_is_tried_twice_and_the_others_are_drawn(film, capsys):
    shot(film, "s1")
    shot(film, "s2")
    assert go(film, "stills") == 0
    p = film / "clips" / "s1" / "rgba"
    p.parent.mkdir(exist_ok=True)
    p.write_text("a file where the folder of the frames should be")
    with pytest.raises(FileExistsError):
        go(film, "run", "all")
    p.unlink()
    (film / "work" / "break.py").write_text("raise SystemExit(4)")
    d = json.loads((film / "renders" / "s1.json").read_text())
    c = rq.shots(str(film))["s1"]
    d["command"] = d["command"].replace("draw.py", "break.py")
    (film / "renders" / "s1.json").write_text(json.dumps(d))
    rq.shots(str(film))["s1"].rec("look.json", key=rq.shots(str(film))["s1"].key, ok=True)
    for f in c.nums:
        if os.path.isfile(c.frame(f, "look")):
            os.remove(c.frame(f, "look"))
    capsys.readouterr()
    assert go(film, "run", "s2") == 1
    said = capsys.readouterr().out
    assert said.count("s1 FAILED") == 2 and len(frames(film, "s2")) == 12


def test_a_second_run_only_adds_its_shots(film, capsys):
    shot(film, "s1")
    assert go(film, "stills") == 0
    with rq.alone(str(film)) as mine:
        assert mine
        assert go(film, "run", "all") == 0
    assert "going on" in capsys.readouterr().out and not frames(film, "s1")
    assert rq.state(rq.shots(str(film))["s1"])[0] == "approved"


def test_a_half_written_frame_is_drawn_again(film):
    shot(film, "s1")
    assert go(film, "stills") == 0
    c = rq.shots(str(film))["s1"]
    os.makedirs(os.path.dirname(c.frame(0)))
    c.rec(key=c.key)
    src = open(c.frame(c.look, "look"), "rb").read()
    open(c.frame(2), "wb").write(src[: len(src) // 2])
    assert go(film, "run", "all") == 0 and bc.whole(c.frame(2))


@pytest.mark.parametrize("d, says", [
    ({"command": "blender -b", "frames": [0, 3]}, "{frames}"),
    ({"scene": "no.py", "seconds": 1}, "no scene script"),
    ({"command": "x {out} {frames}", "frames": [0, 3], "code": ["work/draw.py"], "look": 9}, "look"),
    ({"command": "x {out} {frames}", "code": ["work/draw.py"]}, "frames"),
])
def test_a_wrong_shot_file_is_named(film, capsys, d, says):
    (film / "renders" / "s1.json").write_text(json.dumps(d))
    assert go(film, "stills") == 2
    err = capsys.readouterr().err
    assert "s1.json" in err and says in err


def test_a_script_that_draws_another_size_is_said(film, capsys):
    shot(film, "s1", size="640x360")
    assert go(film, "stills") == 1 and "draws 320x180" in capsys.readouterr().err


@pytest.mark.skipif(not __import__("blender_plate").blender_bin(), reason="no Blender")
def test_a_plate_scene_goes_through_in_blender(film):
    (film / "scene.py").write_text(open(os.path.join(ROOT, "tests", "fixtures", "blender", "cube_scene.py")).read())
    (film / "renders" / "s1.json").write_text(json.dumps({"scene": "scene.py", "seconds": 0.25, "size": "160x90", "samples": 4}))
    assert go(film, "stills") == 0 and go(film, "run", "all") == 0
    assert len(frames(film, "s1")) == 6
    c = rq.shots(str(film))["s1"]
    assert (bc.blocks(c.frame(4)) == bc.blocks(c.frame(4, "look"))).all()        # the still is the clip's own frame


def test_a_computer_that_slept_is_said_and_not_taken_for_a_slow_render(film, capsys, monkeypatch):
    """The Bly film, 2026-12-28: the lid was shut at midnight, 52 frames took 28 minutes and looked like a slow GPU."""
    shot(film, "s1")
    real, jump = time.time, [0.0]

    def clock():                                                          # the wall clock runs on through every nap
        jump[0] += 400
        return real() + jump[0]
    monkeypatch.setattr(time, "time", clock)
    assert go(film, "stills") == 0 and go(film, "run", "s1") == 0
    said = capsys.readouterr().out
    assert "lid open" in said and "asleep" in said                          # before the yes, and what the nap cost after it
    c = rq.shots(str(film))["s1"]
    assert c.rec("look.json")["s"] < 5 and c.rec()["s"] < 5               # the pace is that of the hours awake
