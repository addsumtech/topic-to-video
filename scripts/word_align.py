#!/usr/bin/env python3
"""word_align — when each word of a clip is spoken, worked out on this machine from the clip and the words it says.

    python3 scripts/word_align.py clip.mp3 --text "the words it says" [--lang en] [--out clip.words.json]

WHY. The film is built on per-word times (timeline.json: captions, cuts ~0.1-0.2 s before the word). Only edge reports
its own; every other voice (VoxCPM2, MiniMax, OpenAI, macOS say) is timed here. Offline: neither the words nor the sound
leave the machine. Until 2026-12-26 a paid or `say` clip was timed by having the edge voice read the same words online,
so a "local" voice's script went to a third party and nothing could be timed without a network (issue #3).
HOW, in two steps.
1. FORCED ALIGNMENT. The words are known, so nothing is transcribed: faster-whisper's `small` model is given the clip and
   the words, and its cross-attention says where each one is. (Transcribing and matching the spelling, as VoxCPM2 clips
   were first timed, lost a German line outright and put one Chinese word 0.97 s out.)
2. THE PAUSES ARE MEASURED. The model is vague about where in a silence the next word begins, and a word cannot begin in
   a silence. Each pause of the recording is matched to the word it comes before (a word after punctuation first), and
   that word starts where the sound does.
MEASURED on 12 edge lines in 5 languages against edge's own times (after a pause: against the sound): median ~20 ms, 9 in
10 within ~0.1 s. The loosest are numbers written in digits, whose reading the model does not see (up to ~0.3 s).
Shortening a pause by 0.25 s moves the next word by 0.25 s and the words before it by 0.04 s at most.
REFUSES (exit 1 / ValueError): a silent clip, and one that does not say the words (a line long enough to tell).
Output = edge's own format, [{"w": <word>, "t": <start s>}]: a CJK character is a word, else what stands between spaces.
"""
import json
import os
import re
import subprocess
import sys
import unicodedata

import numpy as np

SR = 16000
WINDOW = 28.0           # s aligned at a time: the model takes at most 30
# Does the clip say the words? The median log-probability the model gives them, in lines of 20 tokens or more: the right
# words -1.1 or better in 11 languages (that is a line full of names; -0.4 without), another line of the same language
# -2.2 or worse. A shorter line is timed and not judged: said correctly, a one-word Chinese line gives -3.8 and a
# short one that opens on a rare place name -4.2. A clip cut off half-way can pass too. voice_asr_qa hears both.
SAYS_IT, ENOUGH = -1.6, 20
_CJK = "぀-ヿ㐀-鿿가-힯"
_UNSPACED = ("zh", "ja", "th", "lo", "my", "yue")
_MODELS = {}


def _pcm(path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    if p.returncode != 0:
        raise ValueError("cannot decode %s: %s" % (path, p.stderr.decode(errors="replace")[:200]))
    return np.frombuffer(p.stdout, np.float32)


def _n(s):
    return re.sub(r"[^\w]", "", s.lower())


def tokens(said):
    """[(word, where it starts in `said`, does punctuation a voice pauses at come before it)]."""
    out, last = [], 0
    for m in re.finditer(r"[%s]|[^\s%s]+" % (_CJK, _CJK), said):
        w = re.sub(r"^\W+", "", m.group(0))
        while w and not (_n(w[-1]) or unicodedata.category(w[-1])[0] == "M"):     # a vowel sign ends a Hindi word
            w = w[:-1]
        if not w:
            continue
        at = m.start() + m.group(0).index(w)
        out.append((w, at, bool(re.search(r"[^\w\s\-'’\"“”‘’]", said[last:at]))))
        last = at + len(w)
    return out


def pauses(x):
    """(where the sound begins, where it ends, [(start, end)] of each silence >= 0.08 s between), in seconds. Quiet =
    30 dB under the clip's own loud frames; a blip under 0.06 s inside a silence is part of it."""
    n = len(x) // 160
    if n < 10 or np.abs(x).max() < 1e-4:
        raise ValueError("the clip is silent or too short to time")
    db = 10 * np.log10((x[:n * 160].astype(np.float64).reshape(n, 160) ** 2).mean(1) + 1e-12)
    edge = np.flatnonzero(np.diff(np.concatenate([[0], db < np.percentile(db, 90) - 30, [0]])))
    quiet = []
    for a, b in zip(edge[::2], edge[1::2]):
        if quiet and a - quiet[-1][1] < 6:
            quiet[-1][1] = b
        else:
            quiet.append([a, b])
    lead = quiet[0][1] if quiet and quiet[0][0] == 0 else 0
    end = quiet[-1][0] if quiet and quiet[-1][1] == n else n
    return lead / 100., end / 100., [(a / 100., b / 100.) for a, b in quiet if a > 0 and b < n and b - a >= 8]


def _model(model_dir):
    if model_dir not in _MODELS:
        from faster_whisper import WhisperModel
        _MODELS[model_dir] = WhisperModel(model_dir, device="cpu", compute_type="int8", local_files_only=True,
                                          cpu_threads=max(2, (os.cpu_count() or 4) // 2))
    return _MODELS[model_dir]


def _force(x, said, language, model_dir):
    """([start of each letter of `said`, s], median log-probability or None with too few words to tell) from the model's cross-attention over `x` (<= 30 s,
    which may run on past the words)."""
    from faster_whisper.audio import pad_or_trim
    from faster_whisper.tokenizer import Tokenizer
    m = _model(model_dir)
    lang = (language or "").lower().split("-")[0]
    if m.hf_tokenizer.token_to_id("<|%s|>" % lang) is None:      # no code, or one this model has no token for
        lang = m.detect_language(audio=x)[0]
    tk = Tokenizer(m.hf_tokenizer, True, task="transcribe", language=lang)
    # as the model itself writes: a space before the first word only where words are spaced. (One before a Chinese line made
    # its first character the least likely of all, and short lines "not said".)
    ids = tk.encode(("" if lang in _UNSPACED else " ") + " ".join(said.split()))
    if len(ids) > 440:
        raise ValueError("%d tokens of text for %.0f s of sound: the clip does not say all of it" % (len(ids), len(x) / SR))
    frames = min(3000, len(x) // 160)
    # padded by a second, not to the model's 30: as accurate on the measured lines, and several times faster
    feats = pad_or_trim(m.feature_extractor(x), min(3000, (frames + 101) // 2 * 2))
    r = m.model.align(m.encode(feats), tk.sot_sequence, [ids], frames)[0]
    first, last = {}, {}
    for tok, fr in r.alignments:
        first.setdefault(int(tok), fr / 50.)
        last[int(tok)] = (fr + 1) / 50.
    out, k = [], 0
    for piece, piece_ids in zip(*tk.split_tokens_on_unicode(ids)):
        size, a, b = len(_n(piece)), first[k], last[k + len(piece_ids) - 1]
        out += [a + (b - a) * q / size for q in range(size)]
        k += len(piece_ids)
    if len(out) != len(_n(said)):
        raise ValueError("the model's pieces of %r do not spell it" % said[:40])
    return out, float(np.median(np.log(np.array(r.text_token_probs) + 1e-9))) if len(ids) >= ENOUGH else None


def _starts(x, said, toks, lead, end, language, model_dir):
    """The start of every letter of `said`, by forced alignment. A clip longer than the model takes is aligned a window
    at a time: a window's words are chosen to end well inside it, and its last phrase, the one that may not fit, opens
    the next."""
    at_char = [i for i, c in enumerate(said) if _n(c)]
    n, begin = len(at_char), {p: k for k, p in enumerate(at_char)}
    marked = [begin[p] for _w, p, mark in toks if mark]
    word = [begin[p] for _w, p, _m in toks]

    def cut(i, lim):                                      # the last good place to stop in (i, lim]
        return next((c[-1] for c in ([k for k in b if i < k <= lim] for b in (marked, word)) if c), lim)

    out, i, t = np.zeros(n), 0, max(0., lead - 0.1)
    while True:
        j = n if end - t <= WINDOW else cut(i, i + max(2, int((n - i) * 0.8 * WINDOW / (end - t))))
        got, logp = _force(x[int(t * SR):int((t + WINDOW + 1) * SR)], said[at_char[i]:at_char[j] if j < n else None],
                           language, model_dir)
        if logp is not None and logp < SAYS_IT:
            raise ValueError("the clip does not say %r (fit %.1f, the right words give %.1f or better)"
                             % (said[at_char[i]:][:40], logp, SAYS_IT))
        k = n if j == n else cut(i, j - 1)
        out[i:k] = t + np.array(got[:k - i])
        if k == n:
            return out
        i, t = k, max(t, t + got[k - i] - 0.15)


def settle(t, size, mark, lead, end, quiet):
    """The rough word starts `t` (each word's length in `size`; `mark`: punctuation before it) put right by the measured
    silences: each is given to the word it comes before, that word starts where the sound does, and the words between two
    silences stay between them."""
    n, t = len(t), np.maximum.accumulate(np.clip(np.asarray(t, float), lead, end))
    nxt = np.append(t[1:], end)
    # best[k][i]: the cheapest way to place the first k silences before words <= i. A silence costs its distance from the
    # word's rough start; after punctuation it is free anywhere in the word's stretch (the model starts a word early
    # after a number: "In 1969, two" had `two` 0.6 s before its sound). One that belongs to no word is the closure inside
    # one (the g|z of Flugzeug, 0.11 s): cheap when that short, dear from 0.2 s.
    best, back = np.zeros((len(quiet) + 1, n)), np.zeros((len(quiet) + 1, n), int)
    for k, (a, b) in enumerate(quiet, 1):
        for i in range(n):
            ways = [(best[k - 1, i] + min(1., 8 * (b - a) - 0.6), -1)]
            if i:
                off = max(0., a - 0.05 - (nxt[i] if mark[i] else t[i]), t[i] - b - 0.05) + 0.02 * abs(t[i] - b)
                ways += [(best[k, i - 1], -2), (best[k - 1, i - 1] + off + (0 if mark[i] else 0.12), i)]
            best[k, i], back[k, i] = min(ways)
    placed, i = [], n - 1
    for k in range(len(quiet), 0, -1):
        while back[k, i] == -2:
            i -= 1
        if back[k, i] >= 0:
            placed.insert(0, (i,) + quiet[k - 1])
            i -= 1
    cum = np.concatenate([[0], np.cumsum(size)])
    for (i0, t0), (i1, t1) in zip([(0, lead)] + [(i, b) for i, _a, b in placed], [(i, a) for i, a, _b in placed] + [(n, end)]):
        # a word the model put across a silence takes a place by its length between those it put inside
        keep = [j for j in range(i0 + 1, i1) if t0 + 0.03 < t[j] < t1 - 0.03]
        t[i0:i1] = np.interp(cum[i0:i1], [cum[j] for j in [i0] + keep + [i1]], [t0] + [t[j] for j in keep] + [t1])
    return np.maximum.accumulate(t)


def align(said, target, language, model_dir):
    """[{w, t}] for the words of `said` (the text the voice was given) in the clip `target`. ValueError when the clip is
    silent or does not say them."""
    x, toks = _pcm(target), tokens(said)
    if not toks:
        raise ValueError("no words to time in %r" % said[:40])
    lead, end, quiet = pauses(x)
    letters = _starts(x, said, toks, lead, end, language, model_dir)
    size = [len(_n(w)) for w, _p, _m in toks]
    rough = letters[np.concatenate([[0], np.cumsum(size)[:-1]]).astype(int)]
    t = settle(rough, size, [m for _w, _p, m in toks], lead, end, quiet)
    return [{"w": w, "t": round(float(s), 3)} for (w, _p, _m), s in zip(toks, t)]


def main(argv):
    import argparse
    import tts
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("clip")
    ap.add_argument("--text", required=True, help="the words the clip says")
    ap.add_argument("--lang", default="auto")
    ap.add_argument("--out", help="default: <clip>.words.json")
    a = ap.parse_args(argv)
    out = a.out or os.path.splitext(a.clip)[0] + ".words.json"
    mdir, why = tts.aligner_status()
    try:
        if why:
            raise ValueError(why)
        lang = tts._detect_language([{"narration": a.text}]) if a.lang == "auto" else a.lang
        words = align(a.text, a.clip, lang, mdir)
    except ValueError as e:
        print("word_align: %s: %s" % (a.clip, e), file=sys.stderr)
        return 1
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(words, fh, ensure_ascii=False)
    print("[word_align] %d word(s) -> %s" % (len(words), out))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main(sys.argv[1:]))
