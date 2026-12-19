#!/usr/bin/env python3
"""Who the user is and what they usually choose, kept so the next film starts from it instead of from zero.

    python3 scripts/user_profile.py brief
    python3 scripts/user_profile.py set who <key> "<value>" --said "<the user's words>"
    python3 scripts/user_profile.py set default <field> "<value>" --said "<words>" [--purpose teach|promo|...]
    python3 scripts/user_profile.py set dial <dimension> "<position>" --said "<words>" [--film F]
    python3 scripts/user_profile.py forget who|default|dial <key> [--purpose P]
    python3 scripts/user_profile.py record <film_dir> [--video final.mp4]
    python3 scripts/user_profile.py show

WHY. Every user brings their own job, viewers and taste, and every film asked them the same things from zero: the
language, the length, the voice, whether there is music. The taste ledger (scripts/taste_ledger.py) keeps what they
CORRECTED, as rules; this keeps who they are and what they CHOSE, so the intake offers last time's answers first.
  who       their own words about themselves: role, usual viewers, where the films play (<= 6 keys)
  defaults  per purpose (teach, promo, ...): language, length, voice, music, aspect, look (the code Look, assets/looks/,
            the user approved at checkpoint 2: SKILL.md step 5 sets it, the designer offers it first next time)
            voice_engine: "edge" once the user declined the local VoxCPM2 voice (scripts/voxcpm_setup.py: not asked again)
  dials     graded preferences in their words (pace: brisk; density: rich; boldness: bold) (<= 10)
  films     the last 10 delivered: purpose, language, length, voice, music, aspect, look, concept, signature

PRECEDENCE: this request > this film's checkpoint answers > the profile. The profile makes an option the RECOMMENDED
one; it never skips a question, never overrides what the user says now, and a remembered paid voice is never spent
without this film's own permission.

CONSERVATIVE. `record` (film_deliver runs it) adds the film's line and re-infers each default from the last two films
of the same purpose: they agree -> the default; they differ -> no inferred default. One choice is not a habit. A
default the user SAID ("always English") is kept until they say otherwise; inference never overwrites it.

EMPTY AND BROKEN. No file: no profile, the intake runs as it always did, nothing is assumed. A file that cannot be read
is an error naming it, never read as empty (the next write would erase what the user built).

PRIVATE. It quotes the user, so it lives at ~/.topic-to-video/profile.json (TTV_PROFILE overrides), never in this
repo. Exit 0 ok, 1 a problem (named), 2 usage.
"""
import argparse
import json
import os
import subprocess
import sys
import time

FIELDS = ("language", "length", "voice", "music", "aspect", "look", "voice_engine")
CAPS = {"who": 6, "dials": 10}
KEEP_FILMS = 10
ANY = "any"


class ProfileError(Exception):
    pass


def profile_path():
    return os.environ.get("TTV_PROFILE") or os.path.join(os.path.expanduser("~"), ".topic-to-video", "profile.json")


def empty():
    return {"version": 1, "who": {}, "defaults": {}, "dials": {}, "films": []}


def load(path=None):
    path = path or profile_path()
    if not os.path.exists(path):
        return empty()
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        raise ProfileError("the profile %s cannot be read (%s) — fix or move it; it is not read as empty" % (path, e))
    shape = {"who": dict, "defaults": dict, "dials": dict, "films": list}
    bad = [k for k, t in shape.items() if not isinstance(data.get(k) if isinstance(data, dict) else None, t)]
    if bad:
        raise ProfileError("the profile %s has no valid %s — fix or move it" % (path, ", ".join(bad)))
    return data


def save(data, path=None):
    path = path or profile_path()
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except OSError as e:
        raise ProfileError("the profile %s cannot be written (%s) — nothing was recorded" % (path, e))


def set_entry(section, key, value, said, purpose=None, film=None, path=None):
    """What the user SAID about themselves or what they want: replaces that key's row (never a second row arguing)."""
    if section not in ("who", "default", "dial"):
        raise ValueError("section is who, default or dial, got %r" % section)
    if not all(str(x or "").strip() for x in (key, value, said)):
        raise ValueError("a profile row needs the key, the value and the user's own words (--said)")
    if section == "default" and key not in FIELDS:
        raise ValueError("a default is one of %s, got %r" % (", ".join(FIELDS), key))
    data = load(path)
    row = {"value": str(value).strip(), "said": str(said).strip(), "date": time.strftime("%Y-%m-%d")}
    if film:
        row["film"] = film
    if section == "default":
        data["defaults"].setdefault(purpose or ANY, {})[key] = row
    else:
        box = data["who" if section == "who" else "dials"]
        cap = CAPS["who" if section == "who" else "dials"]
        if key not in box and len(box) >= cap:
            raise ValueError("the profile keeps at most %d %s rows (%s) — replace or forget one first"
                             % (cap, section, ", ".join(sorted(box))))
        box[key] = row
    save(data, path)
    return row


def forget(section, key, purpose=None, path=None):
    data = load(path)
    box = (data["defaults"].get(purpose or ANY) or {}) if section == "default" else \
        data.get({"who": "who", "dial": "dials"}.get(section, ""), {})
    if key not in box:
        raise KeyError("no %s %r in the profile" % (section, key))
    del box[key]
    save(data, path)


def _json(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _aspect(video):
    if not video or not os.path.exists(video):
        return None
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                              "-of", "csv=p=0", video], capture_output=True, text=True, check=True).stdout.strip()
        w, h = (int(x) for x in out.split(",")[:2])
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None
    for name, r in (("16:9", 16 / 9), ("9:16", 9 / 16), ("1:1", 1.0), ("4:5", 0.8), ("3:4", 0.75)):
        if abs(w / h - r) < 0.02:
            return name
    return "%dx%d" % (w, h)


def length_label(seconds, aspect=None):
    """The intake's own length options, so a remembered length can be offered as one of them."""
    if seconds is None:
        return None
    if aspect == "9:16":
        return "vertical short (9:16)"
    if seconds <= 50:
        return "short promo (%d s)" % (15 * max(1, round(seconds / 15)))
    return "about 1 minute" if seconds <= 80 else "1-2 minutes" if seconds <= 130 else "2-3 minutes" \
        if seconds <= 195 else "%d minutes" % round(seconds / 60)


def film_line(d, video=None):
    """What this film chose, read from its own files; a field the files do not say is left out, never guessed."""
    cp = _json(os.path.join(d, "content_plan.json")) or {}
    sc = _json(os.path.join(d, "script.json")) or {}
    sp = _json(os.path.join(d, "shot_plan.json")) or {}
    tl = _json(os.path.join(d, "timeline.json")) or {}
    mix = _json(os.path.join(d, "audio", "mix.mix.json"))
    video = video or next((p for p in (os.path.join(d, "final.mp4"),) if os.path.exists(p)), None)
    aspect = _aspect(video)
    secs = tl.get("duration")
    voice = sc.get("voice") or (("none (type and music)" if not os.path.exists(os.path.join(d, "audio", "voice.wav"))
                                 else None) if mix else None)
    sig = sp.get("signature")
    sig = sig.get("idea") if isinstance(sig, dict) else sig
    kit = sp.get("look_kit")
    line = {"film": os.path.basename(os.path.normpath(d)), "date": time.strftime("%Y-%m-%d"),
            "purpose": cp.get("purpose"), "language": sc.get("language") or cp.get("language"),
            "seconds": round(float(secs), 1) if isinstance(secs, (int, float)) else None,
            "length": length_label(float(secs), aspect) if isinstance(secs, (int, float)) else None,
            "voice": voice, "music": None if mix is None else ("score" if mix.get("music") else "none"),
            "aspect": aspect, "look": kit.get("id") if isinstance(kit, dict) else None,
            "concept": str(sp.get("concept") or "")[:90] or None,
            "signature": str(sig or "")[:90] or None}
    return {k: v for k, v in line.items() if v is not None}


def infer(data):
    """Each purpose's inferred defaults: a field the last two films of that purpose agree on. Said defaults stay."""
    for purpose in {f.get("purpose") for f in data["films"] if f.get("purpose")}:
        box = data["defaults"].setdefault(purpose, {})
        films = [f for f in reversed(data["films"]) if f.get("purpose") == purpose]
        for field in FIELDS:
            if (box.get(field) or {}).get("said"):
                continue
            seen = [f for f in films if f.get(field)][:2]
            if len(seen) == 2 and seen[0][field] == seen[1][field]:
                box[field] = {"value": seen[0][field], "from": [seen[1]["film"], seen[0]["film"]],
                              "date": time.strftime("%Y-%m-%d")}
            else:
                box.pop(field, None)
        if not box:
            del data["defaults"][purpose]


def record(d, video=None, path=None):
    """film_deliver's write-back: this film's line (a re-delivery replaces its own), the last 10 kept, defaults
    re-inferred. Returns the line."""
    data = load(path)
    line = film_line(d, video)
    data["films"] = [f for f in data["films"] if f.get("film") != line["film"]] + [line]
    data["films"] = data["films"][-KEEP_FILMS:]
    infer(data)
    save(data, path)
    return line


def _why(row):
    return 'you said "%s"' % row["said"] if row.get("said") else "your last two films: %s" % ", ".join(row["from"])


def brief(path=None):
    data = load(path)
    if not any(data[k] for k in ("who", "defaults", "dials", "films")):
        return ["[profile] none yet — run the intake as usual; nothing is assumed about this user."]
    out = ["[profile] this user (request > this film's answers > profile; a remembered option is the RECOMMENDED one,"
           " still asked; a paid voice still needs this film's permission):"]
    for k, r in data["who"].items():
        out.append("  who · %s: %s (%s)" % (k, r["value"], _why(r)))
    for purpose, box in sorted(data["defaults"].items()):
        for field, r in box.items():
            out.append("  default · %s · %s: %s (%s)" % ("any film" if purpose == ANY else purpose, field, r["value"],
                                                         _why(r)))
    for k, r in data["dials"].items():
        out.append("  dial · %s: %s (%s)" % (k, r["value"], _why(r)))
    if data["films"]:
        out.append("  recent films, newest first (design away from them):")
        for f in reversed(data["films"]):
            said = " · ".join((k + ": %s" if k in ("music", "look") else "%s") % f[k]
                              for k in ("purpose", "language", "length", "voice", "music", "aspect", "look", "concept")
                              if f.get(k))
            out.append("    - %s %s%s" % (f.get("date", ""), f["film"], ": " + said if said else ""))
    return out


def main(argv):
    ap = argparse.ArgumentParser(description="The user's profile: who they are and what they usually choose")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("brief")
    sub.add_parser("show")
    s = sub.add_parser("set")
    s.add_argument("section", choices=("who", "default", "dial"))
    s.add_argument("key")
    s.add_argument("value")
    s.add_argument("--said", required=True)
    s.add_argument("--purpose")
    s.add_argument("--film")
    f = sub.add_parser("forget")
    f.add_argument("section", choices=("who", "default", "dial"))
    f.add_argument("key")
    f.add_argument("--purpose")
    r = sub.add_parser("record")
    r.add_argument("film_dir")
    r.add_argument("--video")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "brief":
            print("\n".join(brief()))
        elif a.cmd == "show":
            print(json.dumps(load(), ensure_ascii=False, indent=1))
        elif a.cmd == "set":
            set_entry(a.section, a.key, a.value, a.said, purpose=a.purpose, film=a.film)
            print("[profile] %s %s = %s" % (a.section, a.key, a.value))
        elif a.cmd == "forget":
            forget(a.section, a.key, purpose=a.purpose)
            print("[profile] forgot %s %s" % (a.section, a.key))
        elif a.cmd == "record":
            if not os.path.isdir(a.film_dir):
                print("[profile] no film folder %s" % a.film_dir, file=sys.stderr)
                return 2
            print("[profile] recorded %s" % json.dumps(record(a.film_dir, a.video), ensure_ascii=False))
    except (ProfileError, KeyError, ValueError) as e:
        print("[profile] " + str(e).strip("'\""), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
