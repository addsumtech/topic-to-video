"""register_qa: the content plan says what the film is about, the shot plan its register and why; a real subject must
show its real, sourced pictures over most of the film, measured on the page (Shenzhen v1, 2026-11-20: a real city as
a clay diorama, carrying three credited photographs: a check for ANY real picture passed it)."""
import json
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import register_qa as rq  # noqa: E402

PLAN = {"register": "documentary", "register_why": "a real city's history: its real photographs and maps"}
SHOTS = [{"id": "s01", "start": 0, "end": 6}, {"id": "s02", "start": 6, "end": 8}, {"id": "s03", "start": 8, "end": 10}]


def test_the_subject_and_the_register_must_be_written():
    assert any("`subject` is None" in p for p in rq.evaluate({}, PLAN))
    assert any("`subject` is 'city'" in p for p in rq.evaluate({"subject": "city"}, PLAN))
    assert any("needs `register`" in p for p in rq.evaluate({"subject": "real"}, {"register": "documentary"}))
    assert rq.evaluate({"subject": "mechanism"}, PLAN) == []


def test_a_real_subject_needs_half_its_time_on_real_pictures_and_other_subjects_are_not_measured():
    assert rq.evaluate({"subject": "real"}, PLAN, share=0.5) == []
    red = rq.evaluate({"subject": "real"}, PLAN, share=0.06)
    assert len(red) == 1 and "in only 6 %" in red[0]
    for subject in ("mechanism", "product", "story"):
        assert rq.evaluate({"subject": subject}, PLAN, share=0.0) == []
    assert rq.evaluate({"subject": "real"}, PLAN, share=None) == []        # not measured (no page): declarations only


def test_the_share_weighs_each_shot_by_its_time_and_counts_only_large_real_pictures():
    real = lambda u: u.startswith("real")   # noqa: E731
    seen = {"s01": [{"real.jpg": 0.9}] * 3,                                   # 6 s, every capture
            "s02": [{"real.jpg": 0.1}, {"own.png": 1.0}, {}],                 # an inset and a render: none
            "s03": [{"real.jpg": 0.3}, {}, {}]}                               # 2 s, one capture in three
    assert abs(rq.real_share(SHOTS, seen, real) - (6 + 2 / 3) / 10) < 1e-9
    # a shot with its own board is not captured: it is left out of the time, not counted as showing nothing
    assert rq.real_share(SHOTS, {"s01": [{"real.jpg": 0.9}] * 3}, real) == 1.0
    assert rq.real_share(SHOTS, {}, real) is None


def test_a_picture_is_real_only_with_a_record(tmp_path):
    d = str(tmp_path)
    (tmp_path / "img").mkdir()
    for n in ("a.jpg", "crop.jpg", "gen.jpg", "bare.jpg"):
        Image.new("RGB", (8, 8)).save(tmp_path / "img" / n)
    (tmp_path / "img" / "a.jpg.json").write_text(json.dumps({"license": "CC BY 4.0", "source": "https://x/a"}))
    (tmp_path / "images_ok.json").write_text(json.dumps({"img/crop.jpg": {"from": "img/a.jpg"},
                                                         "img/gen.jpg": {"generated": "atmosphere"}}))
    decl = json.load(open(tmp_path / "images_ok.json"))
    assert rq.is_real(d, "img/a.jpg", decl) and rq.is_real(d, "img/crop.jpg", decl)
    assert not rq.is_real(d, "img/gen.jpg", decl) and not rq.is_real(d, "img/bare.jpg", decl)
    assert rq.is_real(d, rq.GEO_MAP, decl)
    assert rq.rel_path("http://127.0.0.1:5555/img/a%20b.jpg") == "img/a b.jpg"
    assert rq.rel_path("data:image/png;base64,xx") is None


def test_check_reads_the_content_plan_beside_the_shot_plan(tmp_path):
    (tmp_path / "content_plan.json").write_text(json.dumps({"subject": "real"}))
    (tmp_path / "img").mkdir()
    Image.new("RGB", (8, 8)).save(tmp_path / "img" / "a.jpg")
    (tmp_path / "img" / "a.jpg.json").write_text(json.dumps({"license": "Public domain", "source": "https://x/a"}))
    url = "http://127.0.0.1:1/img/a.jpg"
    probs, share, per = rq.check(str(tmp_path), PLAN, SHOTS, {"s01": [{url: 1.0}] * 3, "s02": [{}] * 3, "s03": [{}] * 3})
    assert share == 0.6 and probs == [] and per == {"s01": "3/3", "s02": "0/3", "s03": "0/3"}
    probs, share, _ = rq.check(str(tmp_path), PLAN, SHOTS, {"s01": [{}] * 3, "s02": [{url: 1.0}] * 3, "s03": [{}] * 3})
    assert share == 0.2 and len(probs) == 1
