"""caption_size_qa: a caption line's ink height in the bottom band, as a share of the frame; calibrated so a ~56 px
font at 1080p passes and the 38-44 px captions the skill's films used fail."""
import os
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import caption_size_qa as cq  # noqa: E402

FONT = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts", "DejaVuSans.ttf")


def _frame(size, text="Every point of the scene does this at once."):
    im = Image.new("L", (1920, 1080), 24)
    d = ImageDraw.Draw(im)
    d.text((960, 990), text, font=ImageFont.truetype(FONT, size), fill=235, anchor="mm")
    return np.asarray(im)


def test_line_height_tracks_the_font_size():
    small, big = cq.line_height(_frame(42)), cq.line_height(_frame(60))
    assert small < 0.046 * 1080 <= big


def test_no_caption_is_none():
    assert cq.line_height(np.full((1080, 1920), 24, np.uint8)) is None


@pytest.mark.parametrize("size,ok", [(42, False), (60, True)])
def test_judge_on_a_real_video(tmp_path, size, ok):
    png, mp4 = tmp_path / "f.png", tmp_path / "f.mp4"
    Image.fromarray(_frame(size)).save(png)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(png), "-t", "3", "-r", "30",
                    "-pix_fmt", "yuv420p", str(mp4)], check=True)
    r = cq.judge(str(mp4))
    assert r["judged"] and r["ok"] is ok
    assert cq.main([str(mp4)]) == (0 if ok else 1)


def test_a_film_without_captions_is_not_judged(tmp_path):
    mp4 = tmp_path / "blank.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x181818:s=1920x1080:r=30:d=3",
                    "-pix_fmt", "yuv420p", str(mp4)], check=True)
    assert cq.judge(str(mp4))["judged"] is False and cq.main([str(mp4)]) == 0


def _portrait(size, y, text="Every point does this at once."):
    im = Image.new("L", (1080, 1920), 24)
    ImageDraw.Draw(im).text((540, y), text, font=ImageFont.truetype(FONT, size), fill=235, anchor="mm")
    return np.asarray(im)


def _mp4(tmp_path, arr):
    png, mp4 = tmp_path / "f.png", tmp_path / "f.mp4"
    Image.fromarray(arr).save(png)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(png), "-t", "3", "-r", "30",
                    "-pix_fmt", "yuv420p", str(mp4)], check=True)
    return str(mp4)


@pytest.mark.parametrize("size,ok", [(40, False), (58, True)])
def test_a_vertical_films_captions_are_judged_against_its_width(tmp_path, size, ok):
    # a phone shows the width across: 58 px reads on 1080x1920 as on 1920x1080 (4.6 % of 1920 would ask for 88 px)
    r = cq.judge(_mp4(tmp_path, _portrait(size, 1100)))
    assert r["judged"] and r["ok"] is ok and r["frame_h"] == 1080


def test_a_vertical_films_captions_are_found_where_its_page_puts_them(tmp_path):
    # captions at the top of TikTok's safe area: the bottom band never sees them; the page's band does
    mp4 = _mp4(tmp_path, _portrait(40, 300))
    assert cq.judge(mp4)["judged"] is False
    r = cq.judge(mp4, (0.12, 0.22))
    assert r["judged"] and r["ok"] is False


def test_the_bottom_band_of_a_vertical_frame_is_not_where_its_captions_are():
    # the feed's own text covers a vertical frame's bottom third: the default band stops above it
    assert cq.line_height(_portrait(60, 1800)) is None and cq.line_height(_portrait(60, 1000))


def test_the_band_is_read_from_a_vertical_pages_own_caption_box(tmp_path):
    (tmp_path / "timeline.json").write_text('{"duration": 4.0, "lines": []}')
    (tmp_path / "film.html").write_text(
        '<!doctype html><html><head><meta name="film-size" content="1080x1920"><style>html,body{margin:0;'
        'width:1080px;height:1920px;background:#181818}#cap{position:absolute;left:120px;width:840px;top:252px;'
        'font:600 56px/68px sans-serif;color:#fff;text-align:center}</style></head><body><div id="cap" data-caption>'
        '</div><script>window.filmReady=Promise.resolve("ok");window.seek=(t)=>{document.getElementById("cap")'
        '.textContent=t<3.5?"A caption at the top":"";};</script></body></html>')
    top, bottom = cq.page_band(str(tmp_path / "film.html"))
    assert 0.11 <= top <= 0.13 and 0.16 <= bottom <= 0.19
