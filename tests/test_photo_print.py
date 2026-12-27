"""photo_print: a real photograph stays the photograph (the Nellie Bly trial, 2026-12-27: two women's own photographs, cut
out, hand-tinted and set on a modelled sea, read as pasted, and no check said so)."""
import json
import os
import sys

import numpy as np
import pytest
from PIL import Image
from scipy import ndimage as nd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import photo_print as pp  # noqa: E402


def sepia(y):
    """A print's tones for a brightness picture: brown ink, cream paper."""
    t = (np.asarray(y, np.float32) / 255)[..., None]
    return np.array([48, 30, 20], np.float32) * (1 - t) + np.array([246, 232, 205], np.float32) * t


def portrait(w=700, h=900, seed=1, ground=205):
    """A synthetic studio print: a dark figure on plain, slightly shaded, grainy paper."""
    r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    y = ground + 8 * np.sin(yy / h * 2) + r.normal(0, 2.5, (h, w))
    fig = ((xx - w / 2) / 150.) ** 2 + ((yy - h * .62) / 330.) ** 2 < 1
    y = np.where(fig, 90 + 50 * np.sin(xx / 9.) * np.sin(yy / 11.) + r.normal(0, 2.5, (h, w)), y)
    return sepia(np.clip(y, 0, 255)), nd.gaussian_filter(fig.astype(np.float32), 1)


def world(w=1280, h=720):
    """A made scene in colour: a violet sky over an orange horizon and a blue sea."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (yy / h)[..., None]
    sky = np.array([150, 110, 190], np.float32) * (1 - t * 2) + np.array([240, 180, 140], np.float32) * t * 2
    sea = np.array([60, 80, 140], np.float32) + (np.sin(xx / 7 + yy / 3) * 25)[..., None]
    return np.clip(np.where(t < .5, sky, sea), 0, 255)


def place(scene, photo, alpha, x=80, y=20):
    out = scene.copy()
    h, w = min(photo.shape[0], scene.shape[0] - y), photo.shape[1]
    a = alpha[:h, :, None]
    out[y:y + h, x:x + w] = photo[:h] * a + out[y:y + h, x:x + w] * (1 - a)
    return out


def test_a_person_on_a_coloured_scene_is_pasted_and_the_same_scene_in_their_print_is_not():
    photo, a = portrait()
    bad = pp.judge(photo, place(world(), photo, a), world())
    assert len(bad) == 1 and bad[0].startswith("PASTED")
    w = pp.to_print(world(), pp.print_of(photo))
    assert pp.judge(photo, place(w, photo, a), w) == []


def test_a_tinted_photograph_is_named_even_where_the_scene_was_tinted_to_match():
    photo, a = portrait()
    blue = photo * np.array([.75, .85, 1.25], np.float32)
    w = pp.to_print(world(), pp.print_of(photo)) * np.array([.75, .85, 1.25], np.float32)
    assert [p.split(":")[0] for p in pp.judge(photo, place(w, blue, a), w)] == ["RECOLOURED"]


def test_a_colour_photograph_cut_into_a_scene_is_refused_and_a_small_detail_is_not_judged():
    photo, a = portrait()
    colour = photo.copy()
    colour[:, :300] = (200, 40, 40)
    colour[600:] = (30, 90, 200)
    assert "colour photograph" in pp.judge(colour, place(world(), colour, a), world())[0]
    with pytest.raises(pp.Refused, match="colour photograph"):
        pp.print_of(colour)
    tiny = np.zeros_like(a)
    tiny[300:330, 300:330] = 1
    assert pp.judge(photo, place(world(), photo, tiny), world()) == []


def test_the_ground_goes_on_with_the_prints_own_tone_and_grain_and_the_photograph_is_untouched():
    photo, _ = portrait()
    out = pp.carry_ground(photo, 1.0, (100, -90), (1280, 720))
    assert out.shape == (720, 1280, 3)
    assert np.abs(out[60:660, 300:600] - photo[150:750, 200:500]).max() <= 1.01              # its middle, pixel for pixel
    near, far = out[100:600, 720:740], out[100:600, 1150:1250]
    assert np.abs(near.mean((0, 1)) - far.mean((0, 1))).max() < 6                            # one ground, no step
    grain = lambda q: float((q - nd.gaussian_filter(q, (2, 2, 0))).std())                    # noqa: E731
    assert .6 < grain(far) / grain(photo[100:600, 20:120]) < 1.5
    cols = nd.gaussian_filter(out[100:600, 900:1250, 1], 3).mean(0)
    assert cols.std() < 1.2                                                                  # no streaks down the frame


def test_the_ground_is_refused_past_the_photographs_pixels_and_where_the_edge_is_picture():
    photo, _ = portrait()
    with pytest.raises(pp.Refused, match="past its own pixels"):
        pp.carry_ground(photo, 1.2, (0, 0), (1280, 720))
    street = photo.copy()
    street[200:500, 560:] = 20
    with pytest.raises(pp.Refused, match="its right edge is not plain"):
        pp.carry_ground(street, 1.0, (100, -90), (1280, 720))
    assert pp.carry_ground(street, 1.0, (580, -90), (1280, 720)).shape == (720, 1280, 3)     # that edge is off the frame


def test_the_tone_files_hold_the_prints_ink_and_paper(tmp_path):
    photo, _ = portrait()
    p = str(tmp_path / "x.jpg")
    Image.fromarray(photo.astype(np.uint8)).save(p, quality=95)
    assert pp.main(["tone", p]) == 0
    svg = open(tmp_path / "x.print.svg").read()
    red = [float(v) for v in svg.split('feFuncR type="table" tableValues="')[1].split('"')[0].split()]
    assert len(red) == 33 and red == sorted(red) and red[0] < .45 < .8 < red[-1]
    assert Image.open(tmp_path / "x.grain.png").size == (1920, 1080)


def _film(tmp_path, entry):
    photo, a = portrait()
    (tmp_path / "img").mkdir()
    Image.fromarray(photo.astype(np.uint8)).save(tmp_path / "img" / "x.jpg", quality=95)
    (tmp_path / "img" / "x.jpg.json").write_text(json.dumps({"license": "Public domain", "source": "https://x/a"}))
    cut = np.dstack([photo, a * 255]).astype(np.uint8)
    Image.fromarray(cut, "RGBA").save(tmp_path / "img" / "cut.png")
    (tmp_path / "images_ok.json").write_text(json.dumps({"img/cut.png": dict({"from": "img/x.jpg"}, **entry)}))
    (tmp_path / "shot_plan.json").write_text(json.dumps({"shots": [{"id": "s01", "start": 0, "end": 2}]}))
    (tmp_path / "film.html").write_text(
        '<meta name="film-size" content="1280x720"><body style="margin:0;background:linear-gradient(#96b,#fa8 50%,#358)">'
        '<img src="img/cut.png" style="position:absolute;left:80px;top:20px">'
        '<b style="position:absolute;right:40px;top:40px">Reconstruction</b>'
        '<script>window.seek = (t) => {};</script>')
    return str(tmp_path)


def test_a_cut_out_is_found_by_its_record_and_a_thing_in_the_scene_is_left_alone(tmp_path):
    d = _film(tmp_path, {})
    assert {k: v[0] for k, v in pp.cut_outs(d).items()} == {"img/cut.png": "img/x.jpg"}
    (tmp_path / "images_ok.json").write_text(json.dumps({"img/cut.png": {"from": "img/x.jpg", "object": "a paper figure"}}))
    assert pp.check_page(d) == []                                                            # no page is opened for it


def test_the_page_check_reds_the_paste_and_a_shot_that_does_not_say_it_is_a_reconstruction(tmp_path):
    import _common as c
    if not c.find_chrome():
        pytest.skip("no Chrome")
    d = _film(tmp_path, {"label": "Reconstruction"})
    got = pp.check_page(d)
    assert [(s, r, x.split(":")[0]) for s, r, x in got] == [("s01", "img/cut.png", "PASTED")]
    (tmp_path / "images_ok.json").write_text(json.dumps({"img/cut.png": {"from": "img/x.jpg"}}))
    assert any("no words on the shot" in x for _s, _r, x in pp.check_page(d))
