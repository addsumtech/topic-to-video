import pedagogy_qa as pq


def _plan(beats, assumed_known=None):
    return {"meta": {"assumed_known": assumed_known or []}, "beats": beats}


def test_concept_used_before_introduced_is_error():
    r = pq.evaluate(_plan([
        {"index": 1, "stage": "hook", "introduces": None, "builds_on": []},
        {"index": 2, "stage": "build", "introduces": "gradient descent", "builds_on": ["loss function"]},
    ]))
    assert not r["ok"] and any("before it is introduced" in e for e in r["errors"])


def test_prerequisite_satisfied_ok():
    r = pq.evaluate(_plan([
        {"index": 1, "stage": "ground", "introduces": "loss function", "builds_on": []},
        {"index": 2, "stage": "build", "introduces": "gradient descent", "builds_on": ["loss function"]},
        {"index": 3, "stage": "why", "introduces": None, "builds_on": ["gradient descent"]},
    ]))
    assert r["ok"] and not r["errors"]


def test_assumed_known_satisfies_dependency():
    r = pq.evaluate(_plan([{"index": 1, "stage": "build", "introduces": "x", "builds_on": ["algebra"]}],
                          assumed_known=["algebra"]))
    assert r["ok"]


def test_introduces_list_warns():
    r = pq.evaluate(_plan([{"index": 1, "stage": "build", "introduces": ["a", "b"], "builds_on": []}]))
    assert any("`introduces` is a list" in w for w in r["warnings"])


def test_no_ground_before_first_build_warns():
    r = pq.evaluate(_plan([
        {"index": 1, "stage": "hook", "introduces": None, "builds_on": []},
        {"index": 2, "stage": "build", "introduces": "x", "builds_on": []},
    ]))
    assert any("no `ground`" in w for w in r["warnings"])


def test_build_without_following_why_warns():
    r = pq.evaluate(_plan([
        {"index": 1, "stage": "ground", "introduces": "a", "builds_on": []},
        {"index": 2, "stage": "build", "introduces": "b", "builds_on": ["a"]},
        {"index": 3, "stage": "build", "introduces": "c", "builds_on": ["b"]},
        {"index": 4, "stage": "build", "introduces": "d", "builds_on": ["c"]},
    ]))
    assert any("followed within one beat by a `why`" in w for w in r["warnings"])


def test_check_noops_without_file(tmp_path):
    r = pq.check(str(tmp_path))
    assert r["ok"] and r.get("skipped")


def test_article_and_hyphen_variants_not_false_flagged():
    # 'the Fourier transform' introduces == 'Fourier transform' builds_on; 'k-space' == 'k space'
    r = pq.evaluate(_plan([
        {"index": 1, "stage": "ground", "introduces": "the Fourier transform", "builds_on": []},
        {"index": 2, "stage": "ground", "introduces": "k-space", "builds_on": []},
        {"index": 3, "stage": "build", "introduces": "reconstruction", "builds_on": ["Fourier transform", "k space"]},
    ]))
    assert r["ok"] and not r["errors"]


def test_a_build_beat_that_lands_its_own_consequence_is_not_flagged():
    # one page that reveals the idea and then its implication scaffolds BETTER than splitting the
    # two across pages — but `stage` is one label and cannot say so. Reading only the tag would
    # flag precisely the beats that teach best.
    plan = {"beats": [
        {"stage": "ground", "introduces": "the window", "builds_on": []},
        {"stage": "build", "introduces": "CLAUDE.md", "builds_on": ["the window"],
         "points": ["it is read every session", "so you stop re-explaining the project"]},
        {"stage": "build", "introduces": "skills", "builds_on": ["CLAUDE.md"],
         "lands_within": True},
        {"stage": "land", "introduces": None, "builds_on": ["skills"]},
    ]}
    r = pq.evaluate(plan)
    assert r["ok"] is True
    assert not any("not followed within one beat" in w for w in r["warnings"]), r["warnings"]


def test_a_build_beat_with_a_single_point_still_needs_a_follow_up():
    # the escape hatch must not become a way to silence the check: one point is not a landing
    plan = {"beats": [
        {"stage": "ground", "introduces": "the window", "builds_on": []},
        {"stage": "build", "introduces": "CLAUDE.md", "builds_on": ["the window"],
         "points": ["it is read every session"]},
        {"stage": "build", "introduces": "skills", "builds_on": ["CLAUDE.md"]},
        {"stage": "build", "introduces": "hooks", "builds_on": ["skills"]},
    ]}
    r = pq.evaluate(plan)
    assert any("not followed within one beat" in w for w in r["warnings"])


def test_a_sentence_introduced_and_a_label_built_on_is_still_an_error_but_names_the_match():
    # the skill's own jev-html plan: `introduces` written as a sentence, `builds_on` as a label — exact naming is the
    # contract (containment is not identity), so it stays an ERROR, and the message puts the two spellings together
    plan = {"beats": [
        {"stage": "ground", "introduces": "Jev exists and is going viral for NOT talking", "builds_on": []},
        {"stage": "build", "introduces": "typed answers", "builds_on": ["Jev exists"], "lands_within": True},
        {"stage": "land", "introduces": None, "builds_on": ["parallel scoring"]},
    ]}
    r = pq.evaluate(plan)
    assert r["ok"] is False
    near = [e for e in r["errors"] if "'Jev exists'" in e]
    assert near and "beat 1, introduces 'Jev exists and is going viral for NOT talking'" in near[0], r["errors"]
    far = [e for e in r["errors"] if "'parallel scoring'" in e]
    assert far and "contains it" not in far[0], "no near match, no hint"


def test_the_script_that_ships_is_held_to_the_plan(tmp_path):
    """pedagogy_qa read only the plan (QR / LLM benches, 2026-12-18): a concept the plan teaches but the script never
    says (定位图形 renamed 定位标记 in the script only), and a voiced length far off the plan's, went unsaid."""
    import json
    import pedagogy_qa as pq
    plan = {"assumed_known": [], "beats": [
        {"stage": "ground", "introduces": "码字", "builds_on": [], "est_seconds": 30},
        {"stage": "why", "introduces": "定位图形", "builds_on": ["码字"], "est_seconds": 30}]}
    (tmp_path / "content_plan.json").write_text(json.dumps(plan, ensure_ascii=False))
    (tmp_path / "script.json").write_text(json.dumps({"sequences": [{"lines": [
        {"id": "l1", "text": "每个码字八个模块。"}, {"id": "l2", "text": "三个定位标记先被找到。"}]}]}, ensure_ascii=False))
    (tmp_path / "timeline.json").write_text(json.dumps({"duration": 86.0}))
    w = pq.check(str(tmp_path))["warnings"]
    assert any("定位图形" in x and "码字" not in x.split("never says")[1] for x in w), w
    assert any("86 s against the plan's 60 s" in x for x in w), w
    (tmp_path / "script.json").write_text(json.dumps({"sequences": [{"lines": [
        {"id": "l1", "text": "每个码字八个模块。"}, {"id": "l2", "text": "三个定位图形先被找到。"}]}]}, ensure_ascii=False))
    (tmp_path / "timeline.json").write_text(json.dumps({"duration": 64.0}))
    assert not pq.check(str(tmp_path))["warnings"]


def test_a_mistyped_folder_is_refused_not_passed():
    import os
    import subprocess
    import sys
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "pedagogy_qa.py")
    r = subprocess.run([sys.executable, script, "/no/such/film"], capture_output=True, text=True)
    assert r.returncode == 2 and "no folder" in r.stderr, r.stdout + r.stderr
