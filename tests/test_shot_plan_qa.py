"""shot_plan_qa: the craft plan is checked before a frame is built — features mapped, each technique the hero once,
a full opening arc, a closing hold, no bare cuts, one motion voice, shots tiling the film."""
import copy
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import shot_plan_qa as sq  # noqa: E402

GOOD = {
    "kind": "product",
    "motion_voice": {"preset": "trusted", "main_frames": 21, "easing": "cubic-bezier(0,0,0.2,1)", "overshoot": 1.0},
    "features": ["One sentence in", "Finished files out"],
    "type": {"display": "Inter", "text": "Inter", "why": "the product's own interface face"},
    "signature": {"idea": "the prompt line deals out the finished files", "shot": "s02"},
    "moments": [
        {"thing": "the prompt line", "from": "a typed sentence", "to": "the task's title", "why": "the sentence IS the task", "shot": "s01"},
        {"thing": "the task row", "from": "running", "to": "done, its files dealt out", "why": "done means files", "shot": "s02"},
        {"thing": "the send button", "from": "a control", "to": "the logo's mark", "why": "what you used is the brand", "shot": "s03"}],
    "shots": [
        {"id": "s01", "start": 0, "end": 4.0, "job": "open", "technique": "spotlight-hero", "hero": True,
         "features": ["One sentence in"], "seam_out": "travel"},
        {"id": "s02", "start": 4.0, "end": 9.0, "job": "demo", "technique": "cursor-tour", "hero": True,
         "features": ["Finished files out"], "seam_out": "flash"},
        {"id": "s03", "start": 9.0, "end": 12.0, "job": "close", "technique": "ui-to-brand", "hero": True,
         "hold": 1.2, "seam_out": "end"},
    ],
}


def _with(**changes):
    p = copy.deepcopy(GOOD)
    for k, v in changes.items():
        p[k] = v
    return p


def test_a_sound_plan_passes():
    assert sq.evaluate(GOOD) == ([], [])


def test_a_face_nobody_chose_is_said():
    """The Nellie Bly trial (2026-12-27) set 1889 in a modern grotesque with no reason written, and nothing asked."""
    for ty in (None, {"display": "Archivo"}, {"why": "it is neutral"}):
        err, warn = sq.evaluate(_with(type=ty))
        assert err == [] and [w for w in warn if "a face nobody chose" in w], ty


def test_an_unmapped_feature_is_a_hole():
    err, _ = sq.evaluate(_with(features=GOOD["features"] + ["Runs on a schedule"]))
    assert any("Runs on a schedule" in e for e in err)


def test_a_technique_is_the_hero_once():
    p = copy.deepcopy(GOOD)
    p["shots"][1]["technique"] = "spotlight-hero"
    err, _ = sq.evaluate(p)
    assert any("each technique is the star once" in e for e in err)


def test_short_opening_and_missing_closing_hold():
    p = copy.deepcopy(GOOD)
    p["shots"][0]["end"] = 2.0
    p["shots"][1]["start"] = 2.0
    p["shots"][2]["hold"] = 0.4
    err, _ = sq.evaluate(p)
    assert any("at least 3 s" in e for e in err) and any("at least 1 s" in e for e in err)


def test_bare_cut_and_unknown_seam():
    p = copy.deepcopy(GOOD)
    p["shots"][0]["seam_out"] = "cut"
    p["shots"][1]["seam_out"] = "dissolve-ish"
    err, _ = sq.evaluate(p)
    assert any("bare" in e for e in err) and any("dissolve-ish" in e for e in err)


def test_gaps_and_overlaps_and_no_voice():
    p = copy.deepcopy(GOOD)
    p["shots"][1]["start"] = 4.5
    p["motion_voice"] = {}
    err, _ = sq.evaluate(p)
    assert any("no gap or overlap" in e for e in err) and any("motion voice" in e for e in err)


def test_explainers_need_no_feature_list_and_sameness_warns():
    p = copy.deepcopy(GOOD)
    p["kind"], p["features"] = "explainer", []
    p["shots"][1]["job"], p["shots"][1]["technique"] = "open", "spotlight-hero"
    p["shots"][1]["hero"] = False
    err, warn = sq.evaluate(p)
    assert err == [] and any("same job and technique" in w for w in warn)


def test_a_film_needs_its_own_signature_idea():
    err, _ = sq.evaluate(_with(signature={}))
    assert any("signature idea" in e for e in err)
    err, _ = sq.evaluate(_with(signature={"idea": "x", "shot": "s99"}))
    assert any("s99" in e for e in err)


def test_cli(tmp_path):
    (tmp_path / "shot_plan.json").write_text(json.dumps(GOOD))
    assert sq.main([str(tmp_path)]) == 0
    assert sq.main([str(tmp_path / "missing")]) == 2


def test_clever_moments_are_required_and_placed():
    err, _ = sq.evaluate(_with(moments=GOOD["moments"][:2]))
    assert any("2 clever moment(s)" in e for e in err)
    bad = copy.deepcopy(GOOD["moments"])
    bad[0]["why"] = ""
    bad[1]["shot"] = "s09"
    err, _ = sq.evaluate(_with(moments=bad))
    assert any("moment 1: no why" in e for e in err) and any("moment 2 is placed in shot 's09'" in e for e in err)


def _covered(framings=("wide", "close"), seqs=("a", "a")):
    """GOOD with s01 split into two framings of one sequence joined by a straight cut (references/shot-language.md)."""
    p = copy.deepcopy(GOOD)
    s01 = p["shots"][0]
    p["shots"][0:1] = [dict(s01, id="s01", end=2.4, seam_out="cut", framing=framings[0], sequence=seqs[0]),
                       dict(s01, id="s01b", start=2.4, hero=False, framing=framings[1], sequence=seqs[1])]
    return p


def test_a_straight_cut_inside_one_sequence_is_coverage_not_a_bare_cut():
    err, warn = sq.evaluate(_covered())
    assert err == [] and warn == [], (err, warn)


def test_a_clean_cut_to_the_next_sequence_is_a_choice_but_a_product_film_carries_its_scenes():
    """The designer is told to "carry something across or cut clean" between sequences; the plan check called every such
    cut an error, so the instruction could not be followed (audit, 2026-12-29)."""
    p = _covered(framings=("wide", "wide"), seqs=("a", "b"))
    assert p["kind"] == "product" and any("bare" in e for e in sq.evaluate(p)[0])
    p["kind"] = "explainer"
    err, warn = sq.evaluate(p)
    assert not any("bare" in e for e in err) and not any("jump cut" in w for w in warn), (err, warn)


def test_a_straight_cut_between_shots_of_no_named_sequence_is_still_bare():
    err, _ = sq.evaluate(_covered(seqs=("", "")))
    assert any("bare" in e for e in err)


def test_the_opening_arc_is_its_whole_first_sequence():
    # 2.4 s + 1.6 s of one opening sequence is a 4 s arc; an unsequenced 2.4 s opener is still too short
    err, _ = sq.evaluate(_covered())
    assert not any("at least 3 s" in e for e in err)
    p = copy.deepcopy(GOOD)
    p["shots"][0]["end"], p["shots"][1]["start"] = 2.4, 2.4
    err, _ = sq.evaluate(p)
    assert any("at least 3 s" in e for e in err)


def test_framing_is_checked_and_a_same_size_straight_cut_warns_as_a_jump_cut():
    err, _ = sq.evaluate(_covered(framings=("wide", "extreme")))
    assert any("framing" in e and "extreme" in e for e in err)
    err, warn = sq.evaluate(_covered(framings=("close", "close")))
    assert err == [] and any("jump cut" in w for w in warn)


def test_coverage_of_one_technique_at_two_framings_is_not_sameness():
    # s01 and s01b share job and technique on purpose; the framing change is what makes them two shots
    _, warn = sq.evaluate(_covered())
    assert not any("same job and technique" in w for w in warn)


# --- photoreal shots: the `cine` spec (references/3d-engines.md, "Photoreal shots"; the Astra trial, 2026-12-13) ---
def _cine():
    return {"reference": [{"path": "input/ref_a.jpg", "purpose": "material"},
                          {"path": "input/ref_b.jpg", "purpose": "light"}],
            "scale": {"hero_m": 40, "camera_height_m": 1.6},
            "camera": {"sensor": "Super 35", "focal_mm": 35, "aperture": 4, "focus_m": 12, "shutter_deg": 180,
                       "move": "slow push 0.3 m/s"},
            "light": {"key": "sun 8 deg", "key_K": 5600, "fill": "earthshine"},
            "detail": {"near": "rocks 5-50 cm", "mid": "craters", "far": "ridge silhouette"},
            "wear": ["dust in crevices"], "variation": "power-law sizes, clustered", "optics": "f/4 DoF, AgX",
            "budget": {"seconds_per_frame": 20, "stills": [130, 200]}}


def _photoreal(tmp_path, cine=None):
    (tmp_path / "input").mkdir(exist_ok=True)
    for n in ("ref_a.jpg", "ref_b.jpg"):
        (tmp_path / "input" / n).write_bytes(b"x")
    p = copy.deepcopy(GOOD)
    p["shots"][1]["look"] = "photoreal"
    if cine is not None:
        p["shots"][1]["cine"] = cine
    return p


def test_a_photoreal_shot_with_a_full_cine_spec_passes(tmp_path):
    assert sq.evaluate(_photoreal(tmp_path, _cine()), str(tmp_path)) == ([], [])


def test_a_photoreal_shot_without_cine_is_an_error(tmp_path):
    err, _ = sq.evaluate(_photoreal(tmp_path), str(tmp_path))
    assert len(err) == 1 and "s02" in err[0] and "cine" in err[0]


@pytest.mark.parametrize("path", ["reference", "scale", "camera", "light", "detail", "wear", "variation", "optics",
                                  "budget", "camera.sensor", "camera.focal_mm", "camera.aperture", "camera.focus_m",
                                  "camera.shutter_deg", "camera.move", "detail.near", "detail.mid", "detail.far",
                                  "budget.stills"])
@pytest.mark.parametrize("how", ["missing", "empty"])
def test_every_cine_field_is_required(tmp_path, path, how):
    c = _cine()
    *outer, key = path.split(".")
    d = c[outer[0]] if outer else c
    if how == "missing":
        del d[key]
    else:
        d[key] = {} if isinstance(d[key], dict) else [] if isinstance(d[key], list) else ""
    err, _ = sq.evaluate(_photoreal(tmp_path, c), str(tmp_path))
    assert err and all("s02" in e for e in err) and any(path.split(".")[-1] in e for e in err), err


@pytest.mark.parametrize("refs", [
    [{"path": "input/ref_a.jpg", "purpose": "material"}],                                  # one photo is not a match
    [{"path": "input/ref_a.jpg", "purpose": "material"}, {"path": "input/nope.jpg", "purpose": "light"}],
    [{"path": "input/ref_a.jpg", "purpose": "material"}, {"path": "../outside.jpg", "purpose": "light"}],
    [{"path": "input/ref_a.jpg", "purpose": "material"}, {"path": "input/ref_b.jpg", "purpose": ""}],
    [{"path": "input/ref_a.jpg", "purpose": "material"}, "input/ref_b.jpg"],
])
def test_references_are_two_real_files_in_the_film_folder_each_with_a_purpose(tmp_path, refs):
    (tmp_path.parent / "outside.jpg").write_bytes(b"x")
    c = _cine()
    c["reference"] = refs
    err, _ = sq.evaluate(_photoreal(tmp_path, c), str(tmp_path))
    assert err and all("reference" in e for e in err), err


@pytest.mark.parametrize("stills", [[130], [130, 140, 150, 160], [130, 300], [119, 130], [130, 270], [130, "200"],
                                    [130, True]])
def test_stills_are_two_or_three_frames_inside_the_shot(tmp_path, stills):
    c = _cine()
    c["budget"]["stills"] = stills                     # s02 runs 4.0-9.0 s at 30 fps: frames 120-269
    err, _ = sq.evaluate(_photoreal(tmp_path, c), str(tmp_path))
    assert err and "stills" in err[0], err


def test_stills_follow_the_plans_fps(tmp_path):
    p = _photoreal(tmp_path, _cine())
    p["fps"] = 24                                      # frames 96-215
    p["shots"][1]["cine"]["budget"]["stills"] = [100, 210]
    assert sq.evaluate(p, str(tmp_path)) == ([], [])


def test_the_cli_reads_reference_paths_against_the_film_folder(tmp_path):
    (tmp_path / "shot_plan.json").write_text(json.dumps(_photoreal(tmp_path, _cine())))
    assert sq.main([str(tmp_path)]) == 0
    (tmp_path / "input" / "ref_b.jpg").unlink()
    assert sq.main([str(tmp_path)]) == 1


def test_look_kit_is_optional_and_names_a_real_look_and_its_presets():
    assert sq.evaluate(GOOD)[0] == []
    assert sq.evaluate(_with(look_kit={"id": "cinematic_product", "presets": ["low_key"]}))[0] == []
    assert sq.evaluate(_with(look_kit={"id": "sci_viz"}))[0] == []
    for kit, says in (({"id": "no_such_look"}, "not a Look"), ({"id": "cinematic_product", "presets": ["neon"]}, "'neon'"),
                      ("sci_viz", "must be"), ({"id": "sci_viz", "presets": "low_key"}, "must be"), ({}, "must be"),
                      ({"id": None, "presets": ["low_key"]}, "must be")):
        err = sq.evaluate(_with(look_kit=kit))[0]
        assert len(err) == 1 and says in err[0], (kit, err)



@pytest.mark.parametrize("kit", [None, {"id": None, "why": "a flat head-on UI world: a Look adds little"},
                                 {"id": "none", "why": "type and screens only"}])
def test_look_kit_may_say_none_explicitly(kit):
    """film-designer: "pick the finish: a code Look, or none ... with one line of why". A designer who wrote
    `"look_kit": null` was refused as malformed."""
    assert sq.evaluate(_with(look_kit=kit))[0] == []


# --- the page draws the plan's shots: window.filmShots against shot_plan.json, within one frame (the MRI page's
# hand-written SHOTS ran b07 to 57.8 s while the plan said 57.5, and nothing compared them, 2026-12-18) ---
PLAN3 = {"fps": 30, "shots": [{"id": "b06", "start": 50.0, "end": 54.0}, {"id": "b07", "start": 54.0, "end": 57.5},
                              {"id": "b08", "start": 57.5, "end": 60.0}]}


def test_a_page_table_within_one_frame_of_the_plan_passes():
    page = [{"id": "b06", "start": 50.0, "end": 54.02}, {"id": "b07", "start": 54.02, "end": 57.5},
            {"id": "b08", "start": 57.5, "end": 60.0}]
    assert sq.page_errors(PLAN3, page) == []


def test_each_shot_off_the_plan_by_more_than_a_frame_is_named_with_both_times():
    page = [{"id": "b06", "start": 50.0, "end": 54.0}, {"id": "b07", "start": 54.0, "end": 57.8},
            {"id": "b08", "start": 57.8, "end": 60.0}]
    err = sq.page_errors(PLAN3, page)
    assert len(err) == 2 and err[0].startswith("b07:") and "57.50" in err[0] and "57.80" in err[0], err
    assert err[1].startswith("b08:"), err


def test_a_shot_only_in_the_plan_or_only_on_the_page_is_named():
    page = [{"id": "b06", "start": 50.0, "end": 54.0}, {"id": "b07", "start": 54.0, "end": 57.5},
            {"id": "b09", "start": 57.5, "end": 60.0}]
    err = sq.page_errors(PLAN3, page)
    assert len(err) == 2 and any(e.startswith("b08:") and "not on the page" in e for e in err) \
        and any(e.startswith("b09:") and "not in the plan" in e for e in err), err


def test_a_page_with_no_shot_table_is_red_with_the_fix():
    err = sq.page_errors(PLAN3, None)
    assert len(err) == 1 and "window.filmShots" in err[0]


try:
    import _common as _cm
    CHROME = _cm.find_chrome()
except Exception:  # no Chrome on this machine
    CHROME = None


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_the_cli_reads_the_table_the_page_exposes(tmp_path):
    plan = dict(GOOD, shots=[dict(s) for s in GOOD["shots"]])
    (tmp_path / "shot_plan.json").write_text(json.dumps(plan))
    rows = [[s["id"], s["start"], s["end"]] for s in plan["shots"]]
    rows[1][2] = rows[2][1] = 9.3                                   # s02 drawn 0.3 s longer than planned
    (tmp_path / "film.html").write_text(
        "<!doctype html><script>const SHOTS = %s;\nwindow.filmShots = SHOTS.map(([id, start, end]) => ({id, start, end}));"
        "\nwindow.seek = () => {};</script>" % json.dumps(rows))
    assert sq.main([str(tmp_path)]) == 0                            # the plan alone is sound
    assert sq.main([str(tmp_path), "--page"]) == 1
    (tmp_path / "film.html").write_text("<!doctype html><script>window.seek = () => {};</script>")
    assert sq.main([str(tmp_path), "--page"]) == 1                  # no table: red, never a silent pass
