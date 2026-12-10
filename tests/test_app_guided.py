"""A desktop app's steps recorded by the user (scripts/app_guided.py): the shot card they follow, the window found in
their take, and each step found in the footage — on synthetic takes with a known truth (the real check, the Numbers
tutorial take put on a desktop, is in the commit that added this)."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import app_guided as ag  # noqa: E402
import app_record as ar  # noqa: E402

SPEC = {"app": "Numbers", "window": [640, 480], "lead": 1.0, "tail": 1.0,
        "steps": [{"click": [300, 200], "label": "first cell"}, {"wait": 1.0},
                  {"click_text": "Save", "nth": 2}, {"wait": 0.6},
                  {"type": "abc", "cps": 10, "label": "a value"}, {"wait": 0.5},
                  {"click": [100, 400], "label": "deselect"}, {"wait": 0.6},
                  {"key": "return"}]}


# ── plan ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_shot_card_says_prep_recorder_and_every_step_in_order():
    card = ag.plan_card(SPEC, "/f/steps.json", "/f")
    for words in ("Do Not Disturb", "On Desktop", "Demo data only", "exactly 640 x 480 points",
                  "set size of front window to {640, 480}", "Cmd+Shift+5", "Record Selected Window",
                  "Show Mouse Clicks", "Microphone None", "ingest /f /f/steps.json"):
        assert words in card, words
    take = card.split("## The take")[1]
    order = ['Click "first cell" at (300, 200) pt', 'Click the words "Save" (the second one from the top)',
             'Type "abc" ("a value") at about 10 characters a second', 'Click "deselect" at (100, 400) pt',
             "Press return"]
    at = [take.index(o) for o in order]
    assert at == sorted(at)
    assert "(300, 200) pt from the window's top-left, middle." in take and "lower left" in take
    assert "Then hold 1.0 s" in take.split('"Save"')[0]            # the wait after a step is its hold


def test_a_menu_step_or_a_window_less_spec_is_refused_before_the_user_records():
    with pytest.raises(ag.IngestError, match="menu"):
        ag.plan_card(dict(SPEC, steps=[{"menu": ["Insert", "Chart"]}]), "s", "f")
    with pytest.raises(ag.IngestError, match="window"):
        ag.plan_card({"app": "Numbers", "steps": [{"click": [1, 2]}]}, "s", "f")


# ── the window ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _desk(h=700, w=1000, seed=1):
    rng = np.random.default_rng(seed)
    g = np.kron(rng.integers(60, 160, (h // 50 + 1, w // 50 + 1)), np.ones((50, 50)))[:h, :w]   # a blocky wallpaper
    return g.astype(np.float32)


def _window_px(w, h):
    win = np.full((h, w), 236.0, np.float32)
    win[:40] = 222.0                                                  # a toolbar
    win[0, :], win[-1, :], win[:, 0], win[:, -1] = 180.0, 180.0, 180.0, 180.0
    cw, ch = int(w * 0.34), int(h * 0.34)                            # a chart's frame with the window's proportions
    win[100:100 + ch, 150], win[100:100 + ch, 150 + cw] = 90.0, 90.0
    win[100, 150:150 + cw], win[100 + ch, 150:150 + cw] = 90.0, 90.0
    return win


def test_the_window_is_found_on_a_desktop_at_a_whole_scale_not_a_frame_inside_it():
    g = _desk()
    g[120:520, 150:750] = _window_px(600, 400)                       # a 300x200-point window at 2 px per point
    assert ag.find_window(g, [300, 200]) == [150, 120, 600, 400]
    alone = ag.find_window(_window_px(600, 400), [300, 200])         # (ingest takes a window-sized take whole)
    assert alone is None or alone[2] >= 596                           # never the chart's frame
    assert ag.whole_scale(600, 300) == 2 and ag.whole_scale(408, 300) is None


# ── the steps ──────────────────────────────────────────────────────────────────────────────────────────────────────
K = 0.5                      # analysis px per point: a 640x480-point window drawn 320x240


def _pointer(f, x, y):
    x, y = int(round(x * K)), int(round(y * K))
    f[y:y + 13, x:x + 9] = 20
    f[y:y + 13, x] = 250


def _take():
    """Frames (320x240, 30 fps) of SPEC done by a hand, and the frame each step really happened on."""
    frames, pos, truth = [], [40.0, 40.0], {}
    base = np.full((240, 320), 200, np.int16)
    base[20:30, 230:260] = 150                                       # "Save" (the second) lives near (500, 50) pt

    def show(n=1):
        for _ in range(n):
            f = base.copy()
            if pos is not None:
                _pointer(f, *pos)
            frames.append(f)

    def glide(to, n=20):
        a = list(pos)
        for i in range(1, n + 1):
            u = i / float(n)
            e = u * u * (3 - 2 * u)
            pos[:] = [a[0] + (to[0] - a[0]) * e, a[1] + (to[1] - a[1]) * e]
            show()
    show(30)
    glide([300, 200])
    show(3)
    base[150:210, 20:120] = 90                                       # the selection: the app answers
    truth["click"] = len(frames)
    show(30)
    glide([500, 50])
    show(3)
    base[10:40, 220:280] = 60
    truth["click_text"] = len(frames)
    show(25)
    pos = None                                                       # typing hides the pointer
    truth["type"] = len(frames)
    for i in range(3):
        base[120:126, 200 + 6 * i:204 + 6 * i] = 30
        show(3)
    truth["type_end"] = len(frames) - 3
    for i in range(20):                                              # the caret blinks where the typing stopped
        base[118:128, 220] = 30 if (i // 8) % 2 == 0 else 200
        show()
    base[200:230, 40:160] = 120                                      # a click with the pointer still hidden
    truth["hidden"] = len(frames)
    show(30)
    base[60:100, 20:300] = 170                                       # Return commits the value
    truth["key"] = len(frames)
    show(30)
    return frames, truth


def _footage(frames):
    return ag.Footage([[]] + [ag.changes(a, b) for a, b in zip(frames, frames[1:])], K)


def test_every_step_is_found_on_its_own_frame_and_a_blinking_caret_is_not_a_step():
    frames, truth = _take()
    asked = []

    def text_at(frame, text, nth):
        asked.append((frame, text, nth))
        return [500, 50]
    acts = ag.locate(SPEC, _footage(frames), text_at)
    got = {a["kind"] if a["label"] not in ("deselect",) else "hidden": a for a in acts}
    assert [a["kind"] for a in acts] == ["click", "click", "type", "click", "key"]
    assert abs(acts[0]["t"] * 30 - truth["click"]) <= 1 and acts[0]["found"] == "answer"
    assert abs(acts[1]["t"] * 30 - truth["click_text"]) <= 1 and (acts[1]["x"], acts[1]["y"]) == (500, 50)
    assert asked and asked[0][1:] == ("Save", 2) and asked[0][0] > truth["click"]      # read after the step before
    assert abs(acts[2]["t"] * 30 - truth["type"]) <= 1 and abs(acts[2]["t_end"] * 30 - truth["type_end"]) <= 1
    assert acts[2]["text"] == "abc"
    assert abs(got["hidden"]["t"] * 30 - truth["hidden"]) <= 1 and got["hidden"]["found"] == "answer, pointer hidden"
    assert abs(acts[4]["t"] * 30 - truth["key"]) <= 1 and acts[4]["key"] == "return"


def test_a_step_the_take_does_not_show_stops_ingest_and_names_it():
    frames, _ = _take()
    spec = dict(SPEC, steps=[SPEC["steps"][0], {"click": [600, 450], "label": "never done"}] + SPEC["steps"][1:])
    with pytest.raises(ag.IngestError, match=r"step 2 .*600, 450.* no pointer arrives"):
        ag.locate(spec, _footage(frames), lambda *a: [500, 50])


# ── a whole take, end to end ────────────────────────────────────────────────────────────────────────────────────────
def test_ingest_writes_what_app_record_writes_from_a_take_on_a_desktop(tmp_path):
    frames, truth = _take()
    desk = np.full((360, 480), 70, np.uint8)
    desk[::24, :] = 110                                              # a striped wallpaper
    movie = []
    for f in frames:
        big = np.kron(f, np.ones((2, 2))).astype(np.uint8)           # the take at 1 px per point: 640x480 -> crop
        d = np.kron(desk, np.ones((2, 2), np.uint8)).copy()           # 960x720 screen
        d[100:580, 160:800] = big
        d[100, 160:800] = d[579, 160:800] = 140
        d[100:580, 160] = d[100:580, 799] = 140
        movie.append(d)
    mov = str(tmp_path / "take.mov")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "960x720", "-r", "30",
                          "-i", "-", "-vf", "fps=60", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", mov],
                         stdin=subprocess.PIPE)
    p.communicate(b"".join(m.tobytes() for m in movie))
    assert p.returncode == 0
    spec = dict(SPEC, steps=[s for s in SPEC["steps"] if "click_text" not in s])
    rec = ag.ingest(str(tmp_path), spec, mov)
    out = tmp_path / "clips" / "rec"
    assert rec["source"]["crop"] == [160, 100, 640, 480] and rec["scale"] == 1.0
    assert {"fps", "n", "width", "height", "scale", "window", "app", "actions", "sync"} <= set(rec)
    assert set(rec) - set(ar.record_json("A", [0, 0, 1, 1], 1, (1, 1), 1, [], 0, 1)) == {"source"}
    assert json.load(open(out / "rec.json")) == rec
    assert (out / "poster.png").exists() and len(os.listdir(out / "frames")) == rec["n"]
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(out / "rec.mp4")],
                       capture_output=True, text=True).stdout.strip()
    assert r == "640,480,30/1"
    start = rec["source"]["start"]
    assert start == pytest.approx(truth["click"] / 30.0 - 1.0 - 0.7, abs=0.05)    # lead trimmed to the spec's
    first = rec["actions"][0]
    assert abs((first["t"] + start) * 30 - truth["click"]) <= 1 and (first["x"], first["y"]) == (300, 200)
    assert rec["actions"][-1]["kind"] == "key"
    assert abs((rec["actions"][-1]["t"] + start) * 30 - truth["key"]) <= 1
