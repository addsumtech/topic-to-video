"""page_overlap_qa: words and controls that collide on a film page over time are found from the page itself;
an intended stack (data-overlap-ok) and wrapped highlights on neighbouring lines are not collisions."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import _common  # noqa: E402
import page_overlap_qa as po  # noqa: E402

needs_chrome = pytest.mark.skipif(not _common.find_chrome(), reason="Chrome not installed")


def _film(d, body, seek="window.seek=function(t){document.body.dataset.t=t;};"):
    (d / "film.html").write_text("<!doctype html><html><head><meta charset='utf-8'></head><body style='margin:0;width:1920px;height:1080px'>%s"
                                 "<script>%s</script></body></html>" % (body, seek))
    (d / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 30, "frames": 60}))


@needs_chrome
def test_two_buttons_drawn_over_each_other_collide(tmp_path):
    _film(tmp_path, "<button style='position:absolute;left:100px;top:100px;width:220px;height:50px'>Send an email</button>"
                    "<button style='position:absolute;left:250px;top:105px;width:220px;height:50px'>Check a calendar</button>")
    assert po.main([str(tmp_path)]) == 1


@needs_chrome
def test_an_intended_stack_is_exempt(tmp_path):
    _film(tmp_path, "<div data-overlap-ok style='font:48px sans-serif'><button style='position:absolute;left:100px;top:100px;width:220px;font:inherit'>A card</button>"
                    "<button style='position:absolute;left:150px;top:110px;width:220px;font:inherit'>Another card</button></div>")
    assert po.main([str(tmp_path)]) == 0


@needs_chrome
def test_wrapped_highlights_on_neighbouring_lines_do_not_collide(tmp_path):
    _film(tmp_path, "<p style='width:520px;font:50px/1.3 sans-serif'>Make a film about <mark>two whole minutes of</mark> "
                    "work that feels <mark>original and premium every</mark> time.</p>")
    assert po.main([str(tmp_path)]) == 0


@needs_chrome
def test_a_page_without_seek_is_a_usage_error(tmp_path):
    _film(tmp_path, "<p>hi</p>", seek="")
    assert po.main([str(tmp_path)]) == 2


def test_spans_join_consecutive_samples_and_drop_blips():
    hits = [{"t": t / 4, "a": "x", "b": "y"} for t in range(8)] + [{"t": 5.0, "a": "p", "b": "q"}]
    assert po.spans(hits, 0.25) == [("x", "y", 0.0, 2.0)]


# ── words cut by the frame's edge ──────────────────────────────────────────────────────────────────────────────
_SHOT = "<div style='position:absolute;inset:0;overflow:hidden'>%s</div>"   # a shot's own frame-sized clip, as films build it


@needs_chrome
def test_a_line_held_across_the_frames_edge_is_cut(tmp_path, capsys):
    # the topic-to-video launch film: a camera following typing left the prompt line running off the right edge
    _film(tmp_path, _SHOT % "<p style='position:absolute;left:1500px;top:400px;margin:0;font:40px monospace;white-space:pre'>"
                            "Use the topic-to-video skill to make a launch film</p>")
    assert po.main([str(tmp_path)]) == 1
    assert "EDGE-CUT" in capsys.readouterr().out


@needs_chrome
def test_a_deliberate_bleed_a_rule_and_a_line_cut_inside_the_frame_are_not_edge_cuts(tmp_path):
    _film(tmp_path, _SHOT % (
        "<h1 data-bleed-ok style='position:absolute;left:1200px;top:100px;margin:0;font:200px sans-serif;white-space:pre'>BIG TYPE</h1>"
        "<p style='position:absolute;left:1700px;top:500px;margin:0;font:40px monospace;white-space:pre'>────────────────────</p>"
        "<div style='position:absolute;left:200px;top:700px;width:300px;height:80px;overflow:hidden'>"
        "<p style='margin:0;font:56px monospace;white-space:pre'>a line its own box cuts, well inside the frame</p></div>"
        "<p data-small='texture' style='position:absolute;left:1700px;top:900px;margin:0;font:12px sans-serif;white-space:pre'>small texture type runs on and on</p>"))
    assert po.main([str(tmp_path)]) == 0


@needs_chrome
def test_a_line_passing_the_edge_in_a_slide_is_not_held_there(tmp_path):
    # in view for one sample, gone the next: a push or a slide, not a cut
    _film(tmp_path, _SHOT % "<p id='s' style='position:absolute;top:400px;margin:0;font:40px monospace;white-space:pre'>sliding through</p>",
          seek="window.seek=function(t){document.getElementById('s').style.left=(1700+t*4000)+'px';};")
    assert po.main([str(tmp_path)]) == 0


# ── words too small to read (the label floor: a 32 px font as rendered at a 1080 short side) ─────────────────────
@needs_chrome
def test_labels_whose_font_is_under_the_floor_are_small(tmp_path, capsys):
    # the LLM bench (2026-12-18): source labels in a 28 px font, placed at a projected 3D point; a label shrunk by a
    # transform; a label drawn into a 2D canvas; a 36 px Chinese label (the QR bench's side labels) passes
    _film(tmp_path, "<div style='position:absolute;left:200px;top:300px;font:500 36px sans-serif'>花掉 14 个</div>"
                    "<div id='p' style='position:absolute;font:28px sans-serif;opacity:.8'>Qwen2.5-0.5B</div>"
                    "<div style='position:absolute;left:200px;top:700px;font:60px sans-serif;transform:scale(.5)'>Spent</div>"
                    "<canvas id='c' width='960' height='540' style='position:absolute;left:0;top:0;width:1920px;height:1080px'></canvas>",
          seek="window.seek=function(t){var p=document.getElementById('p');p.style.left=(900+40*t)+'px';p.style.top='200px';"
               "var g=document.getElementById('c').getContext('2d');g.clearRect(0,0,960,540);g.font='14px sans-serif';"
               "g.fillText('drawn label',100,500);};")
    assert po.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert out.count("SMALL") == 3, out
    for s in ("Qwen2.5-0.5B", "Spent", "drawn label"):
        assert s in out, out
    assert "花掉 14 个" not in out, out


@needs_chrome
def test_labels_at_the_floor_dimmed_texture_and_captions_are_not_small(tmp_path, capsys):
    _film(tmp_path, "<div style='position:absolute;left:200px;top:300px;font:500 40px sans-serif'>花掉个</div>"
                    "<div style='position:absolute;left:200px;top:400px;font:50px sans-serif'>Spent 14</div>"
                    "<div style='position:absolute;left:200px;top:500px;font:50px sans-serif;transform:scale(2)'><span style='font-size:26px'>Grown</span></div>"
                    "<div style='position:absolute;left:200px;top:700px;font:16px sans-serif;opacity:.35'>dimmed texture words</div>"
                    "<div data-small='a type case' style='position:absolute;left:900px;top:700px;font:16px sans-serif'>declared texture</div>"
                    "<div data-caption style='position:absolute;left:200px;top:980px;font:20px sans-serif'>captions are caption_size_qa's</div>"
                    "<canvas data-copy='texture' width='400' height='100'></canvas>",
          seek="window.seek=function(t){var c=document.querySelector('canvas'),g=c.getContext('2d');g.font='10px sans-serif';g.fillText('atlas',0,50);};")
    assert po.main([str(tmp_path)]) == 0, capsys.readouterr().out


def test_the_floor_follows_the_short_side():
    assert po.label_floor(1920, 1080) == 32 and po.label_floor(1080, 1920) == 32 and po.label_floor(3840, 2160) == 64


@needs_chrome
def test_words_laid_in_perspective_are_measured_where_they_stand(tmp_path, capsys):
    """The Costco film (2026-12-27): "26" painted on the floor stood ~64 px tall and was called 19 px, because a
    `matrix3d`'s perspective was left out of the scale. The same letters far away are still small."""
    # a 1000x400 box laid by its four corners: at its middle the near one is 0.83 of its size (0.33 without the
    # perspective), the far one 0.07
    lay = ("function lay(e,p){const w=e.offsetWidth,h=e.offsetHeight,[a,b,c,d]=p,x1=b[0]-c[0],x2=d[0]-c[0],x3=a[0]-b[0]+c[0]-d[0],"
           "y1=b[1]-c[1],y2=d[1]-c[1],y3=a[1]-b[1]+c[1]-d[1],D=x1*y2-x2*y1,g=(x3*y2-x2*y3)/D,k=(x1*y3-x3*y1)/D;"
           "e.style.transform='matrix3d('+[(b[0]-a[0]+g*b[0])/w,(b[1]-a[1]+g*b[1])/w,0,g/w,(d[0]-a[0]+k*d[0])/h,"
           "(d[1]-a[1]+k*d[1])/h,0,k/h,0,0,1,0,a[0],a[1],0,1].join(',')+')';}")
    box = ("<div id='%s' style='position:absolute;left:0;top:0;transform-origin:0 0;width:1000px;height:400px;"
           "font:%dpx/400px sans-serif;text-align:center;white-space:pre'><b>%s</b></div>")
    seek = lay + ("window.seek=function(t){lay(document.getElementById('near'),[[300,400],[900,250],[1500,500],[200,800]]);"
                  "lay(document.getElementById('far'),[[1500,100],[1570,95],[1590,120],[1500,130]]);};")
    _film(tmp_path, box % ("near", 60, "NEAR WORDS") + box % ("far", 200, "FAR WORDS"), seek)
    po.main([str(tmp_path)])
    out = capsys.readouterr().out
    assert "FAR WORDS" in out and "NEAR WORDS" not in out, out
