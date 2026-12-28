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
    assert go(film, "drafts") == 0
    c = rq.shots(str(film))["s1"]
    from PIL import Image
    assert Image.open(c.frame(6, "draft")).size == (80, 44) and not frames(film, "s1")
    assert go(film, "stills") == 0 and go(film, "run", "all") == 0
    assert len(frames(film, "s1")) == 6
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


# ---- after the Bly film (2026-12-28) --------------------------------------------------------------------------------

SHOTS = '''
import sys, os
from PIL import Image
A = dict(x.split("=", 1) for x in sys.argv[1:])
GREY = {"s1": 60, "s2": 70, "s3": 80}
def paint(f, level, lift=0):
    im = Image.new("RGB", (320, 180), (40, 40, level + lift)); im.paste((200, 160, 90), (f * 5, 60, f * 5 + 60, 120)); return im
def s1(f): return paint(f, GREY["s1"])
def s2(f): return paint(f, GREY["s2"])
def s3(f): return s1(f)
if __name__ == "__main__":
    for f in eval(A["frames"]):
        p = "%s/%04d.png" % (A["dir"], f)
        if not os.path.exists(p): globals()[A["shot"]](f).save(p)
'''


def one_script(film, names=("s1", "s2", "s3"), text=SHOTS):
    (film / "work" / "draw.py").write_text(text)
    for n in names:
        shot(film, n, command="%s work/draw.py shot=%s dir={out} frames=[{frames}]" % (sys.executable, n))


def states(film):
    return {n: rq.state(c)[0] for n, c in rq.shots(str(film)).items()}


def test_an_edit_to_one_shot_leaves_the_others_their_stills_and_their_yes(film):
    """One edit to s22 voided the stills, and the yes, of all 25 shots of the Bly film: they were one script."""
    one_script(film)
    assert go(film, "stills") == 0 and go(film, "run", "s1", "s2") == 0
    code = film / "work" / "draw.py"
    code.write_text(SHOTS.replace('def s2(f): return paint(f, GREY["s2"])', 'def s2(f): return paint(f, GREY["s2"], 9)'))
    assert states(film) == {"s1": "done", "s2": "earlier", "s3": "seen?"}
    code.write_text(SHOTS.replace('"s2": 70', '"s2": 75'))                 # its line in a table of the shots
    assert states(film) == {"s1": "done", "s2": "earlier", "s3": "seen?"}


def test_an_edit_that_reaches_a_shot_through_another_or_through_shared_code_still_counts(film):
    one_script(film)
    assert go(film, "stills") == 0
    code = film / "work" / "draw.py"
    code.write_text(SHOTS.replace('GREY["s1"])', 'GREY["s1"], 9)'))         # s3 is drawn with s1
    assert states(film) == {"s1": "none", "s2": "seen?", "s3": "none"}
    code.write_text(SHOTS.replace("(200, 160, 90)", "(200, 160, 99)"))
    assert set(states(film).values()) == {"none"}


def test_a_shot_with_its_own_file_is_not_touched_by_another_shots_file(film):
    for n in ("s1", "s2"):
        (film / "work" / (n + ".py")).write_text(DRAW.replace("LEVEL", "60"))
        shot(film, n, command="%s -P work/%s.py dir={out} frames=[{frames}]" % (sys.executable, n), code=["work/*.py"])
    a = {n: c.key for n, c in rq.shots(str(film)).items()}
    (film / "work" / "s2.py").write_text(DRAW.replace("LEVEL", "90"))
    b = {n: c.key for n, c in rq.shots(str(film)).items()}
    assert a["s1"] == b["s1"] and a["s2"] != b["s2"]


def test_a_new_still_that_shows_the_approved_picture_stays_approved(film, capsys):
    one_script(film)
    assert go(film, "stills") == 0 and go(film, "run", "s1") == 0
    c = rq.shots(str(film))["s2"]
    c.rec("look.json", ok=True)
    code = film / "work" / "draw.py"
    code.write_text(SHOTS.replace("lift=0", "lift=0, unused=0"))
    capsys.readouterr()
    assert go(film, "stills") == 0 and states(film)["s2"] == "approved" and states(film)["s3"] == "seen?"
    assert "stays approved" in capsys.readouterr().out
    code.write_text(SHOTS.replace("lift=0", "lift=40"))
    assert go(film, "stills") == 0 and states(film)["s2"] == "seen?"


CRASH = '''
import os, sys, signal
if not os.path.exists("crashed"):
    open("crashed", "w").close(); os.kill(os.getpid(), signal.SIGABRT)
'''


@pytest.mark.parametrize("verb", [("stills",), ("drafts",)])
def test_a_blender_that_crashes_before_its_first_frame_is_started_once_more(film, capfd, verb):
    """Blender 5.2 on a Mac ends now and then while it compiles its shaders; a second process draws the same frames."""
    (film / "work" / "draw.py").write_text(CRASH + DRAW.replace("LEVEL", "60"))
    shot(film, "s1")
    assert go(film, *verb) == 0
    assert "crashed" in capfd.readouterr().out


def test_a_script_with_an_error_is_not_started_twice(film):
    (film / "work" / "draw.py").write_text('open("starts", "a").write("x")\nraise SystemExit(1)')
    shot(film, "s1")
    assert go(film, "stills") == 1 and (film / "starts").read_text() == "x"


SIZED = '''
import os, sys
from PIL import Image, ImageDraw
A = dict(x.split("=", 1) for x in sys.argv[1:])
open("asked", "a").write("%(w)s %(n)s\\n" % A)
w = int(A["w"]); h = w * 9 // 16
for f in eval(A["frames"]):
    im = Image.new("RGB", (w, h), (20, 30, 28)); d = ImageDraw.Draw(im)
    if f >= 60: [d.rectangle((x, int(h * .85), x + 6, h), fill=(230, 230, 210)) for x in range(0, w, 14)]     # print under the caption
    im.save("%s/%04d.png" % (A["dir"], f))
'''


def sized(film, name, text=SIZED, frames=(0, 95), **more):
    (film / "work" / "sized.py").write_text(text)
    shot(film, name, command="%s work/sized.py w={width} n={samples} dir={out} frames=[{frames}]" % sys.executable,
         frames=list(frames), size="1280x720", code=["work/sized.py"], samples=24, **more)


def plan(film, cues, shots_):
    (film / "timeline.json").write_text(json.dumps({"fps": 24, "duration": 9, "lines": [
        {"id": "l%d" % i, "text": t, "start": a, "end": b} for i, (a, b, t) in enumerate(cues)]}))
    (film / "shot_plan.json").write_text(json.dumps({"fps": 24, "shots": [{"id": i, "start": a, "end": b} for i, a, b in shots_]}))


def test_drafts_are_small_rough_and_shown_with_the_real_captions(film, capsys):
    """The Bly film's captions were first seen over its shots in the finished rough cut: 11 of 28 lay on printed paper."""
    sized(film, "s1")
    plan(film, [(0.2, 2.0, "She sails alone."), (2.7, 3.8, "She waits for the ship.")], [("s1", 0, 4)])
    assert go(film, "drafts") == 1                                        # the second line stands on print
    said = capsys.readouterr().out
    assert "CAPTION HOME" in said and "waits for the ship" in said and "sails alone" not in said
    c = rq.shots(str(film))["s1"]
    there = sorted(os.listdir(os.path.dirname(c.frame(0, "draft"))))
    assert len(there) == 33 and there[-1] == "0095.png"                  # every third, and the last
    from PIL import Image
    assert Image.open(c.frame(0, "draft")).size == (640, 360) and (film / "asked").read_text().split() == ["640", "6"]
    assert (film / "design" / "drafts_1.jpg").is_file() and not frames(film, "s1")
    (film / "asked").unlink()
    go(film, "drafts")
    assert not (film / "asked").exists()                                  # what stands is not drawn again


def test_a_draft_that_was_not_drawn_leaves_no_older_picture_behind(film, capsys):
    """Two shots of the Bly film were not drawn and nothing said so: the rough cut showed their old frames."""
    sized(film, "s1")
    sized(film, "s2")
    plan(film, [], [("s1", 0, 4), ("s2", 4, 8)])
    assert go(film, "drafts") == 0
    (film / "work" / "sized.py").write_text("raise SystemExit(3)")
    c = rq.shots(str(film))["s1"]
    assert go(film, "drafts", "s1") == 1
    assert not os.path.exists(c.frame(0, "draft")) and "NOT DRAWN" in capsys.readouterr().out


def test_a_script_that_cannot_draw_small_is_told_what_its_command_needs(film, capsys):
    shot(film, "s1")
    (film / "renders" / "s1.json").write_text((film / "renders" / "s1.json").read_text())
    assert go(film, "drafts") == 0 and "{width}" in capsys.readouterr().out          # drawn, at full size, and said


TABLE = SHOTS.replace("def paint", 'TIMES = {"s1": 1, "s2": 2, "s3": 3}\nTIMES["s2"] = 4\ndef paint')


def test_a_line_that_sets_something_for_one_shot_is_that_shots(film):
    one_script(film, text=TABLE)
    assert go(film, "stills") == 0
    (film / "work" / "draw.py").write_text(TABLE.replace('TIMES["s2"] = 4', 'TIMES["s2"] = 5'))
    assert states(film) == {"s1": "seen?", "s2": "none", "s3": "seen?"}


def test_a_table_that_is_read_whole_belongs_to_every_shot(film):
    whole_table = TABLE.replace("im.paste((200", "im.paste((100 + sum(TIMES.values())")
    one_script(film, text=whole_table)
    assert go(film, "stills") == 0
    (film / "work" / "draw.py").write_text(whole_table.replace('"s2": 2', '"s2": 30').replace('"s3": 3', '"s3": 9'))
    assert set(states(film).values()) == {"none"}


def test_a_shot_whose_name_is_only_compared_is_not_used(film):
    """The Costco film's shared loop has `.18 if name == "s13" else .40`: that is in every key, s13's drawing is not."""
    asks = SHOTS.replace("return im\ndef s1", 'return im.copy() if A["shot"] == "s2" or A["shot"] in ("s2", "s9") else im\ndef s1')
    assert asks != SHOTS
    one_script(film, text=asks)
    assert go(film, "stills") == 0
    (film / "work" / "draw.py").write_text(asks.replace('GREY["s2"])', 'GREY["s2"], 9)'))
    assert states(film) == {"s1": "seen?", "s2": "none", "s3": "seen?"}


GRAIN = '''
import os, sys, time
import numpy as np
from PIL import Image
A = dict(x.split("=", 1) for x in sys.argv[1:])
n, need, boil = int(A["n"]), int(A["need"]), float(A.get("boil", 0))
open("asked", "a").write("%s %d\\n" % (A["shot"], n))
g = np.random.default_rng(1).normal(0, 14, (360, 640)); g[:, 320:] = 0
for f in eval(A["frames"]):
    time.sleep(n * 0.003)
    k = 1.0 if n >= need else 0.6                                          # too few: the denoiser wipes the grain
    a = 120 + g * k + (np.kron(np.random.default_rng(f).normal(0, boil, (18, 32)), np.ones((20, 20))) if n < need else 0)
    Image.fromarray(np.clip(np.stack([a, a, a], 2), 0, 255).astype("uint8")).resize((int(A["w"]), int(A["w"]) * 9 // 16)).save("%s/%04d.png" % (A["dir"], f))
'''


def grain(film, name, need, more="", frames=(0, 95)):
    (film / "work" / "grain.py").write_text(GRAIN)
    shot(film, name, command="%s work/grain.py shot=%s need=%d %s w={width} n={samples} dir={out} frames=[{frames}]" % (sys.executable, name, need, more),
         frames=list(frames), size="640x360", code=["work/grain.py"], samples=24)


def test_a_long_shot_is_tried_with_fewer_samples_and_keeps_what_it_needs(film, capsys):
    """The Bly film was begun at 24 samples a frame; 12 drew the same picture in two thirds of the time (2026-12-28)."""
    grain(film, "easy", need=1)
    grain(film, "half", need=12)
    grain(film, "hard", need=24)
    grain(film, "short", need=1, frames=(0, 9))
    assert go(film, "stills") == 0
    said = capsys.readouterr().out
    looks = {n: c.rec("look.json")["samples"] for n, c in rq.shots(str(film)).items()}
    assert looks == {"easy": 6, "half": 12, "hard": 24, "short": 24}       # ten frames are not worth a trial
    assert "easy: 6 samples draw the same picture as 24" in said and "less in all" in said
    (film / "asked").unlink()
    assert go(film, "run", "half") == 0
    assert set((film / "asked").read_text().split()) == {"half", "12"}   # the clip and its probe
    c = rq.shots(str(film))["half"]
    assert (bc.blocks(c.frame(c.look)) == bc.blocks(c.frame(c.look, "look"))).all()     # what the user saw is what the clip has


def test_fewer_samples_that_boil_on_a_plain_wall_are_not_taken(film):
    grain(film, "wall", need=24, more="boil=6")
    (film / "work" / "grain.py").write_text(GRAIN.replace("k = 1.0 if n >= need else 0.6", "k = 1.0"))
    assert go(film, "stills") == 0
    assert rq.shots(str(film))["wall"].rec("look.json")["samples"] == 24


def test_a_yes_that_stands_keeps_the_samples_and_costs_one_frame(film, capsys):
    grain(film, "half", need=12)
    assert go(film, "stills") == 0
    c = rq.shots(str(film))["half"]
    c.rec("look.json", ok=True)
    (film / "asked").unlink()
    (film / "work" / "grain.py").write_text(GRAIN + "\nunused = 1\n")
    assert go(film, "stills") == 0 and states(film)["half"] == "approved"
    assert (film / "asked").read_text() == "half 12\n" and rq.shots(str(film))["half"].rec("look.json")["samples"] == 12


def test_a_plate_that_the_page_moves_is_not_judged_for_captions_and_that_is_said(film, capsys):
    """s23 of the Bly film is one picture, larger than the frame, that the page travels over for six seconds."""
    for n, frames, size in (("s1", (0, 0), "1920x1080"), ("s2", (0, 3), "1280x720"), ("s3", (0, 0), "1280x720")):
        sized(film, n, text=SIZED.replace("f >= 60", "True"), frames=frames)
        p = film / "renders" / (n + ".json")
        p.write_text(json.dumps({**json.loads(p.read_text()), "size": size}))
    plan(film, [(0.2, 2.0, "She sails alone."), (4.2, 6, "She waits here."), (8.2, 9, "She is home.")], [("s1", 0, 4), ("s2", 4, 8), ("s3", 8, 12)])
    assert go(film, "drafts", "s1", "s2") == 0                              # larger than the frame; four numbered plates
    said = capsys.readouterr().out
    assert "CAPTION HOME" not in said and "animatic.py" in said and "s1, s2" in said
    assert go(film, "drafts", "s3") == 1 and "She is home" in capsys.readouterr().out      # a still that is simply held
    from PIL import Image
    assert Image.open(film / "design" / "drafts_1.jpg").width < 1300      # one frame is shown once


@pytest.mark.parametrize("verb", ["stills", "drafts"])
def test_a_nap_during_the_stills_or_the_drafts_is_said_too(film, capsys, monkeypatch, verb):
    """Two stills took 18 minutes while the lid was shut, and only `run` would have said so (2026-12-28)."""
    shot(film, "s1")
    real, jump = time.time, [0.0]

    def clock():
        jump[0] += 400
        return real() + jump[0]
    monkeypatch.setattr(time, "time", clock)
    assert go(film, verb) == 0 and "asleep" in capsys.readouterr().out


@pytest.mark.parametrize("line, theirs", [
    ('TIMES["s2"] = %d', True),
    ('TIMES["s2"], other = %d, 1', False),
    ('import types; world = types.SimpleNamespace(things={"s2": 0}); world.things["s2"] = %d', False),        # bpy.data.objects["s2"]: in every scene
    ('ROWS = COPY = {"s2": %d}', False),
])
def test_only_a_shots_own_entry_is_its_own(film, line, theirs):
    text = TABLE.replace('TIMES["s2"] = 4', line)
    one_script(film, text=text.replace("%d", "4"))
    a = {n: c.key for n, c in rq.shots(str(film)).items()}
    (film / "work" / "draw.py").write_text(text.replace("%d", "5"))
    b = {n: c.key for n, c in rq.shots(str(film)).items()}
    assert a["s2"] != b["s2"] and (a["s1"] == b["s1"]) == theirs


def test_a_soft_still_is_outlined_where_it_is_soft(film, capsys):
    import numpy as np
    from PIL import Image
    from scipy import ndimage as ndi
    rng = np.random.default_rng(1)
    a = np.full((1080, 1920), 6.0)
    a[:, 960:] = np.clip(110 + 30 * (lambda b: b / b.std())(ndi.gaussian_filter(rng.normal(size=(1080, 960)), 4)), 0, 255)   # soft, on the right
    Image.fromarray(np.stack([a] * 3, 2).astype("uint8")).save(film / "work" / "soft.png")
    (film / "work" / "draw.py").write_text('''
import shutil, sys
A = dict(x.split("=", 1) for x in sys.argv[1:])
for f in eval(A["frames"]): shutil.copy("work/soft.png", "%s/%04d.png" % (A["dir"], f))
''')
    shot(film, "s1", size="1920x1080")
    assert go(film, "stills") == 0
    said = capsys.readouterr().out
    assert "s1 SOFT" in said and "outlined" in said and "within x 5" in said
    sheet = np.asarray(Image.open(film / "design" / "final_stills_1.jpg").convert("RGB")).astype(int)
    red = (sheet[..., 0] > 180) & (sheet[..., 1] < 110) & (sheet[..., 2] < 110)
    assert red[40:, 480:958].any() and not red[40:, :470].any()
