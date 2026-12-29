"""The README promises Python 3.9 (what macOS ships): every script parses there. One f-string with a backslash inside its
braces, legal from 3.12 on, kept scripts/look.py from loading at all (audit, 2026-12-29)."""
import ast
import glob
import io
import os
import sys
import tokenize

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _too_new(src):
    """Lines a 3.9 parser refuses though this Python takes them."""
    ast.parse(src, feature_version=(3, 9))
    out, open_, FS = [], [], getattr(tokenize, "FSTRING_START", None)
    if FS is None:
        return out                                  # a Python before 3.12 has refused them itself
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type == tokenize.FSTRING_END:
            open_.pop()
        elif open_ and t.type in (tokenize.STRING, FS, tokenize.COMMENT):
            quote = t.string.lstrip("rRbBuUfF")
            if "\\" in t.string or t.type == tokenize.COMMENT or quote[:1] * len(open_[-1]) == open_[-1] == quote[:len(open_[-1])]:
                out.append(t.start[0])
        if t.type == FS:
            open_.append(t.string.lstrip("rRfF"))
    return out


def test_every_script_parses_on_python_3_9():
    bad = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "scripts", "*.py"))):
        lines = _too_new(open(p, encoding="utf-8").read())
        if lines:
            bad[os.path.basename(p)] = lines
    assert not bad, bad


@pytest.mark.skipif(sys.version_info < (3, 12), reason="this Python refuses them itself")
@pytest.mark.parametrize("src,new", [('f"{chr(10).join(x)}"', False), ('f"{\'\\n\'.join(x)}"', True), ('f"{d["k"]}"', True),
                                     ("f\"{d['k']}\"", False), ('f"""{d["k"]}"""', False)])
def test_what_only_a_newer_python_reads_is_seen(src, new):
    assert bool(_too_new(src)) == new
