"""made_from — what each of a film's outputs was made from, BY CONTENT, in one file: <film_dir>/_made.json.

The film is a chain: script -> voice clips -> timeline.json + audio/voice.wav -> audio/mix.wav -> final.mp4, and page +
everything it loads -> work/frames -> final.mp4 -> _qc.json, the share copy. Each tool that makes a link writes here what
it made it from (a path and its SHA-1), and `chain` answers, for every link, "is it still made of what is on disk?".
film_status, film_deliver and film_qc all ask that one function.

  frames     film_frames.py records every file the page REALLY loaded (_filmpage.serve keeps the list), per range drawn
  timeline   voice_assemble.py: the script's lines (sequence, id, words, pause) and each line's clip
  the mix    mix.py: its voice, music and effects (kept in <mix>.mix.json, beside its measures)
  the film   film_deliver.py --encode: the frames it read and the sound it carried
  the check  film_qc.py: which encode each check judged (_qc.json)

WHY (audit, 2026-12-29). Every tool had its own list of files and its own comparison of times. film_status and
film_deliver watched "film.html, shots/, lib/, *.js, media/ ...", while all eleven recent films kept sources elsewhere
(three their main code in film/film.js, all of them read timeline.json): an edit there encoded the old frames as current.
A re-voiced film shipped its old mix, a missing frame cut a film from 4 s to 1.3 s, a page saved with no change made
every frame stale. A list nobody updates cannot be right; what was loaded, and its content, can.
"""
import contextlib
import datetime
import hashlib
import json
import os
import re

FILE = "_made.json"


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def stamp(path, known=None):
    """{size, mtime_ns, sha1} of a file, None when there is none. `known`: an earlier stamp, reused (no re-read) when
    the size and time still agree."""
    try:
        st = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    if known and known.get("size") == st.st_size and known.get("mtime_ns") == st.st_mtime_ns and known.get("sha1"):
        return known
    return {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha1": _sha1(path)}


def same(path, known):
    """The file at `path` holds what `known` recorded (None: there was no such file, and there is none now). A file that
    changed WHILE it was being read (`"torn": true`) is never the same."""
    if known and known.get("torn"):
        return False
    now = stamp(path, known)
    return now is known or (now is not None and known is not None and now["sha1"] == known["sha1"])


def changed(d, files):
    """The names among {relative path: stamp} whose content is no longer what was recorded."""
    return sorted(rel for rel, st in (files or {}).items() if not same(os.path.join(d, rel), st))


def read(d):
    try:
        doc = json.load(open(os.path.join(d, FILE), encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


@contextlib.contextmanager
def _edit(d):
    """The record, read, changed and written back under a lock: two builders render ranges of one film at once."""
    import fcntl
    with open(os.path.join(d, ".made.lock"), "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        doc = read(d)
        yield doc
        tmp = os.path.join(d, FILE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=0)
        os.replace(tmp, os.path.join(d, FILE))


def note(d, out, files, **extra):
    """Record that `out` (a path relative to the film's folder) was made from `files` ({relative path: stamp})."""
    with _edit(d) as doc:
        doc.setdefault("outputs", {})[out] = dict(
            extra, made=datetime.datetime.now().isoformat(timespec="seconds"),
            itself=stamp(os.path.join(d, out)), files=files)


def entry(d, out):
    """The record of `out`, or None when nothing recorded it or the file there now is not the one recorded."""
    e = (read(d).get("outputs") or {}).get(out)
    return e if e and same(os.path.join(d, out), e.get("itself")) else None


# --- frames -----------------------------------------------------------------------------------------------------------

def _expand(ranges):
    return {n: k for a, b, k in ranges for n in range(a, b)}


def _compress(by_frame):
    out = []
    for n in sorted(by_frame):
        if out and out[-1][1] == n and out[-1][2] == by_frame[n]:
            out[-1][1] = n + 1
        else:
            out.append([n, n + 1, by_frame[n]])
    return out


def _runs(numbers):
    """[(first, last)] of a set of frame numbers."""
    out = []
    for n in sorted(numbers):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return [tuple(r) for r in out]


def frames_begin(d, folder, numbers):
    """Forget what these frames were drawn from, before they are drawn over: a render that dies half way leaves frames
    nobody vouches for, never new pictures under an old record."""
    with _edit(d) as doc:
        rec = doc.setdefault("frames", {}).setdefault(folder, {"sets": {}, "ranges": []})
        gone = set(numbers)
        rec["ranges"] = _compress({n: k for n, k in _expand(rec["ranges"]).items() if n not in gone})


def frames_done(d, folder, numbers, page, fps, files, how="drawn"):
    """Record what these frames were drawn from: the page, the rate and every file the page loaded. `how`: "drawn", or
    what vouches for them instead (film_deliver: a sample of a slow page, a person's reason)."""
    one = {"page": page, "fps": fps, "how": how, "files": files}
    key = hashlib.sha1(json.dumps([page, fps, how, sorted((r, (s or {}).get("sha1"), bool((s or {}).get("torn")))
                                                     for r, s in files.items())]).encode()).hexdigest()[:12]
    with _edit(d) as doc:
        rec = doc.setdefault("frames", {}).setdefault(folder, {"sets": {}, "ranges": []})
        by = _expand(rec["ranges"])
        by.update({n: key for n in numbers})
        rec["sets"][key] = one
        rec["ranges"] = _compress(by)
        used = {k for _a, _b, k in rec["ranges"]}
        rec["sets"] = {k: v for k, v in rec["sets"].items() if k in used}


def known_stamps(d, folder):
    """{relative path: stamp} of everything the folder's frames were drawn from, so an unchanged file is not re-read."""
    out = {}
    for s in ((read(d).get("frames") or {}).get(folder) or {}).get("sets", {}).values():
        out.update({r: st for r, st in s["files"].items() if st})
    return out


def frames_on_disk(d, folder):
    """The frame numbers (film_frames.py's f_NNNNN.jpg) in a folder."""
    try:
        names = os.listdir(os.path.join(d, folder))
    except OSError:
        return set()
    return {int(m.group(1)) for n in names for m in [re.fullmatch(r"f_(\d{5,})\.jpg", n)] if m}


def frames_state(d, folder=os.path.join("work", "frames"), total=None, fps=None):
    """{"missing": [(first, last)], "stale": [(first, last)], "why": [changed files], "unknown": [(first, last)], "extra":
    count, "sampled": count (vouched for by a sample or a person's reason, not drawn), "page": the page they were drawn from} for frames 0..total-1 (total None: the frames that are there).
    `stale`: a file the page loaded for them has changed since, or they were drawn at another rate. `unknown`: no record
    (drawn by something else, or before there was one)."""
    disk = frames_on_disk(d, folder)
    want = set(range(total)) if total else disk
    rec = (read(d).get("frames") or {}).get(folder) or {"sets": {}, "ranges": []}
    by = {n: k for n, k in _expand(rec["ranges"]).items() if n in disk}
    why = {}
    for k, s in rec["sets"].items():
        why[k] = changed(d, s["files"])
        if fps and s.get("fps") and abs(float(s["fps"]) - float(fps)) > 1e-6:
            why[k] = why[k] + ["the film's rate (drawn at %g fps, now %g)" % (s["fps"], fps)]
    stale = {n for n in want & set(by) if why.get(by[n])}
    pages = {rec["sets"][k]["page"] for k in by.values() if k in rec["sets"]}
    return {"missing": _runs(want - disk), "stale": _runs(stale), "unknown": _runs((want & disk) - set(by)),
            "sampled": sum(rec["sets"].get(k, {}).get("how", "drawn") != "drawn" for n, k in by.items() if n in want),
            "why": sorted({f for n in stale for f in why[by[n]]}), "extra": len(disk - want),
            "page": sorted(pages)[0] if pages else None}


def frames_key(d, folder, total, pattern="f_%05d.jpg", first=0):
    """One digest over the pictures of frames 0..total-1, by content; None when one is missing."""
    h = hashlib.sha1()
    for n in range(total):
        try:
            with open(os.path.join(d, folder, pattern % (first + n)), "rb") as f:
                h.update(hashlib.sha1(f.read()).digest())
        except OSError:
            return None
    return h.hexdigest()


# --- the chain --------------------------------------------------------------------------------------------------------

def script_lines(d):
    """[[sequence, id, words, pause]] of the director's script.json, None when there is none (or it is not that shape)."""
    try:
        s = json.load(open(os.path.join(d, "script.json"), encoding="utf-8"))
        return [[k, ln["id"], ln["text"], ln.get("pause")] for k, q in enumerate(s["sequences"]) for ln in q["lines"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _json(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _newer(a, b):
    """File a was written after file b (by more than a second)."""
    return os.path.isfile(a) and os.path.isfile(b) and os.path.getmtime(a) > os.path.getmtime(b) + 1


def _some(names, n=4):
    return ", ".join(names[:n]) + (", …" if len(names) > n else "")


def voiced(timeline):
    """The timeline is a voice's (not a type clock's, and it has lines)."""
    return bool(isinstance(timeline, dict) and timeline.get("lines") and timeline.get("clock") != "type")


def voice_stale(d):
    """Why timeline.json / audio/voice.wav no longer say script.json, or None."""
    tl, lines = _json(os.path.join(d, "timeline.json")), script_lines(d)
    if not voiced(tl) or lines is None:
        return None
    now, was = {i: t for _q, i, t, _p in lines}, {str(ln.get("id")): ln.get("text") for ln in tl["lines"]}
    diff = [i for i in now if was.get(i) != now[i]] + [i for i in was if i not in now]
    if diff:
        return "script.json says other words than the voice (%s): fact-check and re-voice those lines, then " \
               "voice_assemble.py" % _some(diff)
    e = entry(d, "timeline.json")
    if e:
        if e.get("lines") != lines:
            return "script.json's order or pauses changed after the voice was joined: voice_assemble.py"
        clips = changed(d, e["files"])
        if clips:
            return "%s changed after the voice was joined: voice_assemble.py" % _some(clips)
    return None


def mix_stale(d, mix=os.path.join("audio", "mix.wav")):
    """Why the mix is not made of the sound on disk now, or None (also None when there is no mix)."""
    p = os.path.join(d, mix)
    if not os.path.isfile(p):
        return None
    rep = _json(os.path.splitext(p)[0] + ".mix.json") or {}
    if rep.get("from") and rep.get("sha1") == _sha1(p):
        diff = [os.path.relpath(os.path.join(os.path.dirname(p), r), d) for r in changed(os.path.dirname(p), rep["from"])]
        return "%s changed after %s was mixed: run mix.py again" % (_some(diff), mix) if diff else None
    voice = os.path.join("audio", "voice.wav")
    if _newer(os.path.join(d, voice), p):
        return "%s is newer than %s: run mix.py again" % (voice, mix)
    return None


def film_stale(d, video, folder=os.path.join("work", "frames"), mix=os.path.join("audio", "mix.wav")):
    """Why the encoded film is not the frames and the sound on disk now, or None. Frames cleared after the encode say
    nothing."""
    vp, mp = os.path.join(d, video), os.path.join(d, mix)
    e = entry(d, video)
    if e is None:                                     # encoded before there was a record, or by something else: by time
        fr = [os.path.join(d, folder, "f_%05d.jpg" % n) for n in frames_on_disk(d, folder)]
        if _newer(mp, vp):
            return "%s was written after %s was encoded" % (mix, video)
        if fr and max(map(os.path.getmtime, fr)) > os.path.getmtime(vp) + 1:
            return "frames were rendered after %s was encoded" % video
        return None
    why = []
    if e.get("sound"):
        why += ["%s changed" % s for s in changed(d, {k: v for k, v in e["files"].items() if os.path.exists(os.path.join(d, k))})]
    elif os.path.isfile(mp):
        why.append("%s was encoded without sound and there is %s now" % (video, mix))
    if e.get("frames_key") and e.get("folder"):
        now = frames_key(d, e["folder"], e["frames"], e.get("pattern", "f_%05d.jpg"), e.get("first", 0))
        if now is not None and now != e["frames_key"]:
            why.append("frames were drawn again")
    return "; ".join(why) + " after the encode" if why else None


def qc_state(d, video):
    """(checked, why): whether _qc.json's last run judged THIS encode, and what is missing when it did not."""
    q = _json(os.path.join(d, "_qc.json"))
    vp = os.path.join(d, video)
    if not q or not os.path.isfile(vp):
        return False, None
    if "checks" not in q:                             # a record from before 2026-12-29: by time
        ok = q.get("video_mtime", 0) >= os.path.getmtime(vp) - 1 and not q.get("only") and not q.get("frames")
        return ok, None if ok else "last run was before the current encode, or partial"
    now = stamp(vp, q.get("stamp"))["sha1"]
    old = sorted(n for n, c in q["checks"].items() if c.get("video") != now)
    if q.get("partial") or old:
        return False, "%s last ran on an earlier encode: run film_qc once whole on this one" % _some(old, 6) if old else \
            "only some checks have run"
    return True, None


def chain(d, video="final.mp4", total=None, fps=None):
    """{link: why it is out of date, or None} for voice, frames, mix, film: the one answer film_status and film_deliver
    both give."""
    fr = frames_state(d, total=total, fps=fps)
    n = lambda rs: sum(b - a + 1 for a, b in rs)      # noqa: E731
    frames = None
    if frames_on_disk(d, os.path.join("work", "frames")):
        if fr["missing"]:
            frames = "%d of %d frames not rendered (first %d)" % (n(fr["missing"]), total, fr["missing"][0][0])
        elif fr["stale"]:
            frames = "%d frame(s) were drawn before %s last changed" % (n(fr["stale"]), _some(fr["why"]))
    return {"voice": voice_stale(d), "frames": frames, "mix": mix_stale(d),
            "film": film_stale(d, video) if os.path.isfile(os.path.join(d, video)) else None}
