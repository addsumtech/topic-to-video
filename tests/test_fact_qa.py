"""fact_qa: nothing the film says ships unless a fact check passed it as it reads now (the Gemini 4 explainer,
2026-12-11: "What changes is how deep they think" passed every gate; the framing was never checked)."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import fact_qa  # noqa: E402
import sources  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "fact_qa.py")
PAGE = ("Gemini 4 Neon sits between Gemini 4 Hydrogen and Gemini 4 Carbon.\n"
        "Carbon and Argon default to medium and cap at high.\n")


def _film(d, lines=("Neon sits between Hydrogen and Carbon.",), copy_ok=None):
    json.dump({"sequences": [{"lines": [{"id": "l%02d" % (i + 1), "text": t} for i, t in enumerate(lines)]}]},
              open(os.path.join(d, "script.json"), "w"))
    if copy_ok is not None:
        json.dump(copy_ok, open(os.path.join(d, "copy_ok.json"), "w"))
    sources.add(str(d), "neon-docs-page", PAGE, "https://example.test/neon", tier="primary")


def _check(d, items):
    json.dump({"checked": "2026-12-12", "items": items}, open(os.path.join(d, "fact_check.json"), "w"))


def _ok(text, ref="neon-docs-page#sits between Gemini 4 Hydrogen and Gemini 4 Carbon"):
    return {"id": "x", "where": "voice", "text": text, "verdict": "ok",
            "claims": [{"claim": "Neon is between the two", "kind": "comparison", "verdict": "supported",
                        "source_ref": ref}]}


def _run(d, *extra):
    return subprocess.run([sys.executable, SCRIPT, str(d)] + list(extra), capture_output=True, text=True)


def test_a_checked_and_passed_script_is_ok(tmp_path):
    _film(tmp_path)
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon.")])
    r = _run(tmp_path)
    assert r.returncode == 0, r.stdout


def test_no_fact_check_is_red_not_skipped(tmp_path):
    _film(tmp_path)
    r = _run(tmp_path)
    assert r.returncode == 1 and "no fact_check.json" in r.stdout


def test_a_line_edited_after_the_check_reads_unchecked(tmp_path):
    _film(tmp_path, lines=("What changes is how deep they think.",))
    _check(tmp_path, [_ok("What changes is how strong they are.")])
    r = _run(tmp_path)
    assert r.returncode == 1 and "UNCHECKED" in r.stdout and "how deep they think" in r.stdout


def test_whitespace_alone_is_not_an_edit(tmp_path):
    _film(tmp_path, lines=("Neon sits  between\nHydrogen and Carbon.",))
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon.")])
    assert _run(tmp_path).returncode == 0


@pytest.mark.parametrize("verdict", ["overreach", "unsupported", "wrong", "contradiction"])
def test_a_claim_that_is_not_supported_is_red_even_if_the_item_says_ok(tmp_path, verdict):
    _film(tmp_path, lines=("Each has a dial, from low to extra high.",))
    item = _ok("Each has a dial, from low to extra high.")
    item["claims"][0]["verdict"] = verdict
    _check(tmp_path, [item])
    r = _run(tmp_path)
    assert r.returncode == 1 and verdict in r.stdout


def test_an_item_marked_fix_is_red_and_shows_the_fix(tmp_path):
    _film(tmp_path, lines=("Each has a dial, from low to extra high.",))
    item = _ok("Each has a dial, from low to extra high.")
    item.update(verdict="fix", fix="Each has a thinking dial; Carbon's stops at high.")
    _check(tmp_path, [item])
    r = _run(tmp_path)
    assert r.returncode == 1 and "Carbon's stops at high" in r.stdout


def test_a_quote_that_is_not_in_the_captured_page_does_not_pass(tmp_path):
    # the checker cannot pass a claim on a quote nobody captured
    _film(tmp_path)
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon.", ref="neon-docs-page#differ by thinking depth")])
    r = _run(tmp_path)
    assert r.returncode == 1 and "does not resolve" in r.stdout


def test_a_supported_claim_without_a_ref_is_red(tmp_path):
    _film(tmp_path)
    item = _ok("Neon sits between Hydrogen and Carbon.")
    item["claims"][0]["source_ref"] = ""
    _check(tmp_path, [item])
    assert "no source_ref" in _run(tmp_path).stdout


def test_stated_labels_are_checked_and_demo_labels_are_not(tmp_path):
    _film(tmp_path, copy_ok={"Carbon caps at high": "carbon docs", "find the bug": "demo: our prompt"})
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon.")])
    r = _run(tmp_path)
    assert r.returncode == 1 and "Carbon caps at high" in r.stdout and "find the bug" not in r.stdout
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon."),
                      _ok("Carbon caps at high", ref="neon-docs-page#cap at high")])
    assert _run(tmp_path).returncode == 0


def test_post_texts_are_checked_line_by_line(tmp_path):
    _film(tmp_path)
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon.")])
    t = tmp_path / "post.txt"
    t.write_text("Gemini 4 is split by thinking depth\n\n")
    r = _run(tmp_path, "--texts", str(t))
    assert r.returncode == 1 and "split by thinking depth" in r.stdout


def test_nothing_to_judge_is_said_not_passed(tmp_path):
    r = _run(tmp_path)
    assert r.returncode == 2 and "NOTHING TO JUDGE" in r.stdout


def test_film_qc_runs_it_before_the_render():
    import film_qc
    assert "facts" in film_qc.PAGE_CHECKS and "facts" in film_qc.FILM_WIDE


# ── sources.py fetch: a page is captured in its own words, never as notes (the Gemini 4 film's 600-character notes)
def test_page_text_keeps_the_words_and_drops_the_code():
    html = ("<html><head><style>p{x:1}</style><script>var a='Hidden'</script></head><body>"
            "<h1>Gemini 4 Neon</h1><p>Neon sits between <b>Hydrogen</b> and Carbon.</p><!-- note -->"
            "<p>Price&nbsp;$3 &amp; up</p></body></html>")
    t = sources.page_text(html)
    assert t.splitlines() == ["Gemini 4 Neon", "Neon sits between Hydrogen and Carbon.", "Price $3 & up"]


def test_fetch_renders_a_script_shell_and_marks_the_capture(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "_get", lambda url, timeout=30: "<html><body><div id=app></div></body></html>")
    monkeypatch.setattr(sources, "_rendered", lambda url, timeout=90: "<p>" + "The thinking level sets depth. " * 80 + "</p>")
    m = sources.fetch(str(tmp_path), "thinking-page", "https://example.test/thinking", tier="primary")
    assert m["captured"] == "fetched" and m["via"] == "headless chrome" and m["chars"] > 1500
    assert sources.resolve(str(tmp_path), "thinking-page#thinking level sets depth")[0]


def test_fetch_refuses_when_no_page_came_back(tmp_path, monkeypatch):
    def boom(url, timeout=30):
        raise OSError("blocked")
    monkeypatch.setattr(sources, "_get", boom)
    monkeypatch.setattr(sources, "_rendered", lambda url, timeout=90: "")
    with pytest.raises(RuntimeError, match="no readable page"):
        sources.fetch(str(tmp_path), "x", "https://example.test/x")
    assert not sources.load(str(tmp_path))


def test_every_label_the_page_shows_is_checked_not_only_declared_ones(tmp_path):
    # the Earth-interior check (2026-12-12): "约104°" and "固体" were on screen, sourced, and outside copy_ok.json
    _film(tmp_path, lines=("Neon sits between Hydrogen and Carbon.",))
    json.dump({"film.html": ["Neon sits between", "Thinking harder costs time and money", "$3", "7 s"]},
              open(tmp_path / "_copy_seen.json", "w"))
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon.")])
    r = _run(tmp_path)
    assert r.returncode == 1 and "Thinking harder costs time and money" in r.stdout
    assert '"Neon sits between"' not in r.stdout          # a caption: an excerpt of its spoken line
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon."),
                      _ok("Thinking harder costs time and money", ref="neon-docs-page#cap at high")])
    assert _run(tmp_path).returncode == 0


def test_a_declared_demo_value_the_page_shows_is_not_called_unchecked(tmp_path):
    """The Costco film (2026-12-27): "US$100.00" on the till, declared `demo` in copy_ok.json, came back UNCHECKED once
    film_copy_qa had read the page. The page showing it is no new claim; what is not declared still is."""
    _film(tmp_path, copy_ok={"US$100.00": "demo: the basket's total on the till"})
    _check(tmp_path, [_ok("Neon sits between Hydrogen and Carbon.")])
    json.dump({"film.html": ["US$100.00", "Net sales doubled"]}, open(tmp_path / "_copy_seen.json", "w"))
    r = _run(tmp_path)
    assert r.returncode == 1 and "US$100.00" not in r.stdout and "Net sales doubled" in r.stdout


def test_words_checked_with_their_picture_are_checked(tmp_path):
    """Three Kingdoms (2026-12-31): a letter's "800,000" struck out over "220,000 to 240,000" had passed as a picture, and the
    same words came back UNCHECKED as a label before the render"""
    _film(tmp_path)
    line, pic = _ok("Neon sits between Hydrogen and Carbon."), _ok('[picture] "800,000" struck out over \u201c220,000 to 240,000\u201d on the letter')
    json.dump({"film.html": ["220,000 to 240,000", "Net sales doubled"]}, open(tmp_path / "_copy_seen.json", "w"))
    _check(tmp_path, [line, pic])
    r = _run(tmp_path)
    assert r.returncode == 1 and "Net sales doubled" in r.stdout and "UNCHECKED" in r.stdout and "240,000" not in r.stdout
    _check(tmp_path, [line, dict(pic, verdict="fix", fix="count again", fixed="counted")])      # what was changed since is not
    assert '"220,000 to 240,000"' in _run(tmp_path).stdout


def test_a_picture_marked_wrong_is_red_until_somebody_says_what_they_changed_and_saw(tmp_path):
    """drawn films, 2026-12-30: three pictures were marked `fix` (a Roman in armour 150 years early) and the gate said OK"""
    _film(tmp_path)
    line = "Neon sits between Hydrogen and Carbon."
    pic = {"id": "p2", "where": "picture", "text": "shot plan: his left eye closed", "verdict": "fix", "fix": "close the right eye", "claims": []}
    _check(tmp_path, [_ok(line), pic])
    r = _run(tmp_path)
    assert r.returncode == 1 and "close the right eye" in r.stdout
    _check(tmp_path, [_ok(line), dict(pic, where="screen", text="[picture, shot plan] his left eye closed")])
    assert _run(tmp_path).returncode == 1                                     # the way the first checkers wrote it
    _check(tmp_path, [_ok(line), dict(pic, fixed="the right eye, frame 90")])
    r = _run(tmp_path)
    assert r.returncode == 0 and "not by the checker again" in r.stdout
    _check(tmp_path, [_ok(line), dict(pic, verdict="ok")])
    assert _run(tmp_path).returncode == 0
