"""The user's profile (scripts/user_profile.py): no file is no profile, a broken file is an error, one film is not a
habit, two agreeing films of a purpose are, a default the user SAID is never overwritten by inference."""
import json

import pytest

import user_profile as up


def _film(root, name, purpose="teach", language="en", seconds=100.0, voice="edge:en-US-AvaNeural", music=None):
    d = root / name
    (d / "audio").mkdir(parents=True)
    (d / "content_plan.json").write_text(json.dumps({"purpose": purpose}))
    (d / "script.json").write_text(json.dumps({"language": language, "voice": voice}))
    (d / "timeline.json").write_text(json.dumps({"duration": seconds}))
    (d / "audio" / "mix.mix.json").write_text(json.dumps({"music": music}))
    (d / "audio" / "voice.wav").write_bytes(b"")
    return str(d)


@pytest.fixture
def prof(tmp_path, monkeypatch):
    p = tmp_path / "profile.json"
    monkeypatch.setenv("TTV_PROFILE", str(p))
    return p


def test_no_file_is_no_profile_and_assumes_nothing(prof):
    assert up.brief() == ["[profile] none yet — run the intake as usual; nothing is assumed about this user."]
    assert not prof.exists()


def test_a_broken_file_is_an_error_never_empty(prof):
    prof.write_text("{not json")
    with pytest.raises(up.ProfileError):
        up.brief()
    with pytest.raises(up.ProfileError):
        up.record(_film(prof.parent, "a"))
    assert prof.read_text() == "{not json"
    assert up.main(["brief"]) == 1


def test_one_film_is_not_a_habit_two_agreeing_are(prof):
    up.record(_film(prof.parent, "a"))
    assert up.load()["defaults"] == {}
    up.record(_film(prof.parent, "b", seconds=110))
    d = up.load()["defaults"]["teach"]
    assert d["language"]["value"] == "en" and d["language"]["from"] == ["a", "b"]
    assert d["music"]["value"] == "none" and d["length"]["value"] == "1-2 minutes"
    up.record(_film(prof.parent, "c", language="zh"))
    d = up.load()["defaults"]["teach"]
    assert "language" not in d and d["voice"]["value"] == "edge:en-US-AvaNeural"


def test_purposes_are_kept_apart(prof):
    up.record(_film(prof.parent, "t", purpose="teach", music=None))
    up.record(_film(prof.parent, "p1", purpose="promo", music="score.wav", seconds=30))
    up.record(_film(prof.parent, "p2", purpose="promo", music="score.wav", seconds=30))
    d = up.load()["defaults"]
    assert "teach" not in d and d["promo"]["music"]["value"] == "score"
    assert d["promo"]["length"]["value"] == "short promo (30 s)"


def test_a_said_default_outlives_inference(prof):
    up.set_entry("default", "language", "zh", "以后都用中文", purpose="teach")
    up.record(_film(prof.parent, "a"))
    up.record(_film(prof.parent, "b"))
    assert up.load()["defaults"]["teach"]["language"] == {**up.load()["defaults"]["teach"]["language"], "value": "zh"}
    assert any('you said "以后都用中文"' in line for line in up.brief())


def test_unknown_fields_are_left_out_never_guessed(prof):
    d = prof.parent / "bare"
    d.mkdir()
    line = up.record(str(d))
    assert set(line) == {"film", "date"}
    assert any(s.endswith("bare") for s in up.brief())


def test_a_redelivery_replaces_its_line_and_ten_are_kept(prof):
    for i in range(12):
        up.record(_film(prof.parent, "f%02d" % i))
    up.record(str(prof.parent / "f11"))
    names = [f["film"] for f in up.load()["films"]]
    assert names == ["f%02d" % i for i in range(2, 12)]


def test_rows_need_the_users_words_and_respect_caps(prof):
    with pytest.raises(ValueError):
        up.set_entry("dial", "pace", "brisk", "")
    with pytest.raises(ValueError):
        up.set_entry("default", "font", "x", "said")
    for i in range(10):
        up.set_entry("dial", "d%d" % i, "v", "said")
    up.set_entry("dial", "d0", "w", "said again")            # replacing a row is always allowed
    with pytest.raises(ValueError):
        up.set_entry("dial", "d10", "v", "said")
    up.forget("dial", "d0")
    assert "d0" not in up.load()["dials"]


def test_the_look_approved_at_checkpoint_2_is_offered_first_for_that_purpose(prof):
    up.set_entry("default", "look", "sci_viz", "go with this concept", purpose="teach")
    assert any(line.startswith("  default · teach · look: sci_viz") for line in up.brief())
    up.set_entry("default", "look", "cinematic_product", "this one", purpose="promo")
    assert up.load()["defaults"]["teach"]["look"]["value"] == "sci_viz"
    d = _film(prof.parent, "a", purpose="promo")
    with open(d + "/shot_plan.json", "w") as fh:
        json.dump({"look_kit": {"id": "cinematic_product", "presets": ["low_key"]}}, fh)
    assert up.record(d)["look"] == "cinematic_product"
    assert any("look: cinematic_product" in line for line in up.brief())
