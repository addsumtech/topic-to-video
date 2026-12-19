"""fact_pack: the rail-film fact-checkers (2026-12-19) spent most of their 16 turns grepping 180k characters of
captures and shaping fact_check.json until its texts and anchors resolved."""
import json

import fact_pack
import sources


def _film(tmp_path):
    f = tmp_path / "film"
    f.mkdir()
    (f / "script.json").write_text(json.dumps({"language": "en", "sequences": [{"name": "hook", "lines": [
        {"id": "l01", "text": "A 100 metre rail grows by about 1.2 millimetres for every degree."},
        {"id": "l02", "text": "So engineers clamp it to the sleepers."},
        {"id": "l03", "text": "钢轨焊成一根，几乎没有缝。"}]}]}, ensure_ascii=False))
    filler = "\n".join("Unrelated paragraph %d about signalling and timetables." % i for i in range(200))
    sources.add(str(f), "thermal", filler + "\nSteel expands by 12 x 10^-6 per kelvin, so a 100 m rail grows about "
                "1.2 mm per degree.\n" + filler, "https://example.org/a", tier="reference")
    sources.add(str(f), "fasten", "Rail fastenings clamp the rail to the sleepers so it cannot move.\n" + filler,
                "https://example.org/b", tier="primary")
    sources.add(str(f), "xinhua", "无缝线路把钢轨焊成一根长轨，几乎没有缝隙。\n其他内容。", "https://example.org/c", tier="secondary")
    (f / "brief.json").write_text(json.dumps({"evidence": [
        {"claim": "Fastenings stop the rail moving", "source_ref": "fasten#clamp the rail to the sleepers"}]}))
    (f / "copy_ok.json").write_text(json.dumps({"1.2 mm / degree": "source: thermal", "Demo City": "demo"}))
    return f


def test_the_pack_puts_each_lines_candidate_passages_under_it_with_anchors_that_resolve(tmp_path):
    f = _film(tmp_path)
    assert fact_pack.main([str(f)]) == 0
    pack = (f / "fact_pack.md").read_text()
    l01 = pack[pack.index("### l01"):pack.index("### l02")]
    assert "thermal" in l01 and "1.2 mm per degree" in l01
    l03 = pack[pack.index("### l03"):]
    assert "xinhua" in l03.split("###")[1]
    for ref in fact_pack.anchors(pack):
        assert sources.resolve(str(f), ref)[0], ref
    assert "fasten#clamp the rail to the sleepers" in pack         # the brief's own citations, resolved
    assert "1.2 mm / degree" in pack and "Demo City" not in pack   # labels to check; a demo label is not one
    sk = json.loads(pack.split("```json")[1].split("```")[0])
    assert [i["text"] for i in sk["items"]][:3] == [
        "A 100 metre rail grows by about 1.2 millimetres for every degree.",
        "So engineers clamp it to the sleepers.", "钢轨焊成一根，几乎没有缝。"]


def test_the_pack_stays_small_on_long_sources(tmp_path):
    f = _film(tmp_path)
    assert fact_pack.main([str(f), "--per-line", "2"]) == 0
    pack = (f / "fact_pack.md").read_text()
    total = sum(len(sources.text_of(str(f), s) or "") for s in sources.load(str(f)))
    assert len(pack) < total / 2
    assert "Unrelated paragraph 150" not in pack


def test_a_film_with_nothing_to_check_is_a_usage_error(tmp_path):
    (tmp_path / "empty").mkdir()
    assert fact_pack.main([str(tmp_path / "empty")]) == 2
