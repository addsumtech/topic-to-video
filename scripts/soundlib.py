#!/usr/bin/env python3
"""soundlib — RECORDED SFX for a film: Kenney's CC0 UI Audio and Interface Sounds packs, fetched once into a local
library with a licence record, played by `sfx.py --library` for the cues they match. Every other cue stays synthesised.

    python3 scripts/soundlib.py fetch                         # download into ~/.topic-to-video/sound/ (network, ~1 MB)
    python3 scripts/soundlib.py list                          # the sounds and the cue map
    python3 scripts/soundlib.py credits <film_dir> [--write]  # what the film used, for NOTES.md
then  python3 scripts/sfx.py --cues audio/cues.json --seconds S --out audio/sfx.wav --library

WHY. A recorded tutorial's clicks and keystrokes were synthesised; the recorded Kenney clicks and keys were preferred by
the user on the Numbers tutorial (2026-12-01). (A FreePD music library was tried beside the generated score and lost a
blind A/B to it the same day: it was removed; music stays `score.py` or the user's own track.)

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


# ── command line ─────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv):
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


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
