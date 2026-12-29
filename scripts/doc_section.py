#!/usr/bin/env python3
"""doc_section — read ONE part of a long skill doc instead of the whole file.

    python3 scripts/doc_section.py references/director-toolbox.md --toc          # its parts, with line numbers
    python3 scripts/doc_section.py references/director-toolbox.md "The short promo"   # just that part

WHY. Measured on the Meta Muse run (2026-12-10, 117 min, ~$35): every fresh agent re-learned the skill by `cat`/`sed`
of whole references — 290 k characters of skill docs read across seven agents, the largest share of the tool output
that every later turn re-reads from its context (re-reading context was ~62 % of the run's cost). An agent needs the
part it is working on: list the parts, then print that one.

A PART is a markdown heading (`#`…`######`) with everything up to the next heading of the same or a higher level, or a
bold-led paragraph (a line starting `**Title.**`) up to the next bold-led line or heading. The query matches a part's
title case-insensitively, the start of the title first, then anywhere in it; several matches print the first and name
the others. When no part has it, a bold-led list item (`- **Title** ...`, `7. **Title** ...`) that does is printed with what is under it: the docs
cite those by name too ("A second aspect" is one, and could not be opened, 2026-12-29). They are not in the --toc.

Exit 0 printed · 1 no part matches (the table of contents is printed) · 2 usage error or no such file.
"""
import os
import re
import sys

_USAGE = 'usage: doc_section.py <file.md> (--toc | "<part title>")'
_HEAD = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
_BOLD = re.compile(r"^\*\*([^*]{2,120}?)\*\*")


def parts(lines):
    """[(line index, level, title)] in file order; a bold-led paragraph sits one level under the heading above it."""
    out, level, fence = [], 0, False
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        m = _HEAD.match(ln)
        if m:
            level = len(m.group(1))
            out.append((i, level, m.group(2)))
            continue
        m = _BOLD.match(ln)
        if m:
            out.append((i, level + 1 if level else 7, m.group(1).rstrip(" .:—-")))
    return out


_ITEM = re.compile(r"^(\s*)(?:[-*]|\d+\.) \*\*([^*]{2,120}?)\*\*")


def item(lines, query):
    """The lines of the first bold-led list item titled like `query` (from its start, else anywhere in it), or []."""
    q, at = query.lower().strip(), [(i, _ITEM.match(ln)) for i, ln in enumerate(lines)]
    at = [(i, len(m.group(1)), m.group(2).lower()) for i, m in at if m]
    for i, indent, _t in [a for a in at if a[2].startswith(q)] or [a for a in at if q in a[2]]:
        end = i + 1
        while end < len(lines) and (not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip()) > indent):
            end += 1
        return "\n".join(lines[i:end]).rstrip().split("\n")
    return []


def section(lines, ps, k):
    """The lines of part k: up to the next part at its level or above (a bold part also ends at the next bold part)."""
    i, lv, _ = ps[k]
    end = len(lines)
    for j, l2, _ in ps[k + 1:]:
        if l2 <= lv:
            end = j
            break
    return lines[i:end]


def find(ps, query):
    q = query.lower().strip()
    starts = [k for k, (_, _, t) in enumerate(ps) if t.lower().startswith(q)]
    return starts or [k for k, (_, _, t) in enumerate(ps) if q in t.lower()]


def main(argv):
    if len(argv) != 2 or not os.path.isfile(argv[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    lines = open(argv[0], encoding="utf-8").read().splitlines()
    ps = parts(lines)
    if argv[1] == "--toc":
        for i, lv, t in ps:
            print("%5d  %s%s" % (i + 1, "  " * (min(lv, 7) - 1), t[:110]))
        return 0
    hits = find(ps, argv[1])
    if not hits and item(lines, argv[1]):
        print("\n".join(item(lines, argv[1])))
        return 0
    if not hits:
        print("doc_section: no part of %s is titled like %r; its parts:" % (argv[0], argv[1]), file=sys.stderr)
        for i, lv, t in ps:
            print("%5d  %s" % (i + 1, t[:110]), file=sys.stderr)
        return 1
    k = hits[0]
    print("\n".join(section(lines, ps, k)))
    if len(hits) > 1:
        print("\n[doc_section] also titled like this: %s" % "; ".join(
            "line %d %r" % (ps[h][0] + 1, ps[h][2][:60]) for h in hits[1:6]), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
