"""review_sheet — the delivered film at 30/60/90 % of every beat and its two ends, for the eye (2026-11-12)."""
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import critic_ledger as cl  # noqa: E402
import review_sheet as rs  # noqa: E402


@pytest.fixture
def film(tmp_path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=4",
                    "-pix_fmt", "yuv420p", str(tmp_path / "out.mp4")], check=True)
    (tmp_path / "storyboard.json").write_text(json.dumps({"meta": {}, "slides": [
        {"shot": "A", "duration": 2.0}, {"shot": "B", "duration": 2.0}]}))
    return tmp_path


def test_every_beat_gets_three_frames_and_the_film_its_ends(film):
    idx = rs.build(str(film))
    assert [r["beat"] for r in idx["rows"]] == [1, 2]
    assert all(len(r["seconds"]) == 3 for r in idx["rows"])
    a, b = idx["rows"][0]["seconds"][0], idx["rows"][0]["seconds"][-1]
    assert 0.3 <= a < b <= 2.0, idx["rows"][0]
    assert len(idx["sheets"]) == 1 and os.path.isfile(idx["sheets"][0]) and os.path.isfile(idx["ends"])


def test_the_label_is_never_drawn_on_a_frame(film):
    """A label inside a frame hid a title (read as a cut word) and a long caption's last words: it has its own strip."""
    from PIL import Image
    idx = rs.build(str(film))
    sheet = Image.open(idx["sheets"][0])
    h = round(rs.CELL_W * 180 / 320)
    assert sheet.height == 2 * (h + rs.LABEL_H + 4)


def test_it_is_an_advisory_delivery_gate_on_both_tiers():
    for tier in ("remotion", "html"):
        rows = [g for g in cl.DELIVERY_GATES[tier] if g[1] == "review_sheet.py"]
        assert len(rows) == 1 and rows[0][4] is False, tier


def test_a_director_film_gets_a_row_per_shot_with_its_opening(tmp_path):
    """The Airbnb film opened a phone out of focus for 1.2 s; a sheet of settled frames never showed it (2026-11-25)."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=4",
                    "-pix_fmt", "yuv420p", str(tmp_path / "final.mp4")], check=True)
    (tmp_path / "shot_plan.json").write_text(json.dumps({"shots": [
        {"id": "s01", "start": 0.0, "end": 3.0, "sequence": "hook", "framing": "wide"},
        {"id": "s02", "start": 3.0, "end": 3.8, "sequence": "hook", "framing": "close"}]}))
    idx = rs.build(str(tmp_path))
    assert idx["video"].endswith("final.mp4")
    assert [r["seconds"] for r in idx["rows"]] == [[0.3, 1.5, 2.7], [3.2, 3.4, 3.7]]   # a short shot opens at 25 %
    assert "s01" in idx["rows"][0]["label"] and "hook · wide" in idx["rows"][0]["label"]
    assert rs.main([str(tmp_path)]) == 0


def test_a_director_film_gets_every_shot_at_full_size(tmp_path):
    """Titanic 2026-11-27: stepped deck lines and a smeared band hid in sheet cells a third of the frame's size."""
    from PIL import Image
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=4",
                    "-pix_fmt", "yuv420p", str(tmp_path / "final.mp4")], check=True)
    (tmp_path / "shot_plan.json").write_text(json.dumps({"shots": [
        {"id": "s01", "start": 0.0, "end": 2.0}, {"id": "s02", "start": 2.0, "end": 4.0}]}))
    idx = rs.build(str(tmp_path))
    assert [os.path.basename(p) for p in idx["full"]] == ["s01.jpg", "s02.jpg"]
    assert all(Image.open(p).size == (1280, 720) for p in idx["full"]), "the film's own size, not a sheet cell"


def test_a_deleted_shots_picture_does_not_stay_among_the_new_ones(tmp_path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=4",
                    "-pix_fmt", "yuv420p", str(tmp_path / "final.mp4")], check=True)
    plan = lambda *ids: (tmp_path / "shot_plan.json").write_text(json.dumps({"shots": [                # noqa: E731
        {"id": s, "start": 4.0 * i / len(ids), "end": 4.0 * (i + 1) / len(ids)} for i, s in enumerate(ids)]}))
    plan("s01", "s02", "s03")
    rs.build(str(tmp_path))
    (tmp_path / "_review" / "full" / "mine.jpg").write_bytes(b"x")                  # not this tool's: left alone
    plan("s01", "s03")
    rs.build(str(tmp_path))
    assert sorted(os.listdir(tmp_path / "_review" / "full")) == ["mine.jpg", "s01.jpg", "s03.jpg"]
