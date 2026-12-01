#!/usr/bin/env python3
"""soundlib — REAL sound for a film: CC0 music (FreePD) and CC0 SFX (Kenney), fetched once into a local library with a
licence record per source, then cut to the film and put on its clock. The generated score (score.py) and the
synthesised SFX (sfx.py) stay the fallback: nothing here is needed for a film to have sound.

    python3 scripts/soundlib.py fetch [--only music|sfx]      # download + analyse into ~/.topic-to-video/sound/
    python3 scripts/soundlib.py list                          # the library: tempo, energy, ending, licence
    python3 scripts/soundlib.py pick --seconds S [--energy low|mid|high] [--bpm B]
    python3 scripts/soundlib.py cut <id> --seconds S --out audio/music.wav [--cuts T1,T2,..|_plan.json] [--hit T]
    python3 scripts/soundlib.py credits <film_dir> [--write]  # what the film used, for NOTES.md
then  python3 scripts/sfx.py --cues audio/cues.json --seconds S --out audio/sfx.wav --library
      python3 scripts/mix.py --voice audio/voice.wav --music audio/music.wav --sfx audio/sfx.wav --out audio/mix.wav

WHY. Every sound was synthesised in numpy, and the pipeline cannot hear: a product or launch film is where a real
recording is worth most (an explainer has no music by policy; that is unchanged).

THE LIBRARY. `assets/sound/catalog.json` is the curated list (9 tracks for product/launch films, two Kenney packs, the
cue map) with every file's sha256 pinned; the audio lives in ~/.topic-to-video/sound/ (`TTV_SOUND_DIR` overrides),
never in the repo. `fetch` writes manifest.json there (source URL as fetched, licence, title/author, sha256, duration,
and for music the beat grid, bars, ending and listen-proxies) and licences/<source>.txt (the page, the licence text
seen, the date). A file whose sha256 differs from the catalog is refused: the source changed, so its licence is
re-checked by a person before the pin moves.

THE BEAT GRID of a track is beatgrid.detect (Ellis 2007 in numpy/scipy, already the pipeline's detector; librosa is
not installed and is not needed) run on 30 s windows every 15 s: a whole song's intro and breaks pull the onset level
under the detector's gate, a window of groove does not. The windows must agree on one tempo (within 0.5 %); the phase
is the majority of their beats (a window locked half a beat off is outvoted), refitted as one line through every
agreeing beat; beat one is the downbeat the windows vote for. A track whose windows do not agree is refused.

THE CUT. The film's music starts on a downbeat (or `pre` seconds before one, chosen so the film's cuts sit on beats:
`--cuts`), plays whole bars, and ENDS ON THE TRACK'S OWN ENDING: the head is spliced on a bar line to the last
`TAIL_BARS` bars before the track's final hit, so the composer's ending lands `--hit` (default: as late as leaves a
second of ring before the film ends). The splice jumps a whole number of 4-bar phrases (the start moves 0-3 bars into
the intro to make it so); a 40 ms crossfade ends before the downbeat so its attack is kept. A track with no clean
ending (it fades out) gets a BUTTON: its downbeat at the end of a phrase, held 0.12 s, then a 0.25 s decay — never a
fade in the middle of a phrase. The grid of the cut is written beside it (<out>.beats.json: bpm, first downbeat,
beats, the hit, the splice) for type_clock (`--bpm`, `--offset`) and anything that reads beat times.

THE PIPELINE CANNOT HEAR. Tempo, phase, ending and the listen-proxies are measurements; whether a track suits a film is
a person's call, made by listening.
"""
import hashlib
import io
import json
import math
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
SR = 48000                    # music: the delivery rate (mix.py and score.py work at 48 kHz)
SFX_SR = 44100                # sfx.py's rate
WIN_S, HOP_S = 30.0, 15.0     # beat analysis windows
MIN_AGREE = 0.4               # the share of windows that must find the same tempo
TAIL_BARS = 4                 # bars of the track's own ending played into its final hit
RING_MIN = 1.0                # the final hit leaves at least this much film for its ring
XFADE_S = 0.04                # the splice's crossfade, ending at the downbeat
BUTTON_HOLD, BUTTON_TAU = 0.12, 0.25
MUSIC_LUFS = -18.0            # the cut's level before mix.py (which sets the real balance by measurement)
_USAGE = __doc__.strip().splitlines()[2].strip()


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
        raise LibraryError("no sound library at %s: run `python3 scripts/soundlib.py fetch` (network, ~45 MB, "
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


def fetch(only=None, log=print):
    cat, d = catalog(), lib_dir()
    os.makedirs(os.path.join(d, "licences"), exist_ok=True)
    mp = os.path.join(d, "manifest.json")
    man = json.load(open(mp, encoding="utf-8")) if os.path.isfile(mp) else {}
    man.setdefault("music", {})
    man.setdefault("sfx", {})
    man["catalog_sha256"] = _sha(open(CATALOG, "rb").read())
    today = time.strftime("%Y-%m-%d")

    def save():                                      # after every source: a failure later keeps what was fetched
        man["fetched"] = today
        with open(mp, "w", encoding="utf-8") as f:
            json.dump(man, f, indent=1)
    if only in (None, "sfx"):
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
    if only in (None, "music"):
        src = cat["sources"]["freepd"]
        home, home_url = _get(src["archived_page"].replace("/https://", "id_/https://", 1))
        said = [s for s in re.split(r"(?<=[.!?])\s+", _text(home)) if "CC0 1.0 Universal" in s]
        if not said:
            raise LibraryError("the archived FreePD page no longer states CC0 1.0 Universal: not fetched")
        with open(os.path.join(d, "licences", "freepd.txt"), "w", encoding="utf-8") as f:
            f.write("FreePD — %s\npage: %s (archived copy read %s: %s)\nlicence: %s <%s>\nthe page says: %s\n"
                    "noted when curated: %s\nnote: %s\n" % (src["name"], src["page"], today, home_url, src["licence"],
                                                           src["licence_url"], " ".join(said), src["licence_seen"],
                                                           src["note"]))
        mdir = os.path.join(d, "music")
        os.makedirs(mdir, exist_ok=True)
        for t in cat["music"]:
            path = os.path.join(mdir, t["file"])
            url = cat["music_url"].format(file=urllib.request.quote(t["file"]))
            if os.path.isfile(path) and _sha(open(path, "rb").read()) == t["sha256"] and t["id"] in man["music"]:
                log("[soundlib] %s: have it" % t["id"])
                continue
            data, final = _get(url)
            sha = _pinned(data, t["sha256"], t["file"])
            open(path, "wb").write(data)
            a = analyse(_decode(path, SR, 1)[:, 0], SR)
            if a.get("refused"):
                raise LibraryError("%s: %s — take it out of the catalog" % (t["id"], a["refused"]))
            man["music"][t["id"]] = dict(
                {k: t[k] for k in ("id", "title", "author", "description", "category")},
                file=os.path.relpath(path, d), source=final, original_url="https://freepd.com/music/" + t["file"],
                sha256=sha, licence=src["licence"], licence_url=src["licence_url"], **a)
            save()
            log("[soundlib] %s: %.1f s, %.2f BPM, ending %s" % (t["id"], a["duration"], a["bpm"], a["ending"]["kind"]))
    save()
    return man


# ── analysis ─────────────────────────────────────────────────────────────────────────────────────────────────────
def grid_of(x, sr, log=None):
    """(bpm, first downbeat s, info) from 30 s windows that agree, or (None, None, reason)."""
    import numpy as np
    import beatgrid
    dur = len(x) / float(sr)
    starts = np.arange(0.0, max(1.0, dur - WIN_S) + 1e-9, HOP_S)
    found = []
    for a in starts:
        g = beatgrid.detect(x[int(a * sr): int((a + WIN_S) * sr)], sr=sr, log=log or (lambda m: None))
        if g is not None:
            found.append((a, g))
    if not found:
        return None, None, "no 30 s window holds a beat the detector trusts"
    bpm0 = float(np.median([g.bpm for _a, g in found]))
    agree = [(a, g) for a, g in found if abs(g.bpm / bpm0 - 1.0) <= 0.005]
    if len(agree) < max(2, MIN_AGREE * len(starts)):
        return None, None, ("only %d of %d windows agree on a tempo (%s BPM)"
                            % (len(agree), len(starts), sorted({round(g.bpm, 1) for _a, g in found})))
    per = 60.0 / bpm0
    beats = np.concatenate([a + np.asarray(g.info["beats"]) for a, g in agree])
    # THE MAJORITY PHASE: a window locked half a beat off is outvoted, not averaged in
    ph = np.mod(beats, per) / per
    hist = np.bincount(np.floor(ph * 16).astype(int) % 16, minlength=16)
    k = int(np.argmax(hist[np.arange(16)] + hist[(np.arange(16) - 1) % 16] + hist[(np.arange(16) + 1) % 16]))
    c = (k + 0.5) / 16.0
    near = np.abs(((ph - c + 0.5) % 1.0) - 0.5) < 2.0 / 16.0
    ang = np.angle(np.mean(np.exp(2j * np.pi * ph[near])))
    a0 = (ang / (2 * np.pi)) % 1.0 * per
    # windows locked off that phase (half a beat late) are dropped whole; the rest must still be enough
    keep = []
    for a, g in agree:
        b = a + np.asarray(g.info["beats"])
        if np.mean(np.abs(((b - a0) / per + 0.5) % 1.0 - 0.5) * per < 0.04) >= 0.6:
            keep.append(b)
    if len(keep) < max(2, MIN_AGREE * len(starts)):
        return None, None, "only %d of %d windows agree on the beat's phase" % (len(keep), len(starts))
    beats = np.concatenate(keep)
    idx = np.round((beats - a0) / per)
    ok = np.abs(beats - (a0 + idx * per)) < 0.04
    A = np.vstack([np.ones(ok.sum()), idx[ok]]).T
    (b0, per), *_ = np.linalg.lstsq(A, beats[ok], rcond=None)
    res = beats[ok] - (b0 + idx[ok] * per)
    steady = float(np.median(np.abs(res))) * 1000.0
    if ok.mean() < 0.8 or steady > 20.0:
        return None, None, "its beats do not sit on one grid (%.0f%% within 40 ms, median %.0f ms)" % (
            100 * ok.mean(), steady)
    # BEAT ONE: each window's downbeat votes for a position mod 4 on the fitted grid, weighted by its strength
    votes = np.zeros(4)
    for a, g in agree:
        n = int(round((a + g.offset_s - b0) / per))
        votes[n % 4] += max(0.05, g.info.get("downbeat_strength", 0.0))
    db = int(np.argmax(votes))
    first = b0 + db * per
    first -= math.floor(first / (4 * per)) * 4 * per                 # the first downbeat at or after 0
    return 60.0 / per, first, {"windows": "%d/%d" % (len(agree), len(starts)), "steady_ms": round(steady, 1),
                               "downbeat_votes": [round(float(v), 2) for v in votes]}


def analyse(x, sr):
    """A track's beat grid, bars, ending and listen-proxies (mono float at `sr`). {'refused': why} when there is no
    grid to cut it on."""
    import numpy as np
    import beatgrid
    import score
    bpm, first, info = grid_of(x, sr)
    dur = len(x) / float(sr)
    if bpm is None:
        return {"refused": info, "duration": round(dur, 2)}
    per, bar = 60.0 / bpm, 240.0 / bpm
    downs = np.arange(first, dur, bar)
    beats = np.arange(first - per * math.floor(first / per), dur, per)
    hop = int(0.05 * sr)
    n = len(x) // hop
    rms = 20 * np.log10(np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1)) + 1e-9)
    bar_db = [float(20 * np.log10(np.sqrt(np.mean(x[int(d * sr): int((d + bar) * sr)] ** 2)) + 1e-9)) for d in downs]
    ref = float(np.median(bar_db))
    loud = np.flatnonzero(rms > ref - 40.0)
    end_s = float((loud[-1] + 1) * hop / sr) if len(loud) else dur
    env, fr, t0 = beatgrid.onset_env(x, sr)

    def onset_at(t):
        i = int(round((t - t0) * fr))
        return float(env[max(0, i - 12): i + 13].max()) if 0 <= i < len(env) else 0.0
    # THE ENDING: the bar line where the track's groove stops for good — after the last bar that is at groove level AND
    # keeps its beats (a final hit is a strong beat one with nothing after it, a stop is silence). If beats still play
    # after it (a fade-out), there is no composed ending to land: the cut makes a button instead.
    beat_on = np.array([onset_at(b) for b in beats])
    groove = float(np.median(beat_on)) if len(beat_on) else 0.0
    gb = [i for i, d in enumerate(downs) if bar_db[i] >= ref - 6.0
          and np.mean([onset_at(d + q * per) for q in range(4)]) >= 0.5 * groove]
    ending = {"kind": "button", "end_s": round(end_s, 3)}
    if gb and gb[-1] + 1 < len(downs):
        e = float(downs[gb[-1] + 1])
        later = beat_on[(beats > e + 0.75 * per) & (beats < min(end_s, e + 2 * bar))]
        if e < end_s - 0.5 and not (later >= 0.6 * groove).any():
            ending = {"kind": "hit", "hit_s": round(e, 4), "end_s": round(end_s, 3), "ring_s": round(end_s - e, 2),
                      "hit_strength": round(onset_at(e) / (groove or 1.0), 2)}
    # ENERGY (a proxy): onsets a second above the envelope's own spread, over the bars at groove level
    pk = (env[1:-1] > env[:-2]) & (env[1:-1] >= env[2:]) & (env[1:-1] > 1.0)
    rate = float(pk.sum()) / max(1.0, end_s)
    lp = score.listen_proxy(x[: int(min(dur, 120.0) * sr)], sr) if sr == score.SR else {}
    return {"duration": round(dur, 2), "bpm": round(bpm, 3), "first_downbeat_s": round(float(first), 4),
            "beats": [round(float(b), 4) for b in beats if b <= end_s],
            "downbeats": [round(float(d), 4) for d in downs if d <= end_s], "bar_db": [round(v, 1) for v in bar_db],
            "ending": ending, "onset_rate": round(rate, 2), "grid": info,
            "lufs": lp.get("lufs"), "crest_db": lp.get("crest_db"), "bands": lp.get("bands")}


# ── choosing and cutting ─────────────────────────────────────────────────────────────────────────────────────────
def pick(man, seconds, energy=None, bpm=None):
    """Tracks long enough for the film, ranked: by energy tier (onset rate, split in thirds over the library), then
    by tempo distance when `bpm` is asked. [(id, why)]."""
    tracks = [t for t in man["music"].values() if t["duration"] >= seconds + 10.0]
    rates = sorted(t["onset_rate"] for t in man["music"].values())

    def tier(r):
        q = rates.index(r) / max(1.0, len(rates) - 1.0)
        return "low" if q < 1 / 3.0 else "mid" if q < 2 / 3.0 else "high"
    order = {"low": 0, "mid": 1, "high": 2}

    def key(t):
        e = abs(order[tier(t["onset_rate"])] - order[energy]) if energy else 0
        b = abs(t["bpm"] - bpm) / bpm if bpm else 0.0
        return (e, b, t["id"])
    return [(t["id"], "%s energy (%.1f onsets/s), %.1f BPM, ending %s, %.0f s" % (
        tier(t["onset_rate"]), t["onset_rate"], t["bpm"], t["ending"]["kind"], t["duration"]))
        for t in sorted(tracks, key=key)]


def align(cuts, per):
    """The pickup (0 <= pre < per) that puts the film's cuts nearest the beats: the beat grid's phase on the film."""
    import numpy as np
    if not cuts:
        return 0.0
    c = np.asarray(cuts, dtype=float)
    best = None
    for pre in np.arange(0.0, per, 0.001):
        e = np.abs(((c - pre + per / 2) % per) - per / 2)
        cost = float(np.mean(e))
        if best is None or cost < best[0] - 1e-9:
            best = (cost, pre)
    return float(best[1])


def plan_cut(t, seconds, cuts=None, hit=None):
    """Where the film's music comes from in track `t` (a manifest entry). Times in the track are `t`'s, times on the
    film are the film's. Raises ValueError when the track cannot make a film this long."""
    per, bar = 60.0 / t["bpm"], 240.0 / t["bpm"]
    downs = t["downbeats"]
    p0 = align(cuts, per)
    end = t["ending"]
    target = (seconds - RING_MIN) if hit is None else float(hit)
    best = None
    for j in range(4):                                   # whole beats added to the pickup move the downbeats
        pre = p0 + j * per
        if hit is None:
            N = int(math.floor((target - pre) / bar + 1e-9))
        else:
            N = int(round((target - pre) / bar))
            while pre + N * bar > seconds - RING_MIN + 1e-9:
                N -= 1
        if N < 1:
            continue
        H = pre + N * bar
        cost = abs(target - H)
        if best is None or cost < best[0] - 1e-6:
            best = (cost, pre, N, H)
    if best is None:
        raise ValueError("a %.1f s film is shorter than one bar of this track" % seconds)
    _c0, pre, N, H = best
    # the first usable downbeat leaves room for the pickup
    s0 = next(i for i, d in enumerate(downs) if d - pre >= -1e-6)
    plan = {"pre": round(pre, 4), "bars_to_hit": N, "hit_film_s": round(H, 4), "bpm": t["bpm"]}
    if end["kind"] == "hit":
        hb = int(round((end["hit_s"] - t["first_downbeat_s"]) / bar))   # the hit's downbeat index
        E = min(TAIL_BARS, N)
        # the splice must jump a whole number of phrases: the start moves 0-3 bars in
        for k in range(4):
            s = s0 + k
            if (hb - s - N) % 4 == 0 and hb - s - N >= 0:
                break
        else:
            s = s0
        if hb - s - N < 0:
            raise ValueError("the track's ending comes %.1f s too early for a %.1f s film (its hit is %d bars in)"
                             % ((s + N - hb) * bar, seconds, hb))
        n = N - E
        plan.update(kind="hit", start_s=round(downs[s] - pre, 4), head_end_s=round(downs[s] + n * bar, 4),
                    tail_s=round(end["hit_s"] - E * bar, 4), tail_end_s=end["end_s"],
                    splice_film_s=round(pre + n * bar, 4) if hb - s - N > 0 else None,
                    jump_bars=hb - s - N)
    else:
        for k in range(4):
            if (N + k) % 4 == 0:
                break
        s = s0 + k
        if s + N >= len(downs):
            raise ValueError("the track is too short for a %.1f s film" % seconds)
        plan.update(kind="button", start_s=round(downs[s] - pre, 4), head_end_s=round(downs[s + N], 4),
                    tail_s=None, splice_film_s=None, jump_bars=0)
    return plan


def render_cut(x, plan, seconds, sr=SR):
    """The cut as an (n, ch) float array, `seconds` long."""
    import numpy as np
    n_out = int(round(seconds * sr))
    i0 = int(round(plan["start_s"] * sr))
    pad = max(0, -i0)
    src = np.concatenate([np.zeros((pad, x.shape[1])), x]) if pad else x
    i0 += pad
    ih = int(round(plan["head_end_s"] * sr)) + pad
    if plan["kind"] == "hit":
        xf = int(XFADE_S * sr)
        head = src[i0:ih].copy()
        it = int(round(plan["tail_s"] * sr)) + pad
        tail = src[it - xf: int(round(plan["tail_end_s"] * sr)) + pad].copy()
        if plan["jump_bars"] == 0:
            out = src[i0: int(round(plan["tail_end_s"] * sr)) + pad].copy()
        else:
            # equal-power, over the 40 ms BEFORE the downbeat: the tail's own downbeat attack plays whole
            w = np.linspace(0.0, 1.0, xf)[:, None]
            head[-xf:] = head[-xf:] * np.cos(w * np.pi / 2) + tail[:xf] * np.sin(w * np.pi / 2)
            out = np.concatenate([head, tail[xf:]])
    else:
        hold, tau = int(BUTTON_HOLD * sr), BUTTON_TAU
        ring = int(6 * tau * sr)
        seg = src[i0: ih + hold + ring].copy()
        g = np.ones(len(seg))
        k = ih - i0 + hold
        g[k:] = np.exp(-np.arange(len(seg) - k) / (tau * sr))
        out = seg * g[:, None]
    out = out[:n_out]
    if len(out) < n_out:
        out = np.concatenate([out, np.zeros((n_out - len(out), out.shape[1]))])
    f_in = min(len(out), int(0.005 * sr))
    out[:f_in] *= np.linspace(0.0, 1.0, f_in)[:, None]
    f_out = int(0.4 * sr)                                # only ever over the ring after the hit (RING_MIN >= 1 s)
    out[-f_out:] *= np.linspace(1.0, 0.0, f_out)[:, None] ** 2
    return out


def film_grid(plan, seconds):
    per, bar = 60.0 / plan["bpm"], 240.0 / plan["bpm"]
    pre = plan["pre"]
    beats = [round(pre + k * per, 4) for k in range(-int(pre // per), int((plan["hit_film_s"] - pre) / per + 1e-6) + 1)]
    downs = [round(pre + k * bar, 4) for k in range(plan["bars_to_hit"] + 1)]
    return {"bpm": plan["bpm"], "offset_s": round(pre % bar, 4), "first_downbeat_s": pre, "beats": beats,
            "downbeats": downs, "hit_s": downs[-1], "splice_s": plan.get("splice_film_s"),
            "seconds": seconds}


def _write_wav(path, x, sr=SR):
    import numpy as np
    pcm = np.clip(x, -1.0, 1.0).astype(np.float32)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", str(pcm.shape[1]), "-i", "-",
                    "-c:a", "pcm_s16le", path], input=pcm.tobytes(), check=True)


def cut(track_id, seconds, out, cuts=None, hit=None, log=print):
    import numpy as np
    import score
    man = manifest()
    if track_id not in man["music"]:
        raise LibraryError("no track %r in the library (have: %s)" % (track_id, ", ".join(sorted(man["music"]))))
    t = man["music"][track_id]
    plan = plan_cut(t, seconds, cuts, hit)
    x = _decode(os.path.join(lib_dir(), t["file"]), SR, 2)
    y = render_cut(x, plan, seconds)
    lo = score.lufs(y.mean(axis=1))
    y *= 10 ** ((MUSIC_LUFS - lo) / 20.0) if lo > -100 else 1.0
    pk = float(np.max(np.abs(y)))
    if pk > 10 ** (-1 / 20.0):
        y *= 10 ** (-1 / 20.0) / pk
    _write_wav(out, y)
    grid = film_grid(plan, seconds)
    grid.update(track=track_id, plan=plan)
    base = os.path.splitext(out)[0]
    json.dump(grid, open(base + ".beats.json", "w"), indent=1)
    json.dump([_credit_music(t)], open(base + ".credits.json", "w"), indent=1)
    log("[soundlib] %s -> %s: %.2f BPM, first downbeat %.3f s, %s ending at %.2f s%s"
        % (t["title"], out, t["bpm"], plan["pre"], plan["kind"], plan["hit_film_s"],
           ", spliced at %.2f s (%d bars skipped)" % (plan["splice_film_s"], plan["jump_bars"])
           if plan.get("splice_film_s") is not None else ""))
    log("[soundlib] its grid: type_clock.py <film_dir> --bpm %s --offset %s; beats in %s"
        % (t["bpm"], round(plan["pre"] % (60.0 / t["bpm"]), 4), base + ".beats.json"))
    return grid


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
                    raise LibraryError("the library has no %s: run `python3 scripts/soundlib.py fetch --only sfx`"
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


def _credit_music(t):
    return {"what": "music", "title": t["title"], "author": t["author"], "source": t["original_url"],
            "fetched_from": t["source"], "licence": t["licence"], "licence_url": t["licence_url"]}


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
def _cuts_arg(v):
    if not v:
        return None
    if v.endswith(".json"):
        p = json.load(open(v, encoding="utf-8"))
        return [float(c) / float(p["fps"]) for c in p["cuts"]]
    return [float(s) for s in v.split(",") if s.strip()]


def main(argv):
    if not argv or argv[0] not in ("fetch", "list", "pick", "cut", "credits"):
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "fetch":
            _c.refuse_unknown(rest, valued=("only",), usage="usage: soundlib.py fetch [--only music|sfx]")
            fetch(_c.argflag(rest, "only", None))
            return 0
        if cmd == "list":
            man = manifest()
            for t in man["music"].values():
                print("%-22s %6.2f BPM  %5.0f s  %-6s  %4.1f onsets/s  %s — %s" % (
                    t["id"], t["bpm"], t["duration"], t["ending"]["kind"], t["onset_rate"], t["title"], t["author"]))
            print("%d SFX (%s), cue map: %s" % (len(man["sfx"]), ", ".join(sorted({s["pack"] for s in man["sfx"].values()})),
                                                ", ".join(sorted(catalog()["sfx_map"]))))
            return 0
        if cmd == "pick":
            _c.refuse_unknown(rest, valued=("seconds", "energy", "bpm"), usage="usage: soundlib.py pick --seconds S "
                              "[--energy low|mid|high] [--bpm B]")
            e = _c.argflag(rest, "energy", None)
            if e not in (None, "low", "mid", "high"):
                print("soundlib: --energy is low, mid or high", file=sys.stderr)
                return 2
            b = _c.argflag(rest, "bpm", None)
            for tid, why in pick(manifest(), float(_c.argflag(rest, "seconds", 30)), e, float(b) if b else None):
                print("%-22s %s" % (tid, why))
            return 0
        if cmd == "cut":
            _c.refuse_unknown(rest, valued=("seconds", "out", "cuts", "hit"), usage=_USAGE)
            pos = [a for a in rest if not a.startswith("--") and a not in
                   [_c.argflag(rest, v, None) for v in ("seconds", "out", "cuts", "hit")]]
            if len(pos) != 1 or not _c.argflag(rest, "seconds", None) or not _c.argflag(rest, "out", None):
                print("usage: soundlib.py cut <id> --seconds S --out audio/music.wav [--cuts T1,T2|_plan.json] [--hit T]",
                      file=sys.stderr)
                return 2
            h = _c.argflag(rest, "hit", None)
            cut(pos[0], float(_c.argflag(rest, "seconds")), _c.argflag(rest, "out"),
                _cuts_arg(_c.argflag(rest, "cuts", None)), float(h) if h else None)
            return 0
        _c.refuse_unknown(rest, valued=(), switches=("write",), usage="usage: soundlib.py credits <film_dir> [--write]")
        pos = [a for a in rest if not a.startswith("--")]
        if len(pos) != 1 or not os.path.isdir(pos[0]):
            print("usage: soundlib.py credits <film_dir> [--write]", file=sys.stderr)
            return 2
        print(credits(pos[0], "--write" in rest), end="")
        return 0
    except (LibraryError, ValueError) as e:
        print("soundlib: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
