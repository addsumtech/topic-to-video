#!/usr/bin/env python3
"""voice_cast — a designed voice is drawn, measured, and kept only when it is the person described.

    python3 scripts/voice_cast.py <clip> [--want "A young man, lively and curious"]       # what a clip measures

WHY (2026-12-24). VoxCPM2 makes another speaker from the same description at every seed, and the skill took the first
one: "A young man, lively and curious" came out at 113, 159, 196, 211, 157 and 128 Hz over six seeds, two of them a
man's voice. A user was offered "a curious woman" and "a young man" and said neither sounded like its description.
Nothing had measured them. Two things are measured now, the clip AND a line cloned from it, because the lines wander off
the clip (a woman's clip at 201 Hz gave lines at 176).
WHAT IT CANNOT SAY: only the pitch is judged (it agreed with Praat within half a semitone on 28 clips), and in a film each
line's loudness beside the lines before it. Age, warmth and humour are the listener's: describe a voice to the user by what was asked for, and let them hear it.
"""
import argparse
import os
import re
import subprocess
import sys

import numpy as np

TRIES = 8
# A LINE STAYS THE SAME PERSON. Cloned from one clip under one seed, nineteen lines of a film still ran from 172 to 281 Hz
# (spread 2.3 semitones, two neighbours 8 apart); in the thirteen films their viewer accepted the spread is 0.7-1.6.
# A SHORT LINE STRAYS MOST, and by more than pitch: "Go on, pick a winner." came out 2.7 semitones up AND 8 dB louder, a
# shout in a quiet story ("the voice sounds strange", 2026-12-31; ten more takes of it ran from 81 to 137 Hz and over
# 9 dB). So a take is judged on both, and a short line, which costs a second or two, is spoken more often.
LINE_SEMITONES, LINE_DB, LINE_TRIES, SHORT_LINE, SHORT_TRIES = 2.5, 5.0, 4, 60, 10
# median pitch in Hz, (lowest, highest). Measured on finished films: men 83-119, women 167-258. The rejected pair stood
# at 150 ("young man") and 178 ("bright" woman).
BANDS = {("man", ""): (80, 145), ("man", "low"): (70, 115), ("man", "high"): (100, 145),
         ("woman", ""): (165, 260), ("woman", "low"): (150, 200), ("woman", "high"): (190, 290)}
_WHO = {"woman": r"\b(wom[ae]n|females?|lady|ladies|she|her)\b|女", "man": r"\b(m[ae]n|males?|guys?|gentlem[ae]n|he|his)\b|男"}
_CHILD = r"\b(child|children|kids?|boys?|girls?|teen\w*)\b|童|孩"
_HOW = {"low": r"\b(deep|low|bass|baritone|husky|gravelly)\b|低沉|浑厚", "high": r"\b(bright|light|high|young|youthful|sweet)\b|明亮|年轻|清亮|甜"}


def asked(description):
    """(who, lowest, highest) the description asks for, or None when it names no man or woman (nothing to hold it to)."""
    d = (description or "").lower()
    who = [w for w, pat in _WHO.items() if re.search(pat, d)]
    if len(who) != 1 or re.search(_CHILD, d):
        return None
    how = [h for h, pat in _HOW.items() if re.search(pat, d)] if not re.search(r"\b(medium|mid)\b|中音", d) else []
    return (who[0],) + BANDS[(who[0], how[0] if len(how) == 1 else "")]


def _read(path, sr=16000):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<i2").astype(float) / 32768


def loudness(x, sr=16000):
    """dB of the parts of a clip where the voice sounds; None for a silent one"""
    n = int(.02 * sr)
    if len(x) < n:
        return None
    e = np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1))
    e = e[e > .12 * np.percentile(e, 95)]
    return float(10 * np.log10((e ** 2).mean())) if len(e) and e.max() > 1e-4 else None


def pitch(path, lo=65, hi=400):
    """Median pitch of a file's voiced parts, in Hz; None when nothing in it is voiced."""
    return pitch_of(_read(path), lo, hi)


def pitch_of(x, lo=65, hi=400, sr=16000):
    """the same of samples at `sr`"""
    n, hop = int(.05 * sr), int(.01 * sr)
    if len(x) < n:
        return None
    fr = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    fr = fr - fr.mean(1, keepdims=True)
    loud = np.sqrt((fr ** 2).mean(1))
    if loud.max() < 1e-4:
        return None
    said = loud[loud > .05 * loud.max()]                        # the silence round a short line must not lower the bar for its voice
    fr, w = fr[loud > .2 * np.percentile(said, 95)], np.hanning(n)
    ac = np.fft.irfft(np.abs(np.fft.rfft(fr * w, 2 * n)) ** 2, 2 * n)[:, :n]
    win = np.fft.irfft(np.abs(np.fft.rfft(w, 2 * n)) ** 2, 2 * n)[:n]
    ac = ac / np.maximum(ac[:, :1], 1e-12) / (win / win[0] + 1e-9)
    a, b = int(sr / hi), int(sr / lo)
    seg = ac[:, a:b] - .02 * np.log2(np.arange(a, b) / a)       # a near tie goes to the shorter period: no octave drops
    k = seg.argmax(1)
    k = k[seg[np.arange(len(k)), k] > .5]
    return float(np.median(sr / (k + a))) if len(k) else None


def verdict(hz, want, slack=1.0):
    """True / False: the pitch is inside what was asked for (`slack` widens both ends by that factor)."""
    return hz is not None and want[1] / slack <= hz <= want[2] * slack


def say_pitch(hz):
    if hz is None:
        return "no voiced sound"
    return "%.0f Hz, %s" % (hz, "a man's range" if hz < 150 else "between a man's range and a woman's" if hz < 165 else "a woman's range")


def cast(design, said, line, out, generate, seed, tries=TRIES, log=print):
    """Draw the described voice into `out`: seed after seed until the clip and a line cloned from it are both in the asked
    range. `generate(text, path, seed=…, instruct=… | ref_audio=…)`. None fits: the nearest is kept and True is not
    returned. A description that names no man or woman is drawn once and not judged (None)."""
    want = asked(design)
    if not want:
        generate(said, out, instruct=design, seed=seed)
        log("[voice] %s; the description names no man or woman, so nothing was held to it" % say_pitch(pitch(out)))
        return None
    base, best = os.path.splitext(out)[0], None
    take, probe = base + ".take.wav", base + ".line.wav"
    try:
        for i in range(tries):
            generate(said, take, instruct=design, seed=seed + i)
            hz, spoken = pitch(take), None
            if verdict(hz, want):
                generate(line, probe, ref_audio=take, seed=seed)
                spoken = pitch(probe)
            fits = verdict(spoken, want, 1.06)                          # a semitone of room for one short line
            log("[voice] draw %d: %s%s: %s" % (i + 1, say_pitch(hz), "" if spoken is None else ", a line from it at %.0f Hz" % spoken,
                                               "kept" if fits else "not the voice described"))
            heard = spoken or hz
            miss = 99 if heard is None else abs(np.log2(heard / (want[1] * want[2]) ** .5))
            if fits or best is None or miss < best:
                best = miss
                os.replace(take, out)
            if fits:
                return True
        log("[voice] NOT AS DESCRIBED: %d draws of \"%s\" and none is a %s's voice at %d-%d Hz; the nearest was kept. Do not offer it "
            "under that description: reword it (short: who, then two or three words of manner) or take another voice."
            % (tries, design, want[0], want[1], want[2]))
        return False
    finally:
        for p in (take, probe):
            if os.path.exists(p):
                os.remove(p)


_LEVELS = {}


def _level_of_the_others(out):
    """the median loudness of the lines voiced before this one, beside it; None under four. (Not the clip's own: a user's
    recording may be far quieter than what the model makes of it.)"""
    d, ext, got = os.path.dirname(out) or ".", os.path.splitext(out)[1], []
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        if f.endswith(ext) and ".take" not in f and os.path.abspath(p) != os.path.abspath(out):
            k = (p, os.path.getmtime(p))
            if k not in _LEVELS:
                _LEVELS[k] = loudness(_read(p))
            got.append(_LEVELS[k])
        if len(got) == 12:
            break
    got = [g for g in got if g is not None]
    return float(np.median(got)) if len(got) > 3 else None


def steady(text, out, ref, generate, seed):
    """Speak one line from the film's clip; when it comes out further than LINE_SEMITONES from that clip's pitch or LINE_DB
    from the loudness of the film's other lines, speak it again (the next seeds) and keep the nearest. Nothing to compare: it
    is taken as it is."""
    generate(text, out, ref_audio=ref, seed=seed)
    home, level = pitch(ref), _level_of_the_others(out)

    def off(path):
        x = _read(path)
        hz, db = pitch_of(x), loudness(x)
        return (12 * np.log2(hz / home), 0 if level is None or db is None else db - level) if hz and home else None

    def far(d):
        return max(abs(d[0]) / LINE_SEMITONES, abs(d[1]) / LINE_DB)
    best = off(out)
    if best is None:
        return
    base, ext = os.path.splitext(out)
    take, tries = base + ".take" + ext, SHORT_TRIES if len(text) < SHORT_LINE else LINE_TRIES
    try:
        for i in range(1, tries):
            if far(best) <= 1:
                return
            generate(text, take, ref_audio=ref, seed=seed + i)
            d = off(take)
            if d and far(d) < far(best):
                best = d
                os.replace(take, out)
        if far(best) > 1:
            print("[voice] %s: %+.1f semitones and %+.0f dB from the film's voice after %d takes (the nearest kept): "
                  "listen to it" % (os.path.basename(out), best[0], best[1], tries))
    finally:
        if os.path.exists(take):
            os.remove(take)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("clip", nargs="+")
    ap.add_argument("--want", help="the description it was asked for")
    a = ap.parse_args(argv)
    want, bad = asked(a.want) if a.want else None, 0
    for c in a.clip:
        hz = pitch(c)
        ok = want and verdict(hz, want)
        bad += bool(want) and not ok
        print("[voice] %s: %s%s" % (os.path.basename(c), say_pitch(hz), "" if not want else ", as described" if ok else ", NOT as described (%d-%d Hz)" % want[1:]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
