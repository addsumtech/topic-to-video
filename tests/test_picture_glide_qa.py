"""picture_glide_qa separates a glide from a whole-pixel staircase, and reads a promo film's page shots as its spans."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import picture_glide_qa as pg  # noqa: E402


def test_the_instrument_separates_a_glide_from_a_staircase(capsys):
    assert pg.calibrate() == 0, capsys.readouterr().out


def test_promo_spans_are_the_page_shots_inside_their_cuts(tmp_path):
    (tmp_path / "promo.json").write_text(json.dumps({"shots": [
        {"kind": "brand", "dur": 80}, {"kind": "page", "dur": 100}, {"kind": "title", "dur": 50}, {"kind": "page", "dur": 60}]}))
    assert pg.spans_of(str(tmp_path)) == [(2, 88, 172), (4, 238, 282)]


# --- the texture floor (2026-12-02): a tile judges a shift only when its texture is 2-D above the delivery grain ---
import subprocess  # noqa: E402

import numpy as np  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

W, H, N = 960, 540, 48
_VF = ("format=gbrp,scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p,"
       "noise=c0s=3:c0f=t+u")                                     # film_deliver's encode and grain


def _clip(tmp_path, frame):
    from PIL import Image
    for i in range(N):
        Image.fromarray(np.clip(frame(i), 0, 255).astype(np.uint8)).save(tmp_path / ("%03d.png" % i))
    mp4 = str(tmp_path / "c.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", str(tmp_path / "%03d.png"), "-vf", _VF,
                    "-c:v", "libx264", "-crf", "17", "-x264-params", "aq-mode=3", "-pix_fmt", "yuv420p", mp4], check=True)
    return mp4


def _ridge():
    rng = np.random.default_rng(5)
    tex = ndi.gaussian_filter(rng.random((H + 200, W + 200)) * 255, 1.5)
    yy = np.mgrid[0:H + 200, 0:W + 200][0]
    return np.where(yy > 0.62 * H, 30 + 0.8 * tex, 0.0)          # a textured land under a sky the frame adds


def _verdict(mp4):
    r = pg.judge_span(mp4, 0, N - 1, W, H, 30)
    return bool(r) and ((r["rms"] or 0) > pg.FAIL_RMS or (r["shimmer"] or 0) > pg.FAIL_SHIMMER)


def test_structure_reads_which_directions_a_tile_can_measure():
    yy, xx = np.mgrid[0:160, 0:160].astype(np.float32)
    ramp = 40 + 0.2 * yy                                          # a sky gradient: one weak direction
    band = 40 + 120 * np.exp(-((yy - 80) ** 2) / 200)             # a beam / a limb band: one strong direction
    tex = ndi.gaussian_filter(np.random.default_rng(1).random((160, 160)) * 255, 1.2)
    lo, hi, _ = pg.structure(ramp)
    assert lo < 1e-6 and hi < 2 * pg.CORNER_FLOOR                 # measures nothing
    lo, hi, e = pg.structure(band)
    assert lo < 1e-3 and hi > 2 * pg.CORNER_FLOOR and abs(e[1]) > 0.999   # measures only across the band (y)
    assert pg.structure(tex)[0] > 10 * pg.CORNER_FLOOR            # measures both


def test_a_locked_camera_under_a_recomputed_sky_is_not_a_staircase(tmp_path):
    """The sky film's s19 (and s02/s11): nothing moves, the sky's ramp darkens and a beam brightens; only the grain
    differs between frames. It read 0.12-0.13 px STEPS from the ramp and beam tiles."""
    land, yy = _ridge(), np.mgrid[0:H, 0:W][0].astype(np.float32)

    def frame(i):
        sky = (60 + 60 * yy / H) * (1 - 0.6 * i / N) + 90 * (i / N) * np.exp(-((yy - 140) ** 2) / 900)
        return np.where(land[100:100 + H, 100:100 + W] > 0, land[100:100 + H, 100:100 + W], sky)
    assert not _verdict(_clip(tmp_path, frame))


def test_a_whole_pixel_staircase_under_changing_light_still_steps(tmp_path):
    land, yy = _ridge(), np.mgrid[0:H + 200, 0:W + 200][0].astype(np.float32)
    tex = np.where(land > 0, land, ndi.gaussian_filter(np.random.default_rng(2).random(land.shape) * 120, 1.5))

    def frame(i):
        x = round(0.3 * i)
        return tex[100:100 + H, 100 + x:100 + x + W] * (1 - 0.4 * i / N)
    assert _verdict(_clip(tmp_path, frame))




def test_the_grain_on_a_held_picture_is_not_a_creep_but_a_real_creep_is():
    """The delivery grain reads as a 0.05 px shift (the sub-pixel step) in a random direction on most tiles of a held
    picture: their magnitudes' median is 0.05, their median shift ~0. A creep moves every tile one way. Read on the
    Claude film's held composer (frames identical before the grain), the magnitudes called it a creep and its sharpness
    flicker a 4-6 % shimmer (2026-12-04)."""
    rng = np.random.default_rng(4)
    tiles, pairs = 25, 48
    grain = {t: [tuple(rng.choice([-0.05, 0.0, 0.05], 2, p=[0.35, 0.3, 0.35])) for _ in range(pairs)] for t in range(tiles)}
    creep = {t: [(0.17 + rng.normal(0, 0.01), rng.normal(0, 0.01)) for _ in range(pairs)] for t in range(tiles)}
    for shifts, want in ((grain, False), (creep, True)):
        keys = list(shifts)
        mags = np.array([[np.hypot(*shifts[t][i]) for t in keys] for i in range(pairs)])
        assert np.median(mags) > 0.03 or not want                 # what the old rule read as a creep
        assert pg.creeping(shifts, keys, pairs, mags).mean() == (1.0 if want else 0.0)




def _replay(path):
    """judge_span's verdict from a recorded span's tile readings (shifts as measured, and unprojected for the shimmer)."""
    import gzip
    from scipy.signal import savgol_filter
    rec = json.load(gzip.open(path, "rt"))
    tl = [tuple(t) for t in rec["tiles"]]
    nan = lambda v: np.nan if v is None else v                                    # noqa: E731
    sharp = {t: [nan(v) for v in rec["sharp"][k]] for k, t in enumerate(tl)}
    out = []
    for call in rec["calls"]:
        sh = {t: [(nan(a), nan(b)) for a, b in call["shifts"][k]] for k, t in enumerate(tl)}
        ac = {t: [None if e is None else np.array(e) for e in call["across"][k]] for k, t in enumerate(tl)}
        out.append(pg._analyse(sh, ac, sharp, tl, rec["W"], rec["H"], savgol_filter))
    per_tile, shimmer = out[0][0], out[1][1]
    return (float(np.median(per_tile)) if len(per_tile) >= 3 else None,
            float(np.median(shimmer)) if len(shimmer) >= 3 else None)


def test_line_art_redrawn_with_a_value_and_no_camera_is_not_a_staircase():
    """The diamond film's escape cone (2026-12-18): rays bent through a surface by Snell's law as n counts 1.00 -> 2.42,
    crossing reflected rays, the readouts ticking; no camera move and no picture. It read 0.133 px STEPS and a 5.5 %
    shimmer: its tiles each move their own way and no one field (pan + push) explains them. Its tile readings, recorded
    from the bench render, replayed."""
    rms, shim = _replay(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "glide_diamond_cone.json.gz"))
    assert (rms is None or rms <= pg.FAIL_RMS) and (shim is None or shim <= pg.FAIL_SHIMMER), (rms, shim)


def test_a_whole_pixel_staircase_of_line_art_still_steps(tmp_path):
    """Line art (rays and an arc) on a textured ground under a camera panning on whole pixels: one field explains
    every tile, so the staircase is the camera's."""
    from PIL import Image, ImageDraw
    im = Image.new("L", (W + 200, H + 200), 0)
    d = ImageDraw.Draw(im)
    for a in np.radians(np.linspace(-70, 70, 29)):
        d.line([(W / 2 + 100, H), (W / 2 + 100 + 600 * np.sin(a), H - 600 * np.cos(a))], fill=220, width=2)
    art = np.asarray(im, np.float32)
    big = np.maximum(art, 30 + ndi.gaussian_filter(np.random.default_rng(3).random(art.shape) * 60, 1.5))

    def frame(i):
        x = round(0.3 * i)
        return big[100:100 + H, 100 + x:100 + x + W]
    assert _verdict(_clip(tmp_path, frame))
