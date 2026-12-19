#!/usr/bin/env python3
"""run_cost — where a film run's time and tokens went, per agent, and what filled the context.

    python3 scripts/run_cost.py <run.jsonl>          # a headless run (claude -p --output-format stream-json)
    python3 scripts/run_cost.py <session.jsonl>      # an interactive session transcript (~/.claude/projects/...);
                                                     # its subagents (<session>/subagents/*.jsonl) are read too
    python3 scripts/run_cost.py --stage <name> [<session.jsonl>]   # DURING a run: the stage just finished

WHY. A film's cost is turns x context: every turn re-reads the whole context from the cache. Measured on the Meta
Muse run (2026-12-10: 117 min, $34.66, 437 turns): re-reading context was ~62 % of the cost, output (with thinking)
~20 %, cache writes ~18 %; most agents ended at 250-325 k tokens of context, filled by whole skill docs read with
cat/sed (290 k characters across seven agents), the film's own files read again (187 k) and 151 image reads. Without a
measurement every "this run took long" is a guess; with one, a change to the skill is checked against the last run.
A slide-maker promo (2026-12-09): the high-effort designer that also blocked and built took 307 min and ~75 % of the
tokens, ~16 turns of ~15 min reasoning, ten on blocking and fixes; its files were ~40k of the 495k tokens it wrote.

Per agent: turns, wall-clock minutes, context at its end, and its share of the run in token-class units (input 1,
output 5, cache read 0.1, cache write 1.25 for 5 min and 2 for 1 h: the published ratios between the classes). A
headless run reports its total cost, and the shares are scaled to it in dollars; an interactive transcript has no
total, so it prints shares only (no price is assumed). Then the tool output that entered the context, by kind, and the
largest single results with the command that produced them: the place to cut first.

--stage, at the end of each director step (understand, script, design, animatic, build:<sequence>, sound, deliver):
the cost of everything that ran since the previous --stage call (the main thread and every agent it dispatched),
against that stage's budget, the main thread's context now, and any wait that outlived the prompt cache (the whole
context written again). Without a path it reads the live session (CLAUDE_CODE_SESSION_ID's transcript). Over budget,
it names the largest things that entered the context in that stage: look at them before going on. A budget is never
a reason to drop a quality step; it is a reason to find what was read, carried or re-written for nothing.

Exit 0 printed · 2 usage error, no such file or no assistant turns in it.
"""
import collections
import glob
import re
import json
import os
import sys

_USAGE = "usage: run_cost.py <run.jsonl | session.jsonl> | --stage <name> [session.jsonl]"
# Per-stage budgets in token-class units (k), from the two rail-film arms of 2026-12-19 (60 s explainer, director
# path; scripts/run_cost.py's units): understand 437/454k, script + fact check + voice 700/727k, design (designer +
# keyframe review) 1037/1185k (the QR bench's 1653k), one sequence built 595/669k (the QR builder's 2126k, with a
# cache re-write and a keyframe revision). Budget = ~1.5x the arms, so a stage done right never meets it; the stages
# with no measured run (intake, animatic, sound, deliver) are reported without one.
STAGE_BUDGET = {"understand": 700, "script": 1100, "design": 1800, "build": 1000}
_MARK = re.compile(r"run_cost\.py\b.*?--stage[ =]+([\w:.-]+)")
W = {"input_tokens": 1.0, "output_tokens": 5.0, "cache_read_input_tokens": 0.1,
     "ephemeral_5m_input_tokens": 1.25, "ephemeral_1h_input_tokens": 2.0}


def _units(u):
    """Token-class units of one turn; a usage without the 5 min / 1 h split counts its cache writes as 5 min."""
    split = u.get("ephemeral_5m_input_tokens", 0) + u.get("ephemeral_1h_input_tokens", 0)
    rest = max(0, u.get("cache_creation_input_tokens", 0) - split)
    return sum(u.get(k, 0) * w for k, w in W.items()) + rest * W["ephemeral_5m_input_tokens"]


def _tool_label(name, inp):
    arg = inp.get("command") or inp.get("file_path") or inp.get("description") or inp.get("prompt") or ""
    return name, " ".join(str(arg).split())[:110]


def read(path):
    """(turns, results, total_usd): turns {(agent, message id): {...}} with the largest usage seen for each field
    (a streamed message repeats its id), results [(agent, tool, arg, chars, is_image)]."""
    files = [(path, None)]
    sub = os.path.join(os.path.splitext(path)[0], "subagents")
    for f in sorted(glob.glob(os.path.join(sub, "agent-*.jsonl"))):
        aid = os.path.basename(f)[len("agent-"):-len(".jsonl")]
        meta = f[:-len(".jsonl")] + ".meta.json"
        desc = ""
        if os.path.isfile(meta):
            m = json.load(open(meta, encoding="utf-8"))
            desc = m.get("description") or m.get("agentType") or ""
        files.append((f, (aid, desc)))
    turns, uses, results, total, totals, marks, use_ts = {}, {}, [], None, None, [], {}
    for f, sub_agent in files:
        for line in open(f, encoding="utf-8"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") == "result" and d.get("total_cost_usd") is not None:
                total = float(d["total_cost_usd"])
            if d.get("type") == "result":
                mu = d.get("model_usage_since_last_result") or d.get("modelUsage") or {}
                if mu:
                    total = total if total is not None else sum(float(v.get("costUSD", 0)) for v in mu.values())
                    # the run's own totals: a streamed turn's output count is partial, these are not
                    totals = {k: sum(v.get(src, 0) for v in mu.values()) for k, src in (
                        ("input_tokens", "inputTokens"), ("output_tokens", "outputTokens"),
                        ("cache_read_input_tokens", "cacheReadInputTokens"),
                        ("ephemeral_5m_input_tokens", "cacheCreationEphemeral5mInputTokens"),
                        ("ephemeral_1h_input_tokens", "cacheCreationEphemeral1hInputTokens"))}
            agent = sub_agent[0] if sub_agent else (d.get("agent_id") or "main")
            label = sub_agent[1] if sub_agent else (d.get("task_description") or d.get("subagent_type") or "")
            msg = d.get("message") or {}
            if d.get("type") == "assistant":
                t = turns.setdefault((agent, msg.get("id") or d.get("uuid")),
                                     {"agent": agent, "label": label, "ts": d.get("timestamp"), "u": {}})
                u = dict(msg.get("usage") or {})
                u.update(u.pop("cache_creation", None) or {})
                for k, v in u.items():
                    if isinstance(v, (int, float)):
                        t["u"][k] = max(t["u"].get(k, 0), v)
                for c in msg.get("content") or []:
                    if isinstance(c, dict) and c.get("type") == "tool_use":
                        uses[c.get("id")] = (agent,) + _tool_label(c.get("name", "?"), c.get("input") or {})
                        use_ts[c.get("id")] = d.get("timestamp") or ""
                        m = _MARK.search(str((c.get("input") or {}).get("command") or ""))
                        if m and agent == "main" and c.get("id") not in {x[2] for x in marks}:
                            marks.append((d.get("timestamp") or "", m.group(1), c.get("id")))
            elif d.get("type") == "user" and isinstance(msg.get("content"), list):
                for c in msg["content"]:
                    if not (isinstance(c, dict) and c.get("type") == "tool_result"):
                        continue
                    body = c.get("content")
                    img = isinstance(body, list) and any(isinstance(x, dict) and x.get("type") == "image" for x in body)
                    n = len(body) if isinstance(body, str) else len(json.dumps(body)) if not img else 0
                    a, name, arg = uses.get(c.get("tool_use_id"), (agent, "?", ""))
                    results.append((a, name, arg, n, img,
                                    d.get("timestamp") or use_ts.get(c.get("tool_use_id"), "")))
    read.marks = sorted(marks)
    return turns, results, total, totals


def report(path):
    turns, results, total, totals = read(path)
    if not turns:
        print("run_cost: no assistant turns in %s" % path, file=sys.stderr)
        return 2
    units = {k: _units(t["u"]) for k, t in turns.items()}
    all_u = sum(units.values()) or 1.0
    scale = (total / all_u) if total else None
    cls = collections.Counter()
    for u in ([totals] if totals else [t["u"] for t in turns.values()]):
        cls["re-reading context"] += u.get("cache_read_input_tokens", 0) * W["cache_read_input_tokens"]
        cls["output (incl. thinking)"] += u.get("output_tokens", 0) * W["output_tokens"]
        cls["writing context"] += _units(u) - u.get("cache_read_input_tokens", 0) * W["cache_read_input_tokens"] \
            - u.get("output_tokens", 0) * W["output_tokens"] - u.get("input_tokens", 0)
    print("%s: %d turns%s" % (os.path.basename(path), len(turns), ", $%.2f in all" % total if total else ""))
    cls_all = sum(cls.values()) or 1.0
    print("by token class: " + ", ".join("%s %.0f %%" % (k, 100 * v / cls_all) for k, v in cls.most_common()))
    agents = collections.OrderedDict()
    for k, t in sorted(turns.items(), key=lambda kv: kv[1]["ts"] or ""):
        a = agents.setdefault(t["agent"], {"label": t["label"], "n": 0, "u": 0.0, "t0": t["ts"], "t1": t["ts"], "ctx": 0})
        a["n"] += 1
        a["u"] += units[k]
        a["t1"] = t["ts"] or a["t1"]
        a["ctx"] = (t["u"].get("cache_read_input_tokens", 0) + t["u"].get("cache_creation_input_tokens", 0)
                    + t["u"].get("input_tokens", 0))

    def minutes(a):
        from datetime import datetime
        try:
            f = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))  # noqa: E731
            return (f(a["t1"]) - f(a["t0"])).total_seconds() / 60
        except (TypeError, ValueError, AttributeError):
            return float("nan")
    print("\n%-14s %-34s %6s %6s %9s %8s" % ("agent", "task", "turns", "min", "ctx end", "share"))
    for aid, a in sorted(agents.items(), key=lambda kv: -kv[1]["u"]):
        share = "$%.2f" % (a["u"] * scale) if scale else "%.0f %%" % (100 * a["u"] / all_u)
        print("%-14s %-34s %6d %6.0f %8.0fk %8s" % (aid[:14], (a["label"] or "")[:34], a["n"], minutes(a),
                                                    a["ctx"] / 1000, share))
    kinds = collections.Counter()
    imgs = collections.Counter()
    for a, name, arg, n, img, _ in results:
        if img:
            imgs[arg] += 1
            continue
        kinds["Read (text)" if name == "Read" else name] += n
    print("\ntool output into the context: " + ", ".join("%s %dk chars" % (k, v // 1000) for k, v in kinds.most_common(6)))
    if imgs:
        print("images opened: %d (%d distinct; opened more than once: %d)"
              % (sum(imgs.values()), len(imgs), sum(1 for v in imgs.values() if v > 1)))
    print("largest results:")
    for a, name, arg, n, img, _ in sorted(results, key=lambda r: -r[3])[:8]:
        print("  %5dk  %-5s %-12s %s" % (n // 1000, name[:5], a[:12], arg))
    return 0


def _ctx(u):
    return u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("input_tokens", 0)


def _ts(s):
    from datetime import datetime
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError, AttributeError):
        return None


def live_session():
    """The running session's transcript: ~/.claude/projects/*/<CLAUDE_CODE_SESSION_ID>.jsonl, or None."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    hits = glob.glob(os.path.join(os.path.expanduser("~/.claude/projects"), "*", sid + ".jsonl")) if sid else []
    return max(hits, key=os.path.getmtime) if hits else None


def stage_report(path, name):
    turns, results, _, _ = read(path)
    if not turns:
        print("run_cost: no assistant turns in %s" % path, file=sys.stderr)
        return 2
    marks = list(read.marks)
    if marks and marks[-1][1] == name:          # this very call, already in the transcript
        marks.pop()
    start = marks[-1][0] if marks else ""
    win = [t for t in turns.values() if (t["ts"] or "") > start]
    spent = sum(_units(t["u"]) for t in win) / 1000
    main = sorted((t for t in turns.values() if t["agent"] == "main"), key=lambda t: t["ts"] or "")
    ctx = _ctx(main[-1]["u"]) / 1000 if main else 0
    agents = {t["agent"] for t in win if t["agent"] != "main"}
    budget = STAGE_BUDGET.get(name.split(":")[0])
    over = budget is not None and spent > budget
    print("stage %s: %.0fk units %s · main context %.0fk · %d turns in the main thread, %d in %d agent(s)%s"
          % (name, spent, "of budget %dk (%.0f %%)" % (budget, 100 * spent / budget) if budget else
             "(no measured budget for this stage)", ctx, sum(1 for t in win if t["agent"] == "main"),
             sum(1 for t in win if t["agent"] != "main"), len(agents), "  OVER BUDGET" if over else ""))
    by_agent = collections.defaultdict(list)
    for t in win:
        by_agent[t["agent"]].append(t)
    for a, ts in by_agent.items():          # a wait that outlived the cache: the whole context written again
        ts.sort(key=lambda t: t["ts"] or "")
        for prev, t in zip(ts, ts[1:]):
            gap = (_ts(t["ts"]) or 0) - (_ts(prev["ts"]) or 0)
            w5, w1 = t["u"].get("ephemeral_5m_input_tokens", 0), t["u"].get("ephemeral_1h_input_tokens", 0)
            if (gap > 300 and w5 > 30000) or (gap > 3600 and w1 > 30000):
                print("  cache expired in %s after a %.0f min wait: %.0fk of context written again; %s"
                      % (a, gap / 60, (w5 + w1) / 1000, "wait in slices with scripts/wait_until.py" if gap < 3000
                         else "past ~50 min one re-write is cheaper than slicing"))
    if ctx > 120 and name.split(":")[0] in ("design", "animatic", "build"):
        print("  the main thread carries %.0fk: every turn of a long stage re-reads it; a build or fix pass goes to "
              "a fresh agent with a short handoff (starts at ~45k)" % ctx)
    if over:
        print("  what entered the context in this stage (largest first): look before going on; never drop a "
              "quality step to meet a budget")
        for a, nm, arg, n, img, ts in sorted((r for r in results if r[5] > start), key=lambda r: -r[3])[:6]:
            print("  %5dk chars  %-5s %-12s %s" % (n // 1000, nm[:5], a[:12], arg))
    return 0


def main(argv):
    argv = list(argv)
    if "--stage" in argv:
        i = argv.index("--stage")
        if i + 1 >= len(argv) or len(argv) > 3:
            print(_USAGE, file=sys.stderr)
            return 2
        name = argv[i + 1]
        rest = argv[:i] + argv[i + 2:]
        path = rest[0] if rest else live_session()
        if not path or not os.path.isfile(path):
            print("run_cost: no transcript (%s): pass the session's .jsonl" % (path or "CLAUDE_CODE_SESSION_ID unset "
                                                                                  "or not found"), file=sys.stderr)
            return 2
        return stage_report(path, name)
    if len(argv) != 1 or not os.path.isfile(argv[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    return report(argv[0])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
