

# ── a number's separators are the number (audit 2026-11-15, step 8): the matcher stripped them with the other
# punctuation, so a cited '3.5' supported '售价35元' and the anti-fabrication gate passed an invented figure
def test_a_decimal_point_or_a_range_dash_is_kept_between_digits():
    import sources as s
    for anchor, page, want in (("3.5", "售价35元", False), ("2-3", "23天", False), ("35", "1350 元", False),
                               ("28,800", "每小时28800拍", True), ("28800", "28,800 拍", True),
                               ("3.5 kg", "重 3.5kg", True), ("2–3", "2-3 天", True),
                               ("Version 1 (21", "Version 1 (21 × 21 modules)", True)):
        assert s._contains(s._norm(page), s._norm(anchor)) is want, (anchor, page)


def test_a_range_is_given_by_both_its_ends():
    import sources as s
    assert s.supports_number(s._norm("Above 1 or 2 kHz, every headset"), "1-2")
    assert not s.supports_number(s._norm("Above 1 kHz"), "1-2")
    assert s.number_groups("售价 3.5 元，2–3 天，28,800 拍") == ["3.5", "2-3", "28800"]


def test_a_source_that_spells_a_number_supports_the_digits():
    # the Airbnb brief: "1 billion reviews" against a source's "more than one billion reviews" (2026-11-25)
    import sources as s
    p = s._norm(s.spell_digits("AI review highlights over more than one billion reviews, in twenty-one languages"))
    assert s.supports_number(p, "1") and s.supports_number(p, "21")
    assert not s.supports_number(p, "2")
    assert s.spell_digits("someone, oneself, alone") == "someone, oneself, alone"


def test_a_fetched_pdf_is_stored_as_its_text_never_its_bytes(tmp_path, monkeypatch):
    """The LLM bench (2026-12-18): the GPT-2 paper was stored as raw `%PDF-1.5` bytes in a .txt, which no anchor can
    match. A PDF is read as text (pdftotext, else pypdf), or refused by name."""
    import io
    import sources as s
    pypdf = __import__("pytest").importorskip("pypdf")
    w = pypdf.PdfWriter()
    w.add_blank_page(200, 200)
    buf = io.BytesIO()
    w.write(buf)
    blank = buf.getvalue()

    class R(io.BytesIO):
        headers = type("H", (), {"get_content_type": lambda self: "application/pdf",
                                 "get_content_charset": lambda self: None})()
        def __enter__(self): return self                       # noqa: E704
        def __exit__(self, *a): return False                   # noqa: E704
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=30: R(blank))
    with __import__("pytest").raises(RuntimeError, match="PDF"):
        s.fetch(str(tmp_path), "paper", "https://example.test/paper.pdf")
    assert not (tmp_path / "sources" / "paper.txt").exists()
    monkeypatch.setattr(s, "pdf_text", lambda data: "Language models are unsupervised multitask learners. " * 40)
    m = s.fetch(str(tmp_path), "paper", "https://example.test/paper.pdf")
    body = (tmp_path / "sources" / "paper.txt").read_text()
    assert m["kind"] == "pdf" and body.startswith("Language models") and "%PDF" not in body


def test_the_sources_folder_given_as_the_film_folder_resolves_to_the_film(tmp_path):
    """`sources.py add film/sources` wrote film/sources/sources/index.json, an index no check reads (LLM bench)."""
    import sources as s
    s.add(str(tmp_path / "sources"), "x", "a passage", "https://example.test", "web")
    assert (tmp_path / "sources" / "index.json").is_file() and not (tmp_path / "sources" / "sources").exists()
    assert "x" in s.load(str(tmp_path))


def test_a_figure_said_in_another_unit_is_the_same_figure():
    """The Costco brief (2026-12-26): a filing in millions prints 297,247; its Chinese line says 2972.47亿 and was refused."""
    import sources as s
    doc = "CONSOLIDATED STATEMENTS OF INCOME (amounts in millions, except per share data)"
    for claim, passage, documents, missing in (
            ("净销售额 2972.47亿美元", "$ 297,247 $ 269,912", [doc], []), ("会员费 59亿", "increased 11% to $5,907", [doc], []),
            ("5.9 billion in fees", "$5,907 million", [], []), ("14亿人", "1.4 billion people", [], []),
            ("2-3亿", "200-300 million", [], []),
            ("2972.47亿", "297,247", ["no scale is declared"], ["2972.47"]), ("2872亿", "297,247", [doc], ["2872"]),
            ("约3万亿", "297,247", [doc], ["3"]), ("售价35元", "3.5", [doc], ["35"]), ("2-4亿", "200-300 million", [], ["2-4"])):
        assert s.unsupported_numbers(claim, [passage], documents) == missing, (claim, passage)


def test_a_fetch_says_what_it_is_and_never_poses_as_a_browser(monkeypatch):
    """It called itself "Mozilla/5.0 (Macintosh) topic-to-video sources" (found 2026-12-27)."""
    import urllib.request
    import sources
    seen = []

    class R:
        headers = type("H", (), {"get_content_type": staticmethod(lambda: "text/html"),
                                 "get_content_charset": staticmethod(lambda: "utf-8")})
        def read(self): return b"<p>ok</p>"
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: seen.append(req.get_header("User-agent")) or R())
    sources._get("https://example.org/")
    assert seen[0].startswith("topic-to-video-skill/") and "Mozilla" not in seen[0]


def test_a_page_that_says_forbidden_or_not_found_is_never_a_source(tmp_path, monkeypatch):
    """A 403 fell through to the browser, which drew the "forbidden" page, stored as the source's words (audit, 2026-12-29)."""
    import urllib.error
    import urllib.request
    import pytest
    import sources
    for code, reason in ((403, "Forbidden"), (404, "Not Found"), (503, "Service Unavailable")):
        def answer(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, code, reason, {}, None)
        monkeypatch.setattr(urllib.request, "urlopen", answer)
        with pytest.raises(RuntimeError, match="%d %s" % (code, reason)):
            sources.fetch(str(tmp_path), "s1", "https://example.org/paper")
    assert not (tmp_path / "sources").exists() or not list((tmp_path / "sources").glob("s1*"))


def test_sources_captured_side_by_side_are_all_in_the_index(tmp_path):
    import sources
    # a film's twelve pages fetched at once: the index lost most of them and was no JSON at the end (2026-12-31)
    import os, subprocess, sys
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "sources.py")
    (tmp_path / "x.txt").write_text("what the page says " * 20)
    ps = [subprocess.Popen([sys.executable, here, "add", str(tmp_path), "--sid", "s%02d" % i, "--origin", "x", "--kind", "web",
                            "--title", "t" * (i * 40), "--tier", "primary", "--fetched", "2026-12-31", "--text-file",
                            str(tmp_path / "x.txt")], stdout=subprocess.DEVNULL) for i in range(12)]
    assert [p.wait() for p in ps] == [0] * 12
    assert sorted(sources.load(str(tmp_path))) == ["s%02d" % i for i in range(12)]


def test_a_damaged_index_is_said_and_never_written_over(tmp_path):
    import pytest
    import sources
    sources.add(str(tmp_path), "a", "what the page says", "x")
    idx = tmp_path / "sources" / "index.json"
    idx.write_text(idx.read_text() + "}")
    with pytest.raises(ValueError, match="damaged"):
        sources.add(str(tmp_path), "b", "more", "x")
    assert idx.read_text().endswith("}}")
