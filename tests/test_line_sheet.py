"""line_sheet: every spoken line beside its settled picture, and a per-line verdict a reviewer fills; a CONTRADICTS
or a line left unjudged keeps the cut from the user (the Titanic animatic put the 711 saved on the sea under
"aboard", 2026-11-27)."""
import json
import os
import subprocess
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "line_sheet.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import line_sheet as ls  # noqa: E402

LINES = [{"id": "l01", "text": "The sea comes in.", "start": 0.0, "end": 1.0},
         {"id": "l02", "text": "海水一格一格灌进去。", "start": 1.0, "end": 3.0}]


def _ledger(*verdicts):
    return {"lines": [{"id": ln["id"], "text": ln["text"], "verdict": v, "why": w} for ln, (v, w) in zip(LINES, verdicts)]}


def test_each_spoken_line_is_judged_at_ninety_percent_and_a_pause_is_not_a_line():
    pause = {"id": "p01", "text": "", "start": 3.0, "end": 3.5}
    assert [(i, round(t, 2)) for i, t, _x in ls.line_times(LINES + [pause])] == [("l01", 0.9), ("l02", 2.8)]


def test_each_sentence_gets_its_own_settled_frame():
    # the Titanic animatic: the 711 saved sat on the sea under "aboard", the FIRST sentence; one frame at 90 % of the
    # whole line fell in "saved" and a fresh reviewer marked it SHOWS (2026-12-10)
    words = [{"w": w, "t": t} for w, t in (("Twenty-two", 10.0), ("hundred", 10.4), ("were", 10.8), ("aboard", 11.0),
                                           ("Seven", 12.0), ("hundred", 12.3), ("were", 12.7), ("saved", 13.0))]
    ln = {"id": "e4", "text": "Twenty-two hundred were aboard. Seven hundred were saved.", "start": 10.0, "end": 14.0,
          "words": words}
    got = [(i, round(t, 2), x) for i, t, x in ls.line_times([ln])]
    assert got == [("e4.1", 11.8, "Twenty-two hundred were aboard."), ("e4.2", 13.8, "Seven hundred were saved.")]
    # without words (or words that do not match the text), by each sentence's share of the characters
    ln.pop("words")
    assert [round(t, 2) for _i, t, _x in ls.line_times([ln])] == [round(10 + 0.9 * 4 * 26 / 47, 2),
                                                                     round(10 + 4 * 26 / 47 + 0.9 * 4 * 21 / 47, 2)]
    assert ls.sentences("1979年，深圳只有31万人。2025年，1824万。") == ["1979年，深圳只有31万人。", "2025年，1824万。"]
    assert ls.sentences("At 2.5 m. Then 10 ft") == ["At 2.5 m.", "Then 10 ft"]


def test_a_contradiction_or_an_unjudged_line_is_red_and_partly_is_a_note():
    probs, notes = ls.check(_ledger(("SHOWS", ""), ("PARTLY", "the rooms fill but not one at a time")), LINES)
    assert probs == [] and notes == ["l02 PARTLY: the rooms fill but not one at a time"]
    probs, _ = ls.check(_ledger(("SHOWS", ""), ("CONTRADICTS", "the water sprays out of the hull")), LINES)
    assert len(probs) == 1 and "l02 CONTRADICTS: the water sprays out of the hull" in probs[0]
    probs, _ = ls.check(_ledger(("", ""), ("NOT-SHOWN", "")), LINES)
    assert probs == ["l01: no verdict yet", "l02: NOT-SHOWN with no why"]
    probs, _ = ls.check(_ledger(("FINE", "")), LINES)
    assert "verdict 'FINE'" in probs[0] and probs[-1] == "l02: no verdict in the ledger"


def test_a_line_whose_words_changed_loses_its_verdict():
    old = _ledger(("SHOWS", ""), ("CONTRADICTS", "sprays out"))
    new = [dict(LINES[0]), dict(LINES[1], text="海水越过隔墙。")]
    probs, _ = ls.check(old, new)
    assert any("no longer says" in p for p in probs)
    merged = ls.merge(old, ls.line_times(new))
    assert merged[0]["verdict"] == "SHOWS" and merged[1]["verdict"] == "" and merged[1]["text"] == "海水越过隔墙。"


def test_the_sheet_and_ledger_from_a_video(tmp_path):
    d = tmp_path
    (d / "timeline.json").write_text(json.dumps({"duration": 3.0, "lines": LINES}, ensure_ascii=False))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180:d=1:r=10", "-f", "lavfi",
                    "-i", "color=c=blue:s=320x180:d=2:r=10", "-filter_complex", "[0][1]concat=n=2:v=1",
                    "-pix_fmt", "yuv420p", str(d / "final.mp4")], check=True)
    r = subprocess.run([sys.executable, SCRIPT, str(d)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert Image.open(d / "design" / "lines" / "l01.jpg").getpixel((160, 90))[0] > 200, "l01 at 0.9 s: red"
    assert Image.open(d / "design" / "lines" / "l02.jpg").getpixel((160, 90))[2] > 200, "l02 at 2.8 s: blue"
    assert (d / "design" / "lines" / "sheet_01.jpg").is_file()
    led = json.loads((d / "design" / "line_ledger.json").read_text())
    assert [e["verdict"] for e in led["lines"]] == ["", ""]
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--check"], capture_output=True, text=True)
    assert r.returncode == 1 and "no verdict yet" in r.stdout
    for e in led["lines"]:
        e["verdict"] = "SHOWS"
    (d / "design" / "line_ledger.json").write_text(json.dumps(led, ensure_ascii=False))
    r = subprocess.run([sys.executable, SCRIPT, str(d)], capture_output=True, text=True, timeout=120)   # a rerun keeps them
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--check"], capture_output=True, text=True)
    assert r.returncode == 0 and "[line_sheet] OK" in r.stdout, r.stdout


def test_a_line_whose_picture_changed_loses_its_verdict_and_a_changed_film_is_red(tmp_path):
    """The words stayed and the shot was drawn anew: SHOWS stood over a picture nobody had judged (audit, 2026-12-29)."""
    d = tmp_path

    def cut(second):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180:d=1:r=10", "-f", "lavfi",
                        "-i", "color=c=%s:s=320x180:d=2:r=10" % second, "-filter_complex", "[0][1]concat=n=2:v=1",
                        "-pix_fmt", "yuv420p", str(d / "final.mp4")], check=True)
    run = lambda *a: subprocess.run([sys.executable, SCRIPT, str(d), *a], capture_output=True, text=True, timeout=120)  # noqa: E731
    (d / "timeline.json").write_text(json.dumps({"duration": 3.0, "lines": LINES}, ensure_ascii=False))
    cut("blue")
    assert run().returncode == 0
    p = d / "design" / "line_ledger.json"
    led = json.loads(p.read_text())
    for e in led["lines"]:
        e["verdict"] = "SHOWS"
    p.write_text(json.dumps(led, ensure_ascii=False))
    assert run("--check").returncode == 0
    cut("yellow")
    r = run("--check")
    assert r.returncode == 1 and "final.mp4 changed since these pictures were taken" in r.stdout, r.stdout
    assert run().returncode == 0
    assert [e["verdict"] for e in json.loads(p.read_text())["lines"]] == ["SHOWS", ""]
