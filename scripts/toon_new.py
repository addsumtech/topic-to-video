#!/usr/bin/env python3
"""toon_new — a film acted by drawn figures (references/toon.md) set up in its folder: the kit, a page that runs, the staging table.

    python3 scripts/toon_new.py <film_dir> [--size 1920x1080] [--from <series_dir>]
    python3 scripts/toon_new.py <film_dir> --update            # this film's copy of the kit becomes the skill's of today

Writes, and never over something that is there:
  toon/                  a COPY of assets/html/toon with the commit it is (toon/KIT_COMMIT): a film keeps the kit it was approved with,
                         and work on the kit never changes a film under way
  film.html              the page at --size, loading the kit, the shared files, cast.js and film.js; the letters its script needs (a Chinese one
                         brings the bundled Kai beside Baloo)
  cast.js, film.js       one person and one shot that run, to be replaced
  design/treatment.md    the staging table (toon.md section 1) with a row for every spoken line of script.json
--from: a folder of what a SERIES shares, every .js and .md in it: cast.js, props.js, sets.js, map data, LOOKS.md (which source each
look rests on). They are copied in, loaded data first, then cast, props, sets.

WHY. Four films were set up by hand, three with a link to the kit: a fix to the kit then changed a finished film, and the link had to be
turned into a copy in the middle of a render (2026-12-31). The staging table was asked for and none was on disk.
Exit 0 set up, 2 usage error.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = "usage: toon_new.py <film_dir> [--size 1920x1080] [--from <series_dir>] | <film_dir> --update"
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT, FONTS = os.path.join(SKILL, "assets", "html", "toon"), os.path.join(SKILL, "assets", "fonts")
PARTS = ("pen", "people", "stage", "places", "things", "explain", "film")
LAST = ("cast.js", "props.js", "sets.js")          # what is built on the rest, in this order

PAGE = """<!doctype html>
<html lang="%(lang)s"><meta charset="utf-8"><meta name="film-size" content="%(W)dx%(H)d"><title>Film</title>
<style>%(faces)shtml,body{margin:0;background:#f4efe4}canvas{display:block}</style>
<canvas id="c" width="%(W)d" height="%(H)d"></canvas>
%(scripts)s
</html>
"""
CAST = """/* Who is in it: a head, a colour, an object each (references/toon.md section 3). `python3 scripts/toon_cast.py .` draws them side by side.
   Somebody the sources describe looks as they say: note the passage beside them. */
window.CAST = {
  ana: Toon.person({id: 'ana', hair: 'ponytail', outfit: {kind: 'jacket', col: '#c9683f', legs: '#4a5a78', shoes: '#f4efe4'}}),
};
"""
FILM = """/* The film: one shot after another on the voice's clock. A shot begins at a line (`from: 'l03'`), just before a word of it
   (`['l03', 'skull']`) or at a second; F.cue(line, word) is when a word is said. design/treatment.md says what each one does. */
(() => { 'use strict';
const T = Toon, N = T.places, P = T.P, on = T.on, C = window.CAST, cv = document.getElementById('c'), W = cv.width, H = cv.height;
const s = new T.Stage(cv.getContext('2d'), {W, H, font: '%(font)s'});
Toon.film({font: '%(font)s', shots: [
  {id: 'first', from: 0, draw(t, F) {
    s.begin(t, {light: 'day', cam: {x: 0, tall: %(tall)s, at: 0, y: %(y)s, eye: 1.5}});      // feet at %(y)s of the height%(why)s
    N.sky(s, {birds: 2}); N.ridge(s, {z: 300, h: 60}); N.ground(s, {marks: 'grass'});
    s.person(C.ana, T.play([[0, 'stand'], [F.start + 1, P('shock', {yaw: .8}), .16, 'snap']]), {x: 0}); s.end(); }},
]}); })();
"""
TABLE = """# Staging

What the film says in one sentence:
What comes back (a place, an object, a gesture), and what it means each time:

One row a line, before any code. An action has a before and an after ("the door shuts on her"); a state has none ("she is sad").
Two neighbours staged alike: change one (distance, side, how many, height of the eye, an object alone).

| line | the words | who wants what | the one action, on which word | what has changed by its end | where, light, time | heard |
|---|---|---|---|---|---|---|
%s
"""


def commit():
    """which kit this is: the skill's commit when it is a clone, else its version"""
    r = subprocess.run(["git", "-C", SKILL, "log", "-1", "--format=%h", "--", "assets/html/toon"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        new = subprocess.run(["git", "-C", SKILL, "status", "--porcelain", "--", "assets/html/toon"], capture_output=True, text=True).stdout
        return r.stdout.strip() + (" and changes not committed" if new.strip() else "")
    p = os.path.join(SKILL, ".claude-plugin", "plugin.json")
    return "v" + json.load(open(p, encoding="utf-8")).get("version", "?") if os.path.isfile(p) else "unknown"


def lines_of(d):
    """[(id, words)] of script.json, or of timeline.json"""
    import fact_qa
    p = os.path.join(d, "script.json")
    if os.path.isfile(p):
        return fact_qa.spoken_lines(json.load(open(p, encoding="utf-8")))
    p = os.path.join(d, "timeline.json")
    return [(x["id"], x["text"]) for x in json.load(open(p, encoding="utf-8")).get("lines") or []] if os.path.isfile(p) else []


def kit(d):
    """put today's kit into <d>/toon as a copy; returns (the one it had or None, the one it has now)"""
    to, had = os.path.join(d, "toon"), None
    if os.path.lexists(to):
        p = os.path.join(to, "KIT_COMMIT")
        had = open(p, encoding="utf-8").read().strip() if os.path.isfile(p) else "an unmarked copy"
        if os.path.islink(to):
            had = "a link to %s" % os.readlink(to)
            os.unlink(to)
    os.makedirs(to, exist_ok=True)
    for p in PARTS:
        shutil.copyfile(os.path.join(KIT, p + ".js"), os.path.join(to, p + ".js"))
    now = commit()
    with open(os.path.join(to, "KIT_COMMIT"), "w", encoding="utf-8") as f:
        f.write(now + "\n")
    return had, now


def main(argv):
    _c.refuse_unknown(argv, valued=("size", "from"), switches=("update",), usage=_USAGE)
    size, series = _c.argflag(argv, "size", "1920x1080"), _c.argflag(argv, "from", None)
    args = [a for a in argv if not a.startswith("--") and a not in (size, series)]
    m = re.match(r"^(\d+)x(\d+)$", size)
    if len(args) != 1 or not m or (series and not os.path.isdir(series)):
        print(_USAGE + ("\ntoon_new: no folder %s" % series if series and not os.path.isdir(series) else ""), file=sys.stderr)
        return 2
    d, W, H = os.path.abspath(args[0]), int(m.group(1)), int(m.group(2))
    if "--update" in argv:
        if not os.path.lexists(os.path.join(d, "toon")):
            print("toon_new: %s has no toon/ to update" % d, file=sys.stderr)
            return 2
        had, now = kit(d)
        print("[toon_new] toon/ was %s, is %s. Look at the film again (film_frames.py --at all, toon_qa.py): drawings may have changed" % (had, now))
        return 0
    os.makedirs(os.path.join(d, "design"), exist_ok=True)
    kept, wrote = [], []

    def put(rel, text):
        p = os.path.join(d, rel)
        (kept if os.path.exists(p) else wrote).append(rel)
        if not os.path.exists(p):
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)

    if os.path.lexists(os.path.join(d, "toon")):
        kept.append("toon/")
    else:
        kit(d)
        wrote.append("toon/ (%s)" % commit())
    shared = []
    for p in sorted(glob.glob(os.path.join(glob.escape(series), "*"))) if series else []:
        if p.endswith((".js", ".md", ".ttf", ".otf")):
            rel = os.path.basename(p)
            shared += [rel] if rel.endswith(".js") and rel != "film.js" else []
            (kept if os.path.exists(os.path.join(d, rel)) else wrote).append(rel)
            if not os.path.exists(os.path.join(d, rel)):
                shutil.copyfile(p, os.path.join(d, rel))
    lines = lines_of(d)
    cjk = any(re.search(r"[\u3040-\u9fff]", t) for _, t in lines)
    faces = {"Baloo": "Baloo2-VF.ttf", **({"Kai": "TTVKaiSC-Subset.ttf"} if cjk else {})}
    for f in faces.values():
        if not os.path.exists(os.path.join(d, f)):
            shutil.copyfile(os.path.join(FONTS, f), os.path.join(d, f))
    if "cast.js" not in shared:
        put("cast.js", CAST)
    js = sorted(set(shared) - set(LAST)) + [x for x in LAST if x in shared or x == "cast.js"] + ["film.js"]
    put("film.html", PAGE % {"lang": "zh" if cjk else "en", "W": W, "H": H, "scripts": "\n".join(
        '<script src="%s"></script>' % x for x in ["toon/%s.js" % p for p in PARTS] + js),
        "faces": "".join("@font-face{font-family:%s;src:url(%s)%s}" % (n, f, ";font-weight:400 800" if n == "Baloo" else "") for n, f in faces.items())})
    who = "ana" if "cast.js" not in shared else None
    film = FILM % {"font": ", ".join(faces), "tall": ".42" if W >= H else ".26", "why": "" if W >= H else ", above the words", "y": ".84" if W >= H else ".57"}
    put("film.js", film if who else film.replace("C.ana", "Object.values(C).find((q) => q && q.b)"))
    put("design/treatment.md", TABLE % ("\n".join("| %s | %s |  |  |  |  |  |" % (i, t.replace("|", "/")) for i, t in lines) or "|  |  |  |  |  |  |  |"))
    print("[toon_new] %s: wrote %s%s" % (d, ", ".join(wrote) or "nothing", "; kept what was there: " + ", ".join(kept) if kept else ""))
    print("  next: fill design/treatment.md (references/toon.md section 1), then the cast, then the shots; look with "
          "film_frames.py %s --at all --out work/all" % args[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
