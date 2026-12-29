"""Hand the finished video to the user where they look for it — the Desktop, else Downloads.

A pipeline's out_dir can live anywhere: a scratch folder, this skill's own tree, a git-ignored work folder. None of
those is somewhere a person browses, and handing the user a path inside one has cost real time more than once. This
copies the deliverables (`out.mp4`, and `out.srt` beside it under the same name) to `~/Desktop`, or to `~/Downloads`
when the Desktop cannot be written — macOS can withdraw a process's access to either folder mid-session, so the test
is a real probe write, not `os.access`. It never writes under this skill's folder or `~/.claude`, and it never
overwrites a file already there: a second delivery of the same film lands as "<name> (2).mp4".

The sign-off renders go the same way (`--what sample` for step 8's sample.mp4, `--what preview` for the html tier's
preview.mp4), named "<film> - sample.mp4" so they are never mistaken for the film.

CLI:  deliver.py <out_dir> [--to <folder>] [--what out|sample|preview] [--anyway]   prints each delivered path and the `open` line
      (the film itself is first put through scripts/deliver_check.py's fast tier; a failing check refuses it)
API:  deliver(out_dir, to=None, home=None, what="out") -> [paths], destination(to=None, home=None) -> folder
"""
import argparse
import json
import os
import re
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILL = os.path.dirname(_HERE)
CANDIDATES = ("Desktop", "Downloads")


def _writable(folder):
    """True when a file can really be created in `folder` — a probe write, because macOS privacy controls can refuse
    a write that `os.access` reports as allowed."""
    if not os.path.isdir(folder):
        return False
    probe = os.path.join(folder, ".topic-to-video-probe-%d" % os.getpid())
    try:
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def _not_for_the_user(folder, home):
    """A folder the user does not browse: this skill's own tree, or anything under ~/.claude."""
    real = os.path.realpath(folder)
    for root in (os.path.realpath(_SKILL), os.path.realpath(os.path.join(home, ".claude"))):
        if real == root or real.startswith(root + os.sep):
            return True
    return False


def destination(to=None, home=None, flag="--to"):
    """The folder the video goes to: `to` when given, else ~/Desktop, else ~/Downloads. `flag`: how the caller's command
    names a folder (film_deliver's --to is a frame number)."""
    home = home or os.path.expanduser("~")
    if to:
        folder = os.path.abspath(os.path.expanduser(to))
        if _not_for_the_user(folder, home):
            raise SystemExit("deliver: %s is inside this skill or ~/.claude, where the user does not look — "
                             "choose a folder they browse (Desktop, Downloads)" % folder)
        if not _writable(folder):
            raise SystemExit("deliver: %s cannot be written" % folder)
        return folder
    tried = []
    for name in CANDIDATES:
        folder = os.path.join(home, name)
        if _writable(folder):
            return folder
        tried.append(folder)
    raise SystemExit("deliver: neither %s can be written (macOS may have withdrawn this process's access) — "
                     "ask the user for a folder and pass %s <folder>" % (" nor ".join(tried), flag))


def film_name(out_dir):
    """`meta.title` when the board has one, else the out_dir's own name — made safe for a file name."""
    title = None
    try:
        with open(os.path.join(out_dir, "storyboard.json"), encoding="utf-8") as fh:
            title = (json.load(fh).get("meta") or {}).get("title")
    except (OSError, ValueError, AttributeError):
        title = None
    name = title if isinstance(title, str) and title.strip() else os.path.basename(os.path.abspath(out_dir))
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name).strip() or "video"
    return name[:80]


def _free(path):
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path = "%s (%d)%s" % (base, n, ext)
        n += 1
    return path


def _sha(path):
    import hashlib
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _target(path, owned, out_dir):
    """Where a delivered file goes: its own name. When the file there is still exactly what THIS film delivered last
    time, that earlier copy is MOVED into the film's work/superseded/ (kept, never deleted) and the new one takes the
    name; a file the user made or changed is never touched (the next free name instead). Each re-encode of the
    Numbers film had left "numbers_chart (2)…(5)" on the Desktop (2026-11-25)."""
    if os.path.exists(path) and owned.get(path) == _sha(path):
        keep = os.path.join(out_dir, "work", "superseded")
        os.makedirs(keep, exist_ok=True)
        shutil.move(path, _free(os.path.join(keep, os.path.basename(path))))
        return path
    return _free(path)


WHAT = ("out", "sample", "preview")


def deliver(out_dir, to=None, home=None, what="out", tag="", flag="--to"):
    """Copy <what>.mp4 (and its .srt) to the user's folder; return the delivered paths, the video first. `tag` is added
    to the name (" (unchecked)" for a film handed over past a failing delivery check)."""
    if what not in WHAT:
        raise SystemExit("deliver: --what must be one of %s, got %r" % (", ".join(WHAT), what))
    src = os.path.join(out_dir, what + ".mp4")
    if what == "out":
        import deliver_check as _dc
        src = _dc.film_video(out_dir)            # a promo film's video is the one its _plan.json names
    if not os.path.isfile(src):
        hint = "render the film first" if what == "out" else "render the %s first" % what
        raise SystemExit("deliver: %s has no %s.mp4 — %s" % (out_dir, what, hint))
    folder = destination(to, home, flag)
    name = film_name(out_dir) + ("" if what == "out" else " - " + what) + tag
    record = os.path.join(out_dir, ".delivered.json")      # what this film put where, last time: {path: sha1}
    try:
        owned = json.load(open(record, encoding="utf-8"))
    except (OSError, ValueError):
        owned = {}
    video = _target(os.path.join(folder, name + ".mp4"), owned, out_dir)
    shutil.copy2(src, video)
    delivered = [video]
    srt = os.path.splitext(src)[0] + ".srt"
    if os.path.isfile(srt):
        captions = _target(os.path.splitext(video)[0] + ".srt", owned, out_dir)
        shutil.copy2(srt, captions)
        delivered.append(captions)
    # the film small enough to send or host (film_deliver.share) and the credits its pictures are owed, when it has them
    for ext, label in ((".share.mp4", " - share.mp4"), (".credits.txt", " - credits.txt")):
        extra = os.path.splitext(src)[0] + ext
        if what == "out" and os.path.isfile(extra):
            copy = _target(os.path.splitext(video)[0] + label, owned, out_dir)
            shutil.copy2(extra, copy)
            delivered.append(copy)
    # a portrait film's 3:4 feed card (scripts/cover.py), beside the film under the same name
    cover = os.path.join(out_dir, "out.cover.png")
    if what == "out" and os.path.isfile(cover):
        card = _target(os.path.splitext(video)[0] + " - cover.png", owned, out_dir)
        shutil.copy2(cover, card)
        delivered.append(card)
    owned.update({p: _sha(p) for p in delivered})
    json.dump(owned, open(record, "w", encoding="utf-8"), indent=0)
    return delivered


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out_dir")
    ap.add_argument("--to", help="a folder the user browses (default: ~/Desktop, else ~/Downloads)")
    ap.add_argument("--what", default="out", choices=WHAT,
                    help="which render: the film (out, default), the step-8 sample, or the html preview")
    ap.add_argument("--anyway", action="store_true",
                    help="hand the film over although its delivery check failed — named \"(unchecked)\", the failures said")
    a = ap.parse_args(argv)
    tag = ""
    if a.what == "out":
        # THE FILM IS CHECKED BEFORE IT IS HANDED OVER (scripts/deliver_check.py, the fast tier, ~30 s, reused while the
        # film is unchanged). The promo of 2026-11-03 reached the Desktop measuring as a slideshow, a gate nobody ran.
        import deliver_check as _dc
        rec = _dc.check(a.out_dir)
        _dc.report(rec)
        if not rec["ok"]:
            if not a.anyway:
                print("[deliver] NOT delivered: the delivery check failed (above). Fix it, waive a gate by name with a "
                      "reason (meta.delivery_waivers), or hand it over as unchecked with --anyway")
                return 1
            tag = " (unchecked)"
        # THE REVIEW'S OWN MARKER. Every full render writes NOT_DELIVERED.md and only `critic_ledger.py --final` on a
        # PASS removes it; this handed a film over with the marker standing (the review never concluded), and the
        # Desktop copy read as the finished film.
        nd = os.path.join(a.out_dir, "NOT_DELIVERED.md")
        if os.path.exists(nd):
            head = open(nd, encoding="utf-8", errors="replace").read().strip().splitlines()[:3]
            print("[deliver] NOT_DELIVERED.md stands in %s — the review has not passed this render:" % a.out_dir)
            for ln in head:
                print("    " + ln)
            if not a.anyway:
                print("[deliver] NOT delivered: finish the review (python3 scripts/critic_ledger.py <out_dir> --final), "
                      "or hand it over as unreviewed with --anyway")
                return 1
            tag += " (unreviewed)"
    paths = deliver(a.out_dir, a.to, what=a.what, tag=tag)
    for p in paths:
        print("[deliver] %s" % p)
    print("[deliver] hand the user this path; to open it: open %s" % _quote(paths[0]))
    return 0


def _quote(path):
    return "'%s'" % path.replace("'", "'\\''")


if __name__ == "__main__":
    sys.exit(main())
