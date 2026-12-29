"""caption_spots: a caption sits on the picture's own empty ground, never over content (the user, 2026-11-25)."""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import caption_spots as cs  # noqa: E402

W, H = 1920, 1080


def frames(n, block=None, ground=255):
    """n frames of one ground; block(i) -> (x0, y0, x1, y1) of something drawn on frame i, or None."""
    out = []
    for i in range(n):
        a = np.full((H, W, 3), ground, np.uint8)
        b = block(i) if block else None
        if b:
            a[b[1]:b[3], b[0]:b[2]] = (40, 90, 200)
        out.append(a)
    return out


def test_an_empty_ground_takes_the_first_spot_and_its_tone_picks_the_ink():
    fr = frames(60)
    spots, bad = cs.place([[0.0, 1.5, "Here it is."]], lambda i: fr[i], [300], [960, 760], [1012], 56, W, H, 60)
    assert bad == [] and spots == {"0": [960, 1012, "light"]}
    dark = frames(60, ground=24)
    spots, _ = cs.place([[0.0, 1.5, "Here it is."]], lambda i: dark[i], [300], [960], [1012], 56, W, H, 60)
    assert spots["0"][2] == "dark"


def test_something_passing_through_moves_the_caption_and_a_frame_with_no_room_is_red():
    # a chart dragged across the bottom centre while the caption is up: the left spot is the clean one
    fr = frames(60, lambda i: (900 + i * 4, 960, 1300 + i * 4, 1070) if 20 <= i < 40 else None)
    spots, bad = cs.place([[0.0, 1.9, "There it is."]], lambda i: fr[i], [300], [960, 420], [1012], 56, W, H, 60)
    assert bad == [] and spots["0"][:2] == [420, 1012]
    full = frames(60)
    for a in full:                                   # content all along the bottom (rows of text, a chart's labels)
        a[900:, :, :][::12] = 30
    spots, bad = cs.place([[0.0, 1.9, "Nowhere"]], lambda i: full[i], [300], [960, 420], [1012], 56, W, H, 60)
    assert bad == [0] and spots == {}


def test_a_ground_that_changes_under_the_caption_is_not_one_ground():
    # the card's dark ground giving way to the white sheet mid-caption (a push out of the card)
    fr = [frames(1, ground=24)[0] if i < 30 else frames(1)[0] for i in range(60)]
    spots, bad = cs.place([[0.0, 1.9, "First, select"]], lambda i: fr[i], [300], [960], [1012], 56, W, H, 60)
    assert bad == [0]


def test_the_previous_spot_is_kept_while_it_stays_clean():
    fr = frames(90)
    caps = [[0.0, 1.0, "one"], [1.0, 2.0, "two"]]
    spots, _ = cs.place(caps, lambda i: fr[i], [200, 200], [1400, 960], [1012], 56, W, H, 90)
    assert spots["0"][:2] == spots["1"][:2] == [1400, 1012]


def test_a_caption_starting_before_zero_is_checked_from_frame_zero():
    # the film's first caption can lead its line by a few frames (Apollo 2026-11-26: t0 = -0.1 crashed the script)
    fr = frames(60)
    def frame_at(i):                                 # frames are files f_00000.jpg on: there is no frame -3
        assert i >= 0, i
        return fr[i]
    spots, bad = cs.place([[-0.1, 1.0, "Houston"]], frame_at, [300], [960], [1012], 56, W, H, 60)
    assert bad == [] and spots["0"][:2] == [960, 1012]


def test_by_default_every_caption_has_one_home_and_a_blocked_home_is_red_not_moved(tmp_path):
    # one bottom-centre home for the whole film: a shot that covers it is the shot's fault (the user, 2026-11-26:
    # captions jumping up and down read badly), so the script reports it instead of moving the caption
    import json
    from PIL import Image
    d = tmp_path / "film"
    (d / "work" / "frames").mkdir(parents=True)
    for i in range(60):
        a = np.full((H, W, 3), 255, np.uint8)
        if i >= 30:
            a[980:1050, 800:1120] = (40, 90, 200)        # something parked on the home in the second caption
        Image.fromarray(a).save(str(d / "work" / "frames" / ("f_%05d.jpg" % i)), quality=95)
    (d / "caps.json").write_text(json.dumps([[0.0, 0.9, "one"], [1.0, 1.9, "two"]]))
    assert cs.main([str(d), "--caps", "caps.json"]) == 1
    spots = json.loads((d / "work" / "caption_spots.json").read_text())
    assert spots == {"0": [960, 1012, "light"]}


def _hills(lo, hi, seed=3):
    """A textured landscape band: a gradient with soft shapes and grain between two luminances."""
    from scipy import ndimage
    r = np.random.default_rng(seed)
    n = ndimage.gaussian_filter(r.standard_normal((104, 900)), 14)
    y = lo + (hi - lo) * (0.5 + 0.5 * n / np.abs(n).max()) + r.standard_normal((104, 900)) * 1.5
    return np.repeat(np.clip(y, 0, 255)[..., None], 3, 2).astype(np.uint8)


def test_scenery_a_caption_reads_on_is_quiet_ground():
    # 2026-12-22: the uniform-ground rule failed every landscape, so films were built on flat near-black
    assert cs.ground([_hills(20, 85)]) == "dark"
    assert cs.ground([_hills(170, 235)]) == "light"


def test_scenery_where_the_letters_melt_or_the_detail_is_as_fine_as_they_are_is_not():
    assert cs.ground([_hills(40, 235)]) is None                     # half bright, half dark: no ink reads
    busy = _hills(20, 60)
    busy[:, ::6] = 95                                               # a fence of strokes behind the words
    assert cs.ground([busy]) is None


def test_a_mark_on_a_flat_sheet_is_still_content():
    a = np.full((104, 900, 3), 250, np.uint8)
    a[40:60, 300:420] = 150
    assert cs.ground([a]) is None


def test_a_phone_film_keeps_its_captions_out_of_the_feeds_own_words_and_buttons():
    """On 1080x1920 the home was y = 1799: under TikTok's description and buttons (2026-12-26)."""
    assert cs.home(1920, 1080) == (960, 1012) and cs.home(1080, 1080) == (540, 1012)
    x, y = cs.home(1080, 1920)
    x0, y0, x1, y1 = cs.feed_safe(1080, 1920)
    assert (x0, y0, x1, y1) == (120, 240, 900, 1260)
    assert x0 < x < x1 and y0 < y - 45 and y + 45 <= y1
    assert cs.feed_safe(540, 960) == (60, 120, 450, 630), "a share of the frame, whatever its size"
    assert cs.feed_safe(1920, 1080) is None and cs.feed_safe(1080, 1350) is None, "nothing lies over these in a feed"
    assert cs.outside_feed((140, 1600, 800, 1700), 1080, 1920) and not cs.outside_feed((140, 1100, 800, 1200), 1080, 1920)
    assert not cs.outside_feed((140, 1000, 800, 1060), 1920, 1080)
    assert not cs.outside_feed((58, 1110, 801, 1261), 1080, 1920), "the Xiaohongshu film: a left margin covers nothing"
    assert cs.outside_feed((300, 1100, 980, 1180), 1080, 1920), "under the button column"


def test_a_24_fps_film_is_looked_at_on_its_own_frames():
    """Every film was read at 30 fps: at 24 the caption was judged on pictures up to a quarter later (audit, 2026-12-29)."""
    fr = frames(96, block=lambda i: (800, 980, 1120, 1060) if i >= 48 else None)           # something there from 2.0 s on
    place = lambda fps: cs.place([[0.0, 1.9, "Here it is."]], lambda i: fr[min(i, 95)], [300], [960], [1012], 56, W, H, 96, fps)  # noqa: E731
    assert place(24.0)[1] == [] and place(30.0)[1] == [0]
