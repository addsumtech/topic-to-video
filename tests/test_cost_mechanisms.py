"""Cost mechanisms measured on the 2026-12-19 rail-film arms and benches (cost = turns x context):
- wait_until: a subagent's prompt cache lives 5 min; a wait past it re-wrote the whole context at 1.25x
  (12.9 % of 121 subagents' cost). A wait in slices under 5 min keeps the cache warm.
- run_cost --stage: the cost of the stage just finished against a measured budget, during the run, not after."""
import json
import os
import subprocess
import sys
import threading
import time

import run_cost
import wait_until

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))


# ---------------------------------------------------------------- wait_until
def _wait(*args):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, "wait_until.py")] + list(args),
                          capture_output=True, text=True, timeout=30)


def test_a_condition_already_true_returns_at_once(tmp_path):
    f = tmp_path / "fact_check.json"
    f.write_text("{}")
    t = time.time()
    r = _wait("--exists", str(f), "--slice", "5")
    assert r.returncode == 0 and time.time() - t < 3


def test_a_slice_that_ends_still_waiting_exits_3_so_the_next_turn_comes_before_the_cache_expires(tmp_path):
    r = _wait("--exists", str(tmp_path / "never"), "--slice", "1")
    assert r.returncode == 3 and "still waiting" in r.stdout


def test_a_file_that_appears_during_the_slice_ends_the_wait(tmp_path):
    f = tmp_path / "done.txt"
    threading.Timer(0.8, lambda: f.write_text("x")).start()
    r = _wait("--exists", str(f), "--slice", "10")
    assert r.returncode == 0


def test_a_log_line_and_a_finished_process_end_the_wait(tmp_path):
    log = tmp_path / "render.log"
    log.write_text("frame 10\nrendered 900 frames\n")
    assert _wait("--match", "rendered \\d+ frames", str(log), "--slice", "2").returncode == 0
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    assert _wait("--gone", str(p.pid), "--slice", "2").returncode == 0
    assert _wait("--gone", str(os.getpid()), "--slice", "1").returncode == 3


def test_wait_until_refuses_a_slice_the_cache_would_not_survive_and_bad_usage(tmp_path):
    assert _wait("--exists", str(tmp_path / "x"), "--slice", "400").returncode == 2
    assert _wait("--slice", "2").returncode == 2
    assert wait_until.SLICE_MAX < 300


# ---------------------------------------------------------------- run_cost --stage
def _turn(mid, ts, cr, cw, out, tools=(), h1=False):
    cc = {"ephemeral_5m_input_tokens": 0 if h1 else cw, "ephemeral_1h_input_tokens": cw if h1 else 0}
    return {"type": "assistant", "timestamp": ts, "message": {"id": mid, "usage": {
        "input_tokens": 1, "output_tokens": out, "cache_read_input_tokens": cr, "cache_creation_input_tokens": cw,
        "cache_creation": cc},
        "content": [{"type": "tool_use", "id": t, "name": n, "input": {"command": c}} for t, n, c in tools]}}


def _result(tid, text):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def _session(tmp_path, rows, sub_rows=None):
    p = tmp_path / "sess.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    if sub_rows:
        d = tmp_path / "sess" / "subagents"
        d.mkdir(parents=True)
        (d / "agent-fc1.jsonl").write_text("\n".join(json.dumps(r) for r in sub_rows) + "\n")
        (d / "agent-fc1.meta.json").write_text(json.dumps({"description": "Fact-check script"}))
    return p


def test_a_stage_counts_only_what_ran_since_the_previous_stage_check(tmp_path, capsys):
    rows = [_turn("m1", "2026-12-19T10:00:00Z", 40000, 45000, 100, [("t1", "Bash", "cat sources/cwr_en.txt")]),
            _result("t1", "x" * 60000),
            _turn("m2", "2026-12-19T10:01:00Z", 90000, 20000, 100,
                  [("t2", "Bash", "python3 scripts/run_cost.py --stage understand")]),
            _result("t2", "stage understand: ..."),
            _turn("m3", "2026-12-19T10:02:00Z", 110000, 1000, 100, [("t3", "Bash", "python3 scripts/pace.py f")]),
            _result("t3", "ok"),
            _turn("m4", "2026-12-19T10:03:00Z", 111000, 1000, 100,
                  [("t4", "Bash", "python3 scripts/run_cost.py --stage script")])]
    sub = [_turn("s1", "2026-12-19T10:02:10Z", 0, 45000, 2000), _turn("s2", "2026-12-19T10:02:40Z", 45000, 30000, 4000)]
    p = _session(tmp_path, rows, sub)
    assert run_cost.main(["--stage", "script", str(p)]) == 0
    out = capsys.readouterr().out
    # m3 + m4 in the main thread, s1 + s2 in the fact checker; nothing from before the "understand" check
    m3 = 1 + 1000 * 1.25 + 110000 * 0.1 + 500
    m4 = 1 + 1000 * 1.25 + 111000 * 0.1 + 500
    s = (1 + 45000 * 1.25 + 10000) + (1 + 30000 * 1.25 + 4500 + 20000)
    want = (m3 + m4 + s) / 1000
    line = next(ln for ln in out.splitlines() if ln.startswith("stage script"))
    assert "%.0fk" % want in line and "budget %dk" % run_cost.STAGE_BUDGET["script"] in line
    assert "main context 112k" in out and "1 agent" in out and "OVER" not in out


def test_an_over_budget_stage_names_what_filled_it_and_keeps_every_quality_step(tmp_path, capsys):
    rows = [_turn("m1", "2026-12-19T10:00:00Z", 0, 45000, 100, [("t1", "Bash", "cat sources/huge_capture.txt")]),
            _result("t1", "y" * 80000)]
    for i in range(2, 60):
        rows.append(_turn("m%d" % i, "2026-12-19T10:%02d:00Z" % i, 150000, 2000, 300))
    p = _session(tmp_path, rows)
    assert run_cost.main(["--stage", "understand", str(p)]) == 0
    out = capsys.readouterr().out
    assert "OVER" in out and "cat sources/huge_capture.txt" in out and "80k" in out
    assert "never drop" in out


def test_a_wait_past_the_cache_life_is_named_as_a_rewrite(tmp_path, capsys):
    rows = [_turn("m1", "2026-12-19T10:00:00Z", 100000, 1000, 100),
            _turn("m2", "2026-12-19T10:09:00Z", 18000, 140000, 100)]   # 9 min later: the whole context written again
    p = _session(tmp_path, rows)
    assert run_cost.main(["--stage", "design", str(p)]) == 0
    out = capsys.readouterr().out
    assert "cache expired" in out and "9 min" in out and "wait_until.py" in out


def test_a_build_stage_per_sequence_and_an_unmeasured_stage(tmp_path, capsys):
    p = _session(tmp_path, [_turn("m1", "2026-12-19T10:00:00Z", 0, 45000, 100)])
    assert run_cost.main(["--stage", "build:hook", str(p)]) == 0
    assert "budget %dk" % run_cost.STAGE_BUDGET["build"] in capsys.readouterr().out
    assert run_cost.main(["--stage", "sound", str(p)]) == 0
    assert "no measured budget" in capsys.readouterr().out


def test_the_live_transcript_is_found_from_the_session_id(tmp_path, monkeypatch, capsys):
    proj = tmp_path / ".claude" / "projects" / "-x"
    proj.mkdir(parents=True)
    (proj / "abc-123.jsonl").write_text(json.dumps(_turn("m1", "2026-12-19T10:00:00Z", 0, 45000, 100)) + "\n")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "abc-123")
    assert run_cost.main(["--stage", "understand"]) == 0
    assert "stage understand" in capsys.readouterr().out
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "nope")
    assert run_cost.main(["--stage", "understand"]) == 2
