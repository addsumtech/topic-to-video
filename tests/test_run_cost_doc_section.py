"""run_cost (where a run's time and tokens went, 2026-12-10) and doc_section (read a doc by part, not whole): the Meta
Muse run was 62 % re-reading context, filled by whole references and re-opened files."""
import json
import os

import doc_section
import run_cost


def _w(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def _turn(mid, agent, ts, cr, out, tools=(), desc=""):
    d = {"type": "assistant", "timestamp": ts, "message": {"id": mid, "usage": {
        "input_tokens": 1, "output_tokens": out, "cache_read_input_tokens": cr, "cache_creation_input_tokens": 1000,
        "cache_creation": {"ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 0}},
        "content": [{"type": "tool_use", "id": t, "name": n, "input": {"command": c}} for t, n, c in tools]}}
    if agent:
        d.update(agent_id=agent, task_description=desc)
    return d


def _result(tid, text):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def test_a_headless_run_is_split_by_agent_and_scaled_to_its_own_total(tmp_path, capsys):
    p = tmp_path / "run.jsonl"
    _w(p, [_turn("m1", None, "2026-12-10T10:00:00Z", 10000, 50, [("t1", "Bash", "cat references/huge.md")]),
           _result("t1", "x" * 30000),
           _turn("m2", "a1", "2026-12-10T10:01:00Z", 90000, 50, desc="Fix pass"),
           _turn("m2", "a1", "2026-12-10T10:01:00Z", 90000, 400, desc="Fix pass"),   # the same streamed message
           _turn("m3", "a1", "2026-12-10T10:11:00Z", 120000, 50, desc="Fix pass"),
           {"type": "result", "model_usage_since_last_result": {"m": {"costUSD": 2.0, "inputTokens": 3,
            "outputTokens": 500, "cacheReadInputTokens": 220000, "cacheCreationEphemeral5mInputTokens": 3000}}}])
    assert run_cost.main([str(p)]) == 0
    out = capsys.readouterr().out
    assert "3 turns, $2.00 in all" in out                                   # m2 counted once
    fix = next(ln for ln in out.splitlines() if ln.startswith("a1"))
    assert "Fix pass" in fix and " 2 " in fix and "10" in fix and "$1." in fix   # 2 turns, 10 min, most of the cost
    assert "re-reading context" in out and "30k  Bash" in out and "cat references/huge.md" in out


def test_an_interactive_session_reads_its_subagents_and_names_no_price(tmp_path, capsys):
    p = tmp_path / "s.jsonl"
    _w(p, [_turn("m1", None, "2026-12-10T10:00:00Z", 5000, 10)])
    sub = tmp_path / "s" / "subagents"
    sub.mkdir(parents=True)
    _w(sub / "agent-abc.jsonl", [_turn("m9", None, "2026-12-10T10:05:00Z", 50000, 10)])
    (sub / "agent-abc.meta.json").write_text(json.dumps({"description": "Design the film"}))
    assert run_cost.main([str(p)]) == 0
    out = capsys.readouterr().out
    assert "Design the film" in out and "$" not in out and "%" in out


def test_no_turns_or_no_file_is_a_usage_error(tmp_path):
    p = tmp_path / "empty.jsonl"
    p.write_text("")
    assert run_cost.main([str(p)]) == 2 and run_cost.main([str(tmp_path / "missing.jsonl")]) == 2


DOC = """# Toolbox
intro
## Voice (step 4)
**The audition.** hear five lines
more about the audition
**The pick.** choose
```
**Not a part.** inside a fence
```
## Building (step 6)
**Pages.** one film.html
"""


def test_a_doc_is_read_by_part(tmp_path, capsys):
    p = tmp_path / "t.md"
    p.write_text(DOC)
    assert doc_section.main([str(p), "the audition"]) == 0
    assert capsys.readouterr().out.strip() == "**The audition.** hear five lines\nmore about the audition"
    assert doc_section.main([str(p), "voice"]) == 0                          # a heading takes its bold parts with it
    out = capsys.readouterr().out
    assert "The pick" in out and "Not a part" in out and "Building" not in out
    assert doc_section.main([str(p), "--toc"]) == 0
    toc = capsys.readouterr().out
    assert "Pages" in toc and "Not a part" not in toc                      # a fenced line is not a part
    assert doc_section.main([str(p), "nothing like it"]) == 1
    assert doc_section.main([str(p)]) == 2


def test_a_named_list_item_opens_too(tmp_path, capsys):
    p = tmp_path / "t.md"
    p.write_text("# Kit\n## Rendering\n- **First.** one\n- **A second aspect** (any other size): the page\n  re-composed\n\n  - its caption\n- **Third.** no\n")
    assert doc_section.main([str(p), "a second aspect"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("- **A second aspect**") and "its caption" in out and "Third" not in out and "First" not in out


def test_every_part_the_docs_send_a_reader_to_can_be_opened():
    """Two parts the designer and the builder are sent to by name could not be opened with doc_section.py: they were list
    items (audit, 2026-12-29)."""
    import glob
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cite = re.compile(r'(?:`?references/([\w-]+)\.md`?|\b(toolbox|build-rules)\b)\s*[,:(]?\s*"([A-Z][^"]{2,80})"')
    alias, seen, lost = {"toolbox": "director-toolbox", "build-rules": "build-rules"}, 0, []
    for f in [os.path.join(root, "SKILL.md")] + [x for d in ("agents/*.md", "references/*.md", "scripts/*.py")
                                                 for x in sorted(glob.glob(os.path.join(root, d)))]:
        for m in cite.finditer(open(f, encoding="utf-8").read()):
            doc = os.path.join(root, "references", (m.group(1) or alias[m.group(2)]) + ".md")
            title = " ".join(m.group(3).split()).strip(" .,")
            lines, seen = open(doc, encoding="utf-8").read().splitlines(), seen + 1
            if not doc_section.find(doc_section.parts(lines), title) and not doc_section.item(lines, title):
                lost.append("%s: %s, %r" % (os.path.basename(f), os.path.basename(doc), title))
    assert seen > 40 and not lost, lost
