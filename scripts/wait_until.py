#!/usr/bin/env python3
"""wait_until — wait for a render, a log line or an agent's file in slices that keep the prompt cache warm.

    python3 scripts/wait_until.py --exists <file> [--slice 270]          # an agent's output file, a frame, a done-flag
    python3 scripts/wait_until.py --match <regex> <log> [--slice 270]    # a line in a background command's output
    python3 scripts/wait_until.py --gone <pid> [--slice 270]             # a process ending

Run it in the FOREGROUND (Bash timeout 300000). It returns as soon as the condition holds (exit 0), or after one
slice still waiting (exit 3, "still waiting"): then call it again. Each return is a turn, and a turn re-reads the
context from the cache, which keeps it alive.

WHY. A subagent's prompt cache lives 5 minutes (a main session's 1 hour). An agent that waits longer than that
(ends its turn on a Monitor or a background notification while a render or a sub-agent runs) comes back to an
expired cache and writes its WHOLE context again at 1.25x the input price, where a cache read costs 0.1x. Measured
on the 121 subagents of 2026-12-19 (rail arms, benches, builders): 95 such re-writes, 12.9 % of their whole cost; a
QR-bench director paid 551k token-units for three waits (6.6, 6.7 and 38.7 min) at ~160k context, a builder 259k
for one 6.4 min render. A slice return at 160k costs ~16k (0.1x the context), so slicing wins for any wait under
~50 min (1.15x the context / 0.1x per slice = 11 slices of 4.5 min); past that one re-write is the cheaper loss.

Exit 0 the condition holds · 3 one slice ended still waiting · 2 usage error.
"""
import os
import re
import sys
import time

SLICE_MAX = 285        # under the 5-minute cache life with room for the turn itself
_USAGE = "usage: wait_until.py (--exists FILE | --match REGEX LOG | --gone PID) [--slice SECONDS<=%d]" % SLICE_MAX


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:   # a finished child not yet reaped is a zombie: gone for our purpose
        st = os.waitpid(pid, os.WNOHANG)
        return st == (0, 0)
    except ChildProcessError:
        return True


def _check(kind, args):
    if kind == "exists":
        return os.path.isfile(args[0]) and os.path.getsize(args[0]) > 0
    if kind == "match":
        try:
            with open(args[1], encoding="utf-8", errors="replace") as fh:
                return re.search(args[0], fh.read(), re.M) is not None
        except OSError:
            return False
    return not _alive(int(args[0]))


def main(argv):
    argv = list(argv)
    slice_s = 270.0
    if "--slice" in argv:
        i = argv.index("--slice")
        try:
            slice_s = float(argv[i + 1])
        except (IndexError, ValueError):
            print(_USAGE, file=sys.stderr)
            return 2
        del argv[i:i + 2]
    want = {"--exists": 1, "--match": 2, "--gone": 1}
    if not argv or argv[0] not in want or len(argv) != 1 + want[argv[0]] or not 0 < slice_s <= SLICE_MAX:
        print(_USAGE, file=sys.stderr)
        return 2
    kind, args = argv[0][2:], argv[1:]
    if kind == "gone" and not args[0].isdigit():
        print(_USAGE, file=sys.stderr)
        return 2
    t0 = time.time()
    while True:
        if _check(kind, args):
            print("wait_until: %s %s after %.0f s" % (kind, " ".join(args), time.time() - t0))
            return 0
        if time.time() - t0 >= slice_s:
            print("wait_until: still waiting (%s %s, %.0f s): run it again" % (kind, " ".join(args), time.time() - t0))
            return 3
        time.sleep(min(2.0, max(0.1, slice_s / 20)))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
