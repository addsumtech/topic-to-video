#!/usr/bin/env python3
"""toon_list — what the drawn-figure kit (assets/html/toon) has, and what each part takes, read from the kit itself.

    python3 scripts/toon_list.py                    # the names, by kind
    python3 scripts/toon_list.py room window plank  # everything about these: options, notes, size, the words that find a thing
    python3 scripts/toon_list.py place | thing | person | light | define | sound
    python3 scripts/toon_list.py stage | explain | pen | film      # what s., X., a pen and F. can do, with their arguments

Options are the ones the code really reads, so this cannot be out of date. An unknown name prints the nearest ones.
WHY. The first newcomer to the kit spent most of the time reading its source to learn that a room has a `wainscot`.
"""
import difflib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "html", "toon")
KINDS = ("place", "thing", "person", "light", "define", "sound", "stage", "explain", "pen", "film")
STAGE = ("begin", "put", "person", "beast", "crowd", "shadowOn", "end", "at", "span", "plate", "plates")          # what a film calls; the rest is the stage's own
MARKS = ("say", "name", "label", "arrow", "ring", "under", "strike", "number", "card", "dim", "text")
INKS = ("shape", "line", "cord", "dash", "oval", "dot", "text", "inside", "glow", "at", "flip")


def _src(name):
    with open(os.path.join(KIT, name + ".js"), encoding="utf-8") as f:
        return f.read()


def _opts(body, var="o"):
    """the option names a piece of code reads from `o`, in the order it reads them"""
    found = [n.split(":")[0].split("=")[0].strip() for g in re.findall(r"(?:const|let) \{([^}]*)\} = %s\b" % var, body) for n in g.split(",")]
    found += re.findall(r"(?<![\w.])%s\.(\w+)" % var, body)
    return list(dict.fromkeys(x for x in found if x not in ("g",)))


def places():
    """{name: (options, note, what it takes)}: a place's own comment stands above it or at the end of its first line"""
    lines, out = _src("places").split("\n"), {}
    names = re.search(r"places: (?:named\()?\{([^}]*)\}", "\n".join(lines)).group(1)
    want = {(p.split(":") + [p])[1].strip(): p.split(":")[0].strip() for p in names.split(",")}
    head = re.compile(r"  (?:function|const) (\w+)(?: = )?\(((?:[^()]|\([^()]*\))*)\)")
    for i, ln in enumerate(lines):
        m = head.match(ln)
        if not m or m.group(1) not in want:
            continue
        j = i + 1
        while j < len(lines) and not re.match(r"  \S", lines[j]):
            j += 1
        k = i
        while k and lines[k - 1].startswith("  // ") and "-----" not in lines[k - 1]:
            k -= 1
        note = " ".join(x.strip()[3:] for x in lines[k:i])
        tail = re.search(r"\{      // (.*)$", ln)
        takes = [q.split("=")[0].strip() for q in re.sub(r"\{[^}]*\}", "{}", m.group(2)).split(",")]
        out[want[m.group(1)]] = (_opts("\n".join(lines[i:j])), (note + " " + (tail.group(1) if tail else "")).strip(), takes)
    return out


def things():
    """{name: (height in metres, width / height, options, group, note)}"""
    out, group, note = {}, "", ""
    for ln in _src("things").split("\n"):
        g = re.match(r"    (\w+): \{$", ln)
        if g:
            group = g.group(1)
        c = re.match(r"      // (.*)", ln)
        m = re.match(r"      (\w+): \[([\d.]+), ([\d.]+), (.*)", ln)
        if m:
            out[m.group(1)] = (float(m.group(2)), float(m.group(3)), [o for o in _opts(m.group(4)) if o != "t"], group, note)
        note = c.group(1) if c else ""
    src = _src("things")
    part = lambda name: src.split("const %s = {" % name)[1].split("\n  for (const n in %s)" % name)[0]             # noqa: E731
    for n, h, w, g, place, o in re.findall(r"(\w+): \[([\d.]+), ([\d.]+), '(\w+)', '(\w+)', \{([^}]*)\}\]", part("FROM")):
        out[n] = (float(h), float(w), ["col", "roofCol", "sailCol", "lit", "oars"] if place in ("house", "boat", "hall") else ["col"], g, "the place %s, {%s}, as a thing" % (place, o))
    body = _src("people").split("const PROPS = {")[1].split("\n  };")[0]
    cut = list(re.finditer(r"(?<![\w.])(\w+)\(pen(?:, \w+)?\) \{", body))
    prop = {m.group(1): _opts(body[m.start():(cut[i + 1].start() if i + 1 < len(cut) else len(body))]) for i, m in enumerate(cut)}
    for n, x0, x1, y0, y1 in re.findall(r"(\w+): \[(-?[\d.]+), (-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\]", part("HELD")):
        if n not in out:
            H = float(y1) - float(y0)
            out[n] = (round(H * 1.7, 2), (float(x1) - float(x0)) / H, [o for o in prop.get(n, []) if o not in ("t", "lag", "kind", "h", "x", "y")], "hand", "in a hand: props: {r: '%s'} or {r: {kind: '%s', ...}}" % (n, n))
    beast = {n: float(h) for n, h in re.findall(r"(\w+): \{[^{}]*?\bh: ([\d.]+)", _src("stage"))}
    for n, k in re.findall(r"(\w+): ([\d.]+)", part("TOP")):
        if n not in out:
            out[n] = (round(beast.get(n, 1) * float(k), 2), 1.95 / float(k), ["gait", "phase", "col"], "animal", "alive: s.beast('%s', Toon.goBeast({...}).perf, {x, rider})" % n)
    return out


def table(src, name):
    """the names of a table of the kit: HATS, POSES, LIGHT, ..."""
    s = _src(src)
    i = s.index("const %s = {" % name)
    names, depth, at = [], 0, i + len("const %s = " % name)
    for m in re.finditer(r"'(?:[^'\\]|\\.)*'|`[^`]*`|//[^\n]*|([{(\[])|([})\]])|([A-Za-z_]\w*)(?=\s*[:(])", s[at:]):
        if m.group(1):
            depth += 1
        elif m.group(2):
            depth -= 1
            if not depth:
                break
        elif m.group(3) and depth == 1 and re.search(r"[,{]\s*(//[^\n]*\s*|/\*.*?\*/\s*)*$", s[max(at, at + m.start() - 400):at + m.start()]):      # a key, not a call in its value
            names.append(m.group(3))
    return list(dict.fromkeys(names))


def methods(name, cls, want=None):
    """[(method, its arguments with the options `o` stands for, the note above it)] of a class of the kit"""
    lines = _src(name).split("\n")
    a = next(i for i, x in enumerate(lines) if re.match(r"  class %s\b" % cls, x))
    z = next(i for i in range(a, len(lines)) if lines[i] == "  }")
    heads = [i for i in range(a + 1, z) if re.match(r"    \w+\(.*\) \{", lines[i])]
    out = []
    for i, j in zip(heads, heads[1:] + [z]):
        m = re.match(r"    (\w+)\(((?:[^()]|\([^()]*\))*)\) \{", lines[i])
        if not m or m.group(1) == "constructor" or (want and m.group(1) not in want):
            continue
        k = i
        while lines[k - 1].startswith("    // ") and "----" not in lines[k - 1]:
            k -= 1
        o = _opts("\n".join(lines[i:j]))
        args = [q.split("=")[0].strip() for q in re.sub(r"\{[^}]*\}", "{}", m.group(2)).split(",") if q.strip()]
        out.append((m.group(1), ", ".join("{%s}" % ", ".join(o) if q == "o" else q for q in args), " ".join(x.strip()[3:] for x in lines[k:i])))
    return out


def head(name):
    """the examples a file of the kit opens with"""
    return "\n".join(x[3:] for x in _src(name).split("*/")[0].split("\n")[1:] if x.startswith(" *"))


def person():
    return {"hat": table("people", "HATS"), "hair": table("people", "HAIR"), "beard": table("people", "BEARDS"), "outfit": table("people", "OUTFITS"),
            "build": table("people", "BUILDS"), "pose": table("people", "POSES"), "act (Toon.A)": table("people", "A"), "prop": table("people", "PROPS")}


def define():
    m = re.search(r" \* o: \{h: another height.*?(?=\n \*/)", _src("things"), re.S)
    pens = {"a": "[x, y, x, y, ...]", "c": "colour", "w": "width", "k": "scale", "s": "'text'"}
    return "\n".join([x.strip(" *") for x in m.group(0).split("\n")] + [
        "  d.%s(%s)" % (n, ", ".join("{rad: corner, shade: 0 flat, ink: 0 no contour, inkCol, rot, curve, max}" if q.startswith("{") else "turned (radians)" if (n, q) == ("g", "a") else pens.get(q, q) for q in re.split(r", (?![^{]*\})", takes)))
        for n, takes, _ in methods("things", "Draw") if n not in ("n", "dep")])


def sounds():
    import toon_foley
    import soundlib
    return dict({k: v[0] for k, v in toon_foley.SOUNDS.items()}, **soundlib.foley_names())


def since(name):
    """the line about the year a thing can first be seen, from the kit's own rough table, or ''"""
    m = re.search(r"\b%s: (?:(-?\d+)|\{any: (-?\d+), cn: (-?\d+)\})" % re.escape(name), _src("things").split("const SINCE = {")[1].split("\n  };")[0])
    y = lambda v: "%s BC" % v[1:] if v.startswith("-") else v                                              # noqa: E731
    return "\n    not before about %s%s" % (y(m.group(1) or m.group(2)), ", in China %s" % y(m.group(3)) if m.group(3) else "") if m else ""


def show(name, P, H):
    """the full entry of one name, or None"""
    out = []
    if name in P:
        o, note, takes = P[name]
        say = ", ".join("{%s}" % ", ".join(o) if q == "o" else q for q in takes)
        out.append("N.%s(%s)%s" % (name, say, "\n    " + note if note else "") + since(name))
    if name in H:
        h, w, o, g, note = H[name]
        also = [k for k, v in re.findall(r"(\w+): '([a-z_ ]+)'", _src("things").split("const ALSO = {")[1].split("};")[0]) if name in v.split()]
        out.append("s.thing('%s', {x, z%s})   %s, %g m high, %g m wide%s%s" % (
            name, "".join(", " + x for x in o), g, h, round(h * w, 2), "\n    " + note if note else "", "\n    found by: " + " ".join(also) if also else "") + since(name))
    return "\n".join(out) or None


def main(argv):
    if any(a in ("-h", "--help") for a in argv):
        print(__doc__.strip())
        return 0
    P, H = places(), things()
    if not argv:
        print("place   " + " ".join(P))
        groups = {}
        for n, q in H.items():
            groups.setdefault(q[3], []).append(n)
        for g, ns in groups.items():
            print("thing   %s: %s" % (g, " ".join(ns)))
        print("light   " + " ".join(table("stage", "LIGHT")))
        for k, ns in person().items():
            print("%-7s %s" % (k, " ".join(ns)))
        print("sound   " + " ".join(sounds()))
        return 0
    bad = 0
    for a in argv:
        if a == "place":
            print("\n".join(show(n, P, {}) for n in P))
        elif a == "thing":
            print("\n".join(show(n, {}, H) for n in H))
        elif a == "person":
            print("\n".join("%-13s %s" % (k, " ".join(v)) for k, v in person().items()))
        elif a == "light":
            print(" ".join(table("stage", "LIGHT")) + "\n    or one of your own over another: {from: 'indoor', amb: '#ffe9cf', haze: '#cdb48c', reach: 40}: amb tints everything, haze is what "
                  "the distance fades into, reach how many metres that takes")
        elif a == "define":
            print(define())
        elif a in ("stage", "explain", "pen"):
            cls, pre, want, src = {"stage": ("Stage", "s", STAGE, "stage"), "explain": ("Explain", "X", MARKS, "explain"), "pen": ("Pen", "pen", INKS, "pen")}[a]
            print({"stage": "s = new Toon.Stage(ctx, {W, H, font}); s.thing(name, {x, z, y, h, on, lit, ...}) as `toon_list.py <name>` says; metres, x to the right, z away from us, y up. "
                            "s.W s.H the frame, Toon.home the caption's box [x0, y0, x1, y1]",
                   "explain": "X = Toon.explain(s, {t}) after s.end(); pixels of the frame; who = what s.person returned; u 0..1 as it arrives",
                   "pen": "the pen of s.put({x, z}, (pen) => ...): metres, x to the right, y DOWN from the ground (so up is negative)"}[a])
            for n, takes, note in methods(src, cls, want):
                print("%s.%s(%s)%s" % (pre, n, takes, "\n    " + note if note else ""))
        elif a == "film":
            print(head("film"))
        elif a == "sound":
            print("\n".join("%-10s %s" % q for q in sounds().items()))
        elif show(a, P, H):
            print(show(a, P, H))
        else:
            bad = 1
            print("no place or thing %r; near it: %s (kinds: %s)" % (a, " ".join(difflib.get_close_matches(a, list(P) + list(H), 6, .5)) or "nothing", " ".join(KINDS)))
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
