#!/usr/bin/env python3
"""soundlib — RECORDED SFX for a film: Kenney's CC0 UI Audio and Interface Sounds packs, fetched once into a local
library with a licence record, played by `sfx.py --library` for the cues they match. Every other cue stays synthesised.

    python3 scripts/soundlib.py fetch                         # download into ~/.topic-to-video/sound/ (network, ~1 MB)
    python3 scripts/soundlib.py list                          # the sounds and the cue map
    python3 scripts/soundlib.py credits <film_dir> [--write]  # what the film used, for NOTES.md
    python3 scripts/soundlib.py music [--mood "calm warm"] [--fits "education app"] [--bpm 112] [--film <film_dir>]   # best fit first
    python3 scripts/soundlib.py fit <track id> <film_dir> [--out audio/music.wav]               # on the film's clock
then  python3 scripts/sfx.py --cues audio/cues.json --seconds S --out audio/sfx.wav --library
      python3 scripts/mix.py --music audio/music.wav --sfx audio/sfx.wav --out audio/mix.wav

WHY. A recorded tutorial's clicks and keystrokes were synthesised; the recorded Kenney clicks and keys were preferred by
the user on the Numbers tutorial (2026-12-01). (A FreePD music library was tried beside the generated score and lost a
blind A/B to it the same day: it was removed.) MIXKIT (2026-12-09): a head-to-head with a peer skill lost on sound
first ("它的背景音乐和一些音效的运用都更好"); its films use produced stock music and recorded cinematic SFX. The
slide-maker promo re-scored with a Mixkit tech-house track (stretched onto the film's 112 bpm) and recorded Mixkit
whoosh/riser/impact takes was preferred by the user over score.py + synthesised cues ("B还可以，确保和主题适配就行").
So the film vocabulary (whoosh, riser, impact, sparkle, settle, swell) maps to Mixkit takes, and the library holds
tagged Mixkit tracks (ten launch beds, 2026-12-09; thirty more across documentary, science, tension, uplift, playful,
chill, driving and calm, 2026-12-10, tagged from Mixkit's own genre/mood tags); `music` ranks them by how their tags
fit the film's tone and subject, lower for a track another film already uses (`fit` records each use in used.jsonl),
and the pick is the director's, recorded with why. `score.py` stays for a film that wants none of them.

THE LIBRARY. `assets/sound/catalog.json` names the two packs (sha256 pinned) and maps sfx.py's cue names to their
sounds; the audio lives in ~/.topic-to-video/sound/ (`TTV_SOUND_DIR` overrides), never in the repo. `fetch` checks
each page still says "CC0 License", downloads the pack through the page's own no-donation link, refuses a zip whose
sha256 differs from the pin (the source changed: a person re-checks its licence before the pin moves), converts each
sound to a 44.1 kHz mono WAV, and writes manifest.json (source, licence, sha256, duration per sound) and
licences/<pack>.txt (the page, the date, the pack's own License.txt).
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, "assets", "sound", "catalog.json")
SFX_SR = 44100                # sfx.py's rate


class LibraryError(RuntimeError):
    """The library is missing, incomplete or does not match the catalog: said with what to run."""


def lib_dir():
    return os.environ.get("TTV_SOUND_DIR") or os.path.join(os.path.expanduser("~"), ".topic-to-video", "sound")


def catalog():
    with open(CATALOG, encoding="utf-8") as f:
        return json.load(f)


def manifest():
    p = os.path.join(lib_dir(), "manifest.json")
    if not os.path.isfile(p):
        raise LibraryError("no sound library at %s: run `python3 scripts/soundlib.py fetch` (network, ~1 MB, "
                           "CC0 sources only)" % lib_dir())
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# ── fetching ─────────────────────────────────────────────────────────────────────────────────────────────────────
_UA = "topic-to-video-skill/1.0 (sound library; CC0 assets)"


def _get(url, headers=None, tries=4):
    """(bytes, final URL). Retries a 429/5xx/network failure with backoff; anything else raises."""
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=dict({"User-Agent": _UA}, **(headers or {})))
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read(), r.geturl()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or k == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if k == tries - 1:
                raise
        time.sleep(2.0 * 2 ** k)


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _pinned(data, want, what):
    got = _sha(data)
    if want and got != want:
        raise LibraryError("%s: sha256 %s, the catalog pins %s — the source changed; re-check its licence before "
                           "moving the pin in assets/sound/catalog.json" % (what, got, want))
    return got


def _decode(path, sr, ch):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", str(ch), "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    import numpy as np
    return np.frombuffer(raw, np.float32).reshape(-1, ch).astype(np.float64)


def _text(html_bytes):
    s = html_bytes.decode("utf-8", "replace")
    s = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", s, flags=re.S | re.I)
    import html as _h
    return re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def fetch(log=print):
    cat, d = catalog(), lib_dir()
    os.makedirs(os.path.join(d, "licences"), exist_ok=True)
    mp = os.path.join(d, "manifest.json")
    man = json.load(open(mp, encoding="utf-8")) if os.path.isfile(mp) else {}
    man.setdefault("sfx", {})
    man["catalog_sha256"] = _sha(open(CATALOG, "rb").read())
    today = time.strftime("%Y-%m-%d")

    def save():                                      # after every source: a failure later keeps what was fetched
        man["fetched"] = today
        with open(mp, "w", encoding="utf-8") as f:
            json.dump(man, f, indent=1)
    src = cat["sources"]["kenney"]
    for pk in cat["sfx_packs"]:
        page, _ = _get(pk["page"])
        seen = "CC0 License" in _text(page)
        if not seen:
            raise LibraryError("%s no longer says 'CC0 License': not fetched; check the page" % pk["page"])
        link, _ = _get("https://kenney.nl/download-link/" + pk["download_id"], {"Referer": pk["page"]})
        zurl = json.loads(link.decode("utf-8")).get("url")
        if not zurl:
            raise LibraryError("kenney.nl gave no download link for %s" % pk["page"])
        zdata, _ = _get(zurl, {"Referer": pk["page"]})
        zsha = _pinned(zdata, pk.get("sha256"), pk["page"])
        pdir = os.path.join(d, "sfx", pk["id"])
        os.makedirs(pdir, exist_ok=True)
        z = zipfile.ZipFile(io.BytesIO(zdata))
        lic = ""
        n = 0
        for info in z.infolist():
            base = os.path.basename(info.filename)          # never a path from the archive (zip-slip)
            if base.lower() == "license.txt":
                lic = z.read(info).decode("utf-8", "replace")
            if not base.lower().endswith(".ogg") or "/audio/" not in "/" + info.filename.lower():
                continue
            data = z.read(info)
            name = base[:-4]
            op = os.path.join(pdir, base)
            open(op, "wb").write(data)
            wp = os.path.join(pdir, name + ".wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", op, "-ac", "1", "-ar", str(SFX_SR),
                            "-c:a", "pcm_s16le", wp], check=True)
            x = _decode(wp, SFX_SR, 1)
            man["sfx"]["%s/%s" % (pk["id"], name)] = {
                "pack": pk["id"], "name": name, "ogg": os.path.relpath(op, d), "wav": os.path.relpath(wp, d),
                "sha256": _sha(data), "duration": round(len(x) / float(SFX_SR), 3),
                "source": pk["page"], "author": pk["author"], "pack_title": pk["title"],
                "pack_sha256": zsha, "licence": src["licence"], "licence_url": src["licence_url"]}
            n += 1
        with open(os.path.join(d, "licences", pk["id"] + ".txt"), "w", encoding="utf-8") as f:
            f.write("%s — %s by %s\npage: %s (fetched %s; it reads \"CC0 License\")\nzip sha256: %s\n\n"
                    "The pack's own License.txt:\n%s\n" % (pk["id"], pk["title"], pk["author"], pk["page"], today,
                                                           zsha, lic.strip() or "(none in the zip)"))
        save()
        log("[soundlib] %s: %d sounds" % (pk["id"], n))
    mk = cat["sources"].get("mixkit")
    if not mk and any(e.get("source") for e in cat.get("sfx_files", [])):
        raise LibraryError("catalog.json has sounds and no `mixkit` source")
    if not mk or not (cat.get("sfx_files") or cat.get("music")):
        return man

    def one(e):
        wp = os.path.join(d, "sfx", e["id"] + ".wav")
        if e["id"] in man["sfx"] and os.path.isfile(wp):
            return
        data, _ = _get(e["url"])
        _pinned(data, e["sha256"], e["url"])
        os.makedirs(os.path.dirname(wp), exist_ok=True)
        mp3 = wp[:-4] + ".mp3"
        open(mp3, "wb").write(data)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-ac", "1", "-ar", str(SFX_SR), "-c:a", "pcm_s16le",
                        wp], check=True)
        own = e.get("source")                        # a sound from elsewhere names its source, its page and who made it
        src = cat["sources"][own] if own else mk
        man["sfx"][e["id"]] = {"pack": own + ":" + e["id"] if own else "mixkit-sfx", "name": e["name"], "wav": os.path.relpath(wp, d),
                               "sha256": e["sha256"], "duration": round(len(_decode(wp, SFX_SR, 1)) / float(SFX_SR), 3),
                               "source": e.get("page") or e["url"], "author": e.get("author") or "Mixkit",
                               "pack_title": e["name"] if own else "Mixkit free sound effects",
                               "licence": src["licence"], "licence_url": src["licence_url"]}

    # the recorded voices only the drawn figures play (`foley_map`) come last: one that cannot be had is left out and named,
    # and takes no click and no music with it
    foley_ids = {t[0] for q in cat.get("foley_map", {}).values() for t in q["takes"]}
    for e in cat.get("sfx_files", []):
        if e["id"] not in foley_ids:
            one(e)
    man.setdefault("music", {})
    for t in cat.get("music", []):
        mp3 = os.path.join(d, "music", "mixkit-%s.mp3" % t["id"])
        if not (os.path.isfile(mp3) and _sha(open(mp3, "rb").read()) == t["sha256"]):
            data, _ = _get(t["url"])
            _pinned(data, t["sha256"], t["url"])
            os.makedirs(os.path.dirname(mp3), exist_ok=True)
            open(mp3, "wb").write(data)
        man["music"][t["id"]] = {"file": os.path.relpath(mp3, d), "sha256": t["sha256"], "source": t["url"],
                                 "licence": mk["licence"], "licence_url": mk["licence_url"]}
    save()
    for e in cat.get("sfx_files", []):
        if e["id"] in foley_ids:
            try:
                one(e)
            except (OSError, LibraryError, subprocess.CalledProcessError) as x:
                log("[soundlib] WARN %s could not be had, films that name it stay silent there: %s" % (e["id"], x))
    save()
    log("[soundlib] mixkit: %d sounds, %d tracks" % (sum(e["id"] in man["sfx"] for e in cat.get("sfx_files", [])), len(cat.get("music", []))))
    return man


# ── SFX ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def sfx_bank(log=print):
    """({cue: [takes as float32 at sfx.SR]}, {cue: [sound ids]}) for every mapped cue: each take level-matched to the
    synthesised cue's own peak, so a cue list's gains mean what they meant. Unmapped cues stay synthesised."""
    import numpy as np
    import sfx
    man, cat = manifest(), catalog()
    takes, used = {}, {}
    for name, entries in cat["sfx_map"].items():
        ref = float(np.max(np.abs(sfx.cue(name))))
        for e in entries:
            layers = [[e, 0.0, 1.0]] if isinstance(e, str) else e
            parts = []
            for sid, off, g in layers:
                if sid not in man["sfx"]:
                    raise LibraryError("the library has no %s: run `python3 scripts/soundlib.py fetch`"
                                       % sid)
                parts.append((int(round(off * sfx.SR)), g, _decode(os.path.join(lib_dir(), man["sfx"][sid]["wav"]),
                                                                   sfx.SR, 1)[:, 0]))
                used.setdefault(name, []).append(sid)
            a = np.zeros(max(o + len(s) for o, _g, s in parts))
            for o, g, s in parts:
                a[o:o + len(s)] += g * s
            takes.setdefault(name, []).append((a / (np.max(np.abs(a)) or 1.0) * ref).astype(np.float32))
    log("[sfx] library takes for %s; synthesised: the rest" % ", ".join(sorted(takes)))
    return takes, used


def foley(name, nth=0, sr=48000):
    """(the nth take of a recorded foley sound as float samples at `sr`, peak 1; its sound id), None when the library here
    does not have it. KeyError for a name that is not recorded (`foley_names`)."""
    takes = catalog()["foley_map"][name]["takes"]
    sid, a, b = takes[nth % len(takes)]
    try:
        x = _decode(os.path.join(lib_dir(), manifest()["sfx"][sid]["wav"]), sr, 1)[:, 0]
    except (LibraryError, KeyError, OSError, subprocess.CalledProcessError):
        return None
    import numpy as np
    x = np.array(x[int(a * sr):int(b * sr)], dtype=float)
    i, o = int(.006 * sr), min(len(x) // 3, int(.18 * sr))      # the cut is not heard: in at once, out over a fifth of a second
    x[:i] *= np.linspace(0, 1, i)
    x[-o:] *= np.linspace(1, 0, o) ** 1.5
    return x / (np.abs(x).max() + 1e-9), sid


def foley_names():
    """{name: what it is} of the sounds toon_foley.py plays from recordings"""
    return {k: v["what"] for k, v in catalog().get("foley_map", {}).items()}


def sfx_credits(used_ids):
    man = manifest()
    packs = {}
    for sid in sorted(set(used_ids)):
        s = man["sfx"][sid]
        packs.setdefault(s["pack"], {"what": "SFX", "title": s["pack_title"], "author": s["author"],
                                     "source": s["source"], "licence": s["licence"], "licence_url": s["licence_url"],
                                     "files": []})["files"].append(s["name"])
    return list(packs.values())


def credits(film_dir, write=False):
    """The sound credits of a film from its audio/*.credits.json: a CC0 asset needs none, so this is a record."""
    a = os.path.join(film_dir, "audio")
    items = []
    for f in sorted(os.listdir(a)) if os.path.isdir(a) else []:
        if f.endswith(".credits.json"):
            items += json.load(open(os.path.join(a, f), encoding="utf-8"))
    lines = ["## Sound credits", ""]
    for c in items:
        lines.append("- %s: \"%s\" by %s — %s (%s, %s; no attribution required)%s"
                     % (c["what"], c["title"], c["author"], c["source"], c["licence"], c["licence_url"],
                        ("; sounds: " + ", ".join(c["files"])) if c.get("files") else ""))
    if not items:
        lines.append("- all sound synthesised in the pipeline (score.py, sfx.py): no third-party audio")
    text = "\n".join(lines) + "\n"
    if write:
        p = os.path.join(film_dir, "NOTES.md")
        old = open(p, encoding="utf-8").read() if os.path.isfile(p) else ""
        old = re.sub(r"\n*## Sound credits\n.*?(?=\n## |\Z)", "", old, flags=re.S).rstrip("\n")
        open(p, "w", encoding="utf-8").write((old + "\n\n" if old else "") + text)
    return text


# ── music ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _words(text):
    return set(re.findall(r"[a-z]+", (text or "").lower())) - {"a", "an", "the", "and", "or", "of", "for", "no", "not"}


def used_tracks():
    """{track id: [(film folder, date)]}: every film a track was fitted to (`fit` records it in used.jsonl)."""
    used, p = {}, os.path.join(lib_dir(), "used.jsonl")
    if os.path.isfile(p):
        for line in open(p, encoding="utf-8"):
            if line.strip():
                u = json.loads(line)
                films = used.setdefault(u["id"], [])
                if u["film"] not in [f for f, _ in films]:
                    films.append((u["film"], u["date"]))
    return used


def _record_use(track_id, film_dir):
    p = os.path.join(lib_dir(), "used.jsonl")
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": str(track_id), "film": os.path.abspath(film_dir),
                            "date": time.strftime("%Y-%m-%d")}) + "\n")


def music_rank(mood="", fits="", bpm=None, film_dir=None):
    """[(score, track, why)] best first. Tags matched word for word against the film's tone (`mood`) and subject
    (`fits`); a tempo near the film's clock is a small bonus (a stretch past ±15 % is refused by `fit`). A track
    another film already uses ranks lower and says where (2026-12-10: with ten tracks the films began to share a
    score; a viewer who hears the same bed under two products hears a template). `film_dir`: this film's own earlier
    fit is not held against it."""
    want_m, want_f = _words(mood), _words(fits)
    used = used_tracks()
    this = film_dir and os.path.abspath(film_dir)
    out = []
    for t in catalog().get("music", []):
        hit_m = sorted(want_m & (_words(t["mood"]) | _words(t["genre"])))
        hit_f = sorted(want_f & _words(t["fits"]))
        score = 2 * len(hit_m) + 2 * len(hit_f)
        why = []
        if hit_m:
            why.append("mood: " + ", ".join(hit_m))
        if hit_f:
            why.append("fits: " + ", ".join(hit_f))
        if bpm and t.get("bpm"):
            r = float(bpm) / t["bpm"]
            if 0.85 <= r <= 1.15:
                score += 1 if abs(r - 1) < 0.06 else 0.5
                why.append("tempo %s→%s" % (t["bpm"], bpm))
            else:
                score -= 3
                why.append("tempo %s is too far from %s" % (t["bpm"], bpm))
        others = [(f, d) for f, d in used.get(t["id"], []) if f != this]
        if others:
            score -= 3 * len(others)
            why.append("already used in " + ", ".join("%s (%s)" % (os.path.basename(f), d) for f, d in others))
        out.append((score, t, "; ".join(why) or "no tag in common"))
    return sorted(out, key=lambda x: -x[0])


def fit(track_id, film_dir, out=None):
    """The track on the film's clock: stretched onto the clock's bpm (timeline.json `bpm`) when it has one, a beat
    of the track's own grid on t=0, cut to the film's length with short fades, plus audio/<out>.credits.json."""
    import beatgrid
    t = next((x for x in catalog().get("music", []) if x["id"] == str(track_id)), None)
    if t is None:
        raise LibraryError("no track %r in the catalog (soundlib.py music lists them)" % track_id)
    tl = json.load(open(os.path.join(film_dir, "timeline.json"), encoding="utf-8"))
    dur = float(tl["duration"])
    if t["seconds"] < dur + 1:
        raise LibraryError("track %s is %.0f s, the film %.0f s: pick a longer one" % (track_id, t["seconds"], dur))
    man = manifest()
    if str(track_id) not in man.get("music", {}):
        raise LibraryError("track %s is not fetched: run `python3 scripts/soundlib.py fetch`" % track_id)
    src = os.path.join(lib_dir(), man["music"][str(track_id)]["file"])
    ratio, start = 1.0, 0.0
    if t.get("bpm"):
        g = beatgrid.detect(src, max_seconds=60, log=lambda *a: None)
        if g is None:
            raise LibraryError("track %s has no steady beat to align to: pick another, or cut on phrases" % track_id)
        offset = float(g.offset_s)                       # the track's first downbeat: the film's bars on its bars
        if tl.get("bpm"):
            ratio = float(tl["bpm"]) / t["bpm"]
            if not 0.85 <= ratio <= 1.15:
                raise LibraryError("track %s is %s bpm, the film's clock %s: a %.0f %% stretch sounds wrong; pick a "
                                   "track within ±15 %% or rebuild the clock on %s (type_clock.py --bpm)"
                                   % (track_id, t["bpm"], tl["bpm"], abs(ratio - 1) * 100, t["bpm"]))
        start = offset / ratio
    out = out or os.path.join(film_dir, "audio", "music.wav")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    af = ("atempo=%.5f," % ratio if abs(ratio - 1) > 1e-3 else "") + \
        "atrim=start=%.4f,asetpts=PTS-STARTPTS,atrim=end=%.3f,afade=t=in:st=0:d=0.3,afade=t=out:st=%.3f:d=2.0" \
        % (start, dur, max(0.0, dur - 2.0))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", af, "-ac", "2", "-ar", "48000", out], check=True)
    cred = [{"what": "Music", "title": "%s (Mixkit #%s)" % (t["title"], t["id"]), "author": "Mixkit",
             "source": t["url"], "licence": catalog()["sources"]["mixkit"]["licence"],
             "licence_url": catalog()["sources"]["mixkit"]["licence_url"]}]
    json.dump(cred, open(os.path.splitext(out)[0] + ".credits.json", "w"), indent=1)
    _record_use(track_id, film_dir)
    return out, ratio, start


# ── command line ─────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv):
    if argv and argv[0] in ("music", "fit"):
        return _music_cli(argv)
    if not argv or argv[0] not in ("fetch", "list", "credits"):
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "fetch":
            _c.refuse_unknown(rest, usage="usage: soundlib.py fetch")
            fetch()
            return 0
        if cmd == "list":
            _c.refuse_unknown(rest, usage="usage: soundlib.py list")
            man = manifest()
            for name, entries in sorted(catalog()["sfx_map"].items()):
                print("%-6s %s" % (name, " | ".join(e if isinstance(e, str) else " + ".join(x[0] for x in e)
                                                     for e in entries)))
            print("%d sounds (%s); every other cue is synthesised" % (
                len(man["sfx"]), ", ".join(sorted({s["pack"] for s in man["sfx"].values()}))))
            return 0
        _c.refuse_unknown(rest, valued=(), switches=("write",), usage="usage: soundlib.py credits <film_dir> [--write]")
        pos = [a for a in rest if not a.startswith("--")]
        if len(pos) != 1 or not os.path.isdir(pos[0]):
            print("usage: soundlib.py credits <film_dir> [--write]", file=sys.stderr)
            return 2
        print(credits(pos[0], "--write" in rest), end="")
        return 0
    except LibraryError as e:
        print("soundlib: %s" % e, file=sys.stderr)
        return 1


def _music_cli(argv):
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "music":
            _c.refuse_unknown(rest, valued=("mood", "fits", "bpm", "film"),
                              usage="usage: soundlib.py music [--mood M] [--fits F] [--bpm B] [--film <film_dir>]")
            bpm = _c.argflag(rest, "bpm", None)
            for score, t, why in music_rank(_c.argflag(rest, "mood", ""), _c.argflag(rest, "fits", ""), bpm and float(bpm),
                                            _c.argflag(rest, "film", None)):
                print("%-5s %4.1f  %-24s %-26s %4s bpm  %s  [%s]" % (t["id"], score, t["genre"][:24], t["mood"][:26],
                                                                  t.get("bpm") or "-", t["energy"], why))
            print("(pick by ear and by the film's tone; record the pick and why in NOTES.md)")
            return 0
        _c.refuse_unknown(rest, valued=("out",), usage="usage: soundlib.py fit <track id> <film_dir> [--out audio/music.wav]")
        pos = [a for a in rest if not a.startswith("--") and a != _c.argflag(rest, "out", None)]
        if len(pos) != 2 or not os.path.isdir(pos[1]):
            print("usage: soundlib.py fit <track id> <film_dir> [--out audio/music.wav]", file=sys.stderr)
            return 2
        out, ratio, start = fit(pos[0], pos[1], _c.argflag(rest, "out", None))
        print("[soundlib] %s: track %s x%.3f tempo, from %.3f s of the stretched track (its first downbeat on t=0)"
              % (out, pos[0], ratio, start))
        return 0
    except LibraryError as e:
        print("soundlib: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
