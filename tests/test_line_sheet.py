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
