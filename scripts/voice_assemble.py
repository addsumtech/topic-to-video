#!/usr/bin/env python3
"""voice_assemble — the film's voice track and its clock, from the voiced lines.

    python3 scripts/voice_assemble.py <film_dir> [--gap 0.35] [--seam 0.7] [--end 2.0] [--cap 0.28] [--fps 30]

Reads `script.json` (sequences → lines) and `voice/<id>.mp3` + `voice/<id>.words.json` (what `say.py` writes), and
writes `audio/voice.wav` and `timeline.json` ({fps, duration, lines: [{id, text, start, end, words}], seams, holds}).
Each clip: leading/trailing silence trimmed, pauses inside a line capped at `--cap` s (its word times shifted with
them), `--gap` s between lines inside a sequence, `--seam` s at each sequence seam, `--end` s held after the last
line. A line with `"pause": S` in script.json is followed by S seconds of silence instead (its seam included): the
breath before a payoff, or after a line the viewer must feel; the picture holds there. An explainer that asks the viewer to read a diagram per line wants more room (the earth-interior film used
0.45 / 1.0 / 2.5); a brisk promo less. `--fps` is the whole film's frame rate, kept when the voice is timed again: 60 for a
film of hard outlines that run and ride (references/toon.md), 24 or 30 for the rest.

WHY. Every narrated film wrote its own copy of this (claude_intro_zh, apollo_1202, earth_interior), and the English
copy split the script on spaces, so a Chinese film had to rewrite it (2026-12-10). Words: say.py reports them in the
WRITTEN words — except where `lexicon.json` respelled a word for the voice ("Claude dot MD"), whose spoken tokens are
folded back into the written word so captions show what the script says, in a Chinese line as in an English one. A
Chinese line (no spaces) takes say.py's words as they are, after checking they spell the line (a lexicon word as
written or as its reading). A clip whose words do not add up stops with the line's id:
the clock is never guessed.

ONE NARRATOR. A voice model says each line on its own, and a short one can come out as somebody else: in an 11-minute film
"Go on, pick a winner." was 7 semitones above the rest and 8 dB louder, another line 8 dB softer, and the user heard it as "strange"
(2026-12-31). Every line is brought to within LEVEL dB of the film's median, and a line more than REGISTER semitones off its median pitch is
named to be voiced again (the other 78 of 80 lines lay within 2.7). Printed, not a stop: a line may be meant to stand out.

Exit 0 written · 2 usage error, a missing clip, or words that do not match their line.
"""
import json
import os
import re
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import voice_cast  # noqa: E402

SR = 48000
WIN = int(0.01 * SR)
LEVEL = 1.0         # dB a line may lie off the film's median loudness
REGISTER = 3.0      # semitones a line's median pitch may lie off the film's
_USAGE = "usage: voice_assemble.py <film_dir> [--gap S] [--seam S] [--end S] [--cap S] [--fps N]"


class AssembleError(Exception):
    pass


def load(path):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).copy()


def edit(x, cap, thr=0.006):
    """Trim the edges and cap inner pauses at `cap` s. Returns (audio, f(t_original) -> t_new)."""
    idx = np.where(np.abs(x) > thr)[0]
    if not len(idx):
        raise AssembleError("a silent clip")
    a, b = max(0, idx[0] - int(0.03 * SR)), min(len(x), idx[-1] + int(0.08 * SR))
    n = (b - a) // WIN
    loud = np.array([np.max(np.abs(x[a + i * WIN:a + (i + 1) * WIN])) > thr for i in range(n)])
    cuts, keep, i = [], np.ones(b - a, bool), 0
    while i < n:
        if loud[i]:
            i += 1
            continue
        j = i
        while j < n and not loud[j]:
            j += 1
        if (j - i) * WIN > cap * SR:
            s0, s1 = i * WIN + int(cap * SR / 2), j * WIN - int(cap * SR / 2)   # keep cap/2 each side of the pause
            keep[s0:s1] = False
            cuts.append(((a + s0) / SR, (s1 - s0) / SR))
        i = j

    def remap(t):
        return max(0.0, t - a / SR - sum(r for s, r in cuts if s < t))
    return x[a:b][keep], remap


def one_voice(clips):
    """[(id, gain dB, semitones off the film's pitch or None)] of {id: samples}: what makes the lines one narrator"""
    lv = {k: voice_cast.loudness(x, SR) for k, x in clips.items()}
    f0 = {k: voice_cast.pitch_of(x[::3], sr=SR // 3) for k, x in clips.items()}
    m = float(np.median(list(lv.values())))
    known = [f for f in f0.values() if f]
    mid = float(np.median(known)) if len(known) > 4 else None             # too few lines: no register to speak of
    return [(k, float(np.clip(m - lv[k], -15, 15) - np.clip(m - lv[k], -LEVEL, LEVEL)),
             12 * float(np.log2(f0[k] / mid)) if f0[k] and mid else None) for k in clips]


def _norm(w):
    return re.sub(r"[^\w]", "", w.lower())


def _atoms(text, lex):
    """[(written, forms it may be spoken as)] for one line: each lexicon word ONE atom (spoken as written, or as its
    reading), every other character its own; punctuation and spaces, which no voice speaks, dropped."""
    rx = _c.lexicon_words(k for k in lex if _norm(k) and _norm(lex[k]))
    out, i = [], 0
    while i < len(text):
        m = rx.match(text, i)
        if m:
            k = m.group(0)
            out.append((k, (_norm(k), _norm(lex[k]))))
            i += len(k)
            continue
        if _norm(text[i]):
            out.append((text[i], (_norm(text[i]),)))
        i += 1
    return out


def _unspaced_words(lid, text, spoken, lex):
    """An unspaced line's [(word, start)]: the voice's tokens as they are, except where they spell a lexicon READING
    ("node modules" for node_modules, 崇庆 for 重庆): those tokens, with any neighbour a token shares with them, become
    the written word at the first one's time. The voice layer folds back a reading returned as one token; one split
    over several, or merged into a neighbour, came here as the reading and stopped the film (2026-12)."""
    toks = [_norm(w["w"]) for w in spoken]
    said, spans, p = "".join(toks), [], 0
    for written, forms in _atoms(text, lex):
        f = next((f for f in forms if said.startswith(f, p)), None)
        if f is None:
            break
        spans.append((p, p + len(f), written, f != forms[0]))
        p += len(f)
    else:
        if p == len(said):
            bounds, out, start, first, end = {b for _a, b, _w, _r in spans} | {0}, [], 0, 0, 0
            for k, t in enumerate(toks):
                end += len(t)
                if end not in bounds:          # this token ends inside a lexicon word: the next one shares it
                    continue
                inside = [sp for sp in spans if start <= sp[0] and sp[1] <= end]
                if any(sp[3] for sp in inside):
                    out.append(("".join(sp[2] for sp in inside), spoken[first]["t"]))
                else:
                    out += [(w["w"], w["t"]) for w in spoken[first:k + 1]]
                start, first = end, k + 1
            return out
    raise AssembleError("%s: the voice's words spell %r, not the line" % (lid, "".join(w["w"] for w in spoken)))


def written_words(line, spoken, lex):
    """[(written word, its spoken start)] for one line; raises AssembleError when they do not line up."""
    text, lid = line["text"], line["id"]
    # a Chinese (or other unspaced) line, even with a spaced Latin word in it ("不用 X 射线"): say.py's words as given,
    # with any lexicon reading among them folded back into its written word
    if " " not in text.strip() or re.search(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text):
        return _unspaced_words(lid, text, spoken, lex)
    # a sign standing alone ("—", "&", "50 %") is no word to either side: it takes the time of the word after it. A
    # lexicon entry of several words ("Claude Code") is matched as the run of words it is.
    spoken = [w for w in spoken if _norm(w["w"])]
    runs = sorted(([_norm(x) for x in w.split()], _norm(w), _norm(r)) for w, r in lex.items()
                  if len(w.split()) > 1 and _norm(w) and _norm(r))[::-1]
    out, k, words, i = [], 0, text.split(), 0
    while i < len(words):
        w = words[i]
        core = w.strip(".,:;?!\"'")
        if not _norm(w):
            out.append((core or w, None))
            i += 1
            continue
        run = next((r for r in runs if [_norm(x) for x in words[i:i + len(r[0])]] == r[0]), None)
        if run:
            got, first = "", k
            while got not in run[1:]:
                if k >= len(spoken) or not any(f.startswith(got + _norm(spoken[k]["w"])) for f in run[1:]):
                    raise AssembleError("%s: %r is not spoken as written or as the lexicon has it" % (
                        lid, " ".join(words[i:i + len(run[0])])))
                got += _norm(spoken[k]["w"])
                k += 1
            n = len(run[0])
            out += [(words[i + j].strip(".,:;?!\"'"), spoken[first + j * (k - first) // n]["t"]) for j in range(n)]
            i += n
            continue
        i += 1
        if k >= len(spoken):
            raise AssembleError("%s: the voice ran out of words at %r" % (lid, w))
        t0 = spoken[k]["t"]
        if core in lex and _norm(spoken[k]["w"]) != _norm(core):   # (say.py may have folded it back already)
                                                       # consume spoken tokens until they spell the lexicon's reading
            want, got = _norm(lex[core]), ""
            while got != want:
                if k >= len(spoken) or not want.startswith(got + _norm(spoken[k]["w"])):
                    raise AssembleError("%s: %r is not spoken as the lexicon's %r" % (lid, core, lex[core]))
                got += _norm(spoken[k]["w"])
                k += 1
        else:
            if _norm(spoken[k]["w"]) != _norm(core):
                raise AssembleError("%s: the script says %r, the voice %r" % (lid, core, spoken[k]["w"]))
            k += 1
        out.append((core, t0))
    if k != len(spoken):
        raise AssembleError("%s: %d spoken words left over" % (lid, len(spoken) - k))
    if not spoken:
        raise AssembleError("%s: the voice said no word of it" % lid)
    after = spoken[-1]["t"]
    for j in range(len(out) - 1, -1, -1):
        after = out[j][1] if out[j][1] is not None else after
        out[j] = (out[j][0], after)
    return out


def rate(film_dir, fps=None):
    """The film's frame rate: the one asked for, else the one its clock already runs at, else 30. A cut plan film_plan wrote
    at another rate is taken away (film_frames writes it again): every tool reads the rate from the plan first."""
    old = 30
    p, plan = (os.path.join(film_dir, n) for n in ("timeline.json", "_plan.json"))
    if os.path.isfile(p):
        old = json.load(open(p, encoding="utf-8")).get("fps") or 30
    if fps is None:
        return old
    if fps not in (24, 25, 30, 50, 60):
        raise AssembleError("--fps %g: a film runs at 24, 25, 30, 50 or 60" % fps)
    if os.path.isfile(plan):
        q = json.load(open(plan, encoding="utf-8"))
        if q.get("by") == "film_plan" and q.get("fps") != fps:
            os.remove(plan)
    return int(fps)


def assemble(film_dir, gap=0.35, seam=0.7, end=2.0, cap=0.28, fps=None):
    s = json.load(open(os.path.join(film_dir, "script.json"), encoding="utf-8"))
    lp = os.path.join(film_dir, "lexicon.json")
    lex = json.load(open(lp, encoding="utf-8")) if os.path.isfile(lp) else {}
    if not (isinstance(s, dict) and s.get("sequences")):
        raise AssembleError("no `sequences`: %s" % _c.SCRIPT_SHAPE)
    pieces, lines, seams, t = [], [], [], 0.0
    held = None                                     # the previous line's own `pause`, which replaces gap and seam
    for qi, q in enumerate(s["sequences"]):
        if qi:
            t += 0 if held is not None else seam - gap
            seams.append(round(t, 3))
        for line in q["lines"]:
            clip = os.path.join(film_dir, "voice", "%s.mp3" % line["id"])
            if not os.path.isfile(clip):
                raise AssembleError("%s: no clip at %s (voice it with say.py --lines <film_dir>/script.json)" % (line["id"], clip))
            x, remap = edit(load(clip), cap)
            spoken = json.load(open(clip[:-4] + ".words.json", encoding="utf-8"))
            words = [{"w": w, "t": round(t + remap(t0), 3)} for w, t0 in written_words(line, spoken, lex)]
            stop = t + len(x) / SR
            lines.append({"id": line["id"], "text": line["text"], "start": round(t, 3), "end": round(stop, 3),
                          "words": words})
            pieces.append((t, x))
            held = line.get("pause")
            if held is not None and not 0 <= float(held) <= 10:
                raise AssembleError("%s: pause %r is not a silence of 0-10 s" % (line["id"], held))
            t = stop + (gap if held is None else float(held))
    dur = round(stop + end, 3)
    out = np.zeros(int(dur * SR) + SR, np.float32)
    for (t0, x), (lid, gain, off) in zip(pieces, one_voice({ln["id"]: x for ln, (_, x) in zip(lines, pieces)})):
        if off is not None and abs(off) > REGISTER:
            print("LISTEN  %s: its voice lies %.1f semitones %s the rest of the film, as if somebody else said it. Voice it again "
                  "(say.py --lines <film_dir>/script.json --only %s)" % (lid, abs(off), "above" if off > 0 else "below", lid))
        i = int(round(t0 * SR))
        out[i:i + len(x)] += x * 10 ** (gain / 20)
    out = out[:int(dur * SR)]
    peak = float(np.max(np.abs(out)))
    if peak > 0.95:
        out *= 0.95 / peak
    os.makedirs(os.path.join(film_dir, "audio"), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    os.path.join(film_dir, "audio", "voice.wav")], input=out.tobytes(), check=True)
    tl = {"fps": rate(film_dir, fps), "duration": dur, "lines": lines, "seams": seams,
          "holds": [{"after": lines[-1]["id"], "start": lines[-1]["end"], "end": dur}]}
    with open(os.path.join(film_dir, "timeline.json"), "w", encoding="utf-8") as f:
        json.dump(tl, f, indent=1, ensure_ascii=False)
    import made_from
    made_from.note(film_dir, "timeline.json", {os.path.join("voice", ln["id"] + ext): made_from.stamp(
        os.path.join(film_dir, "voice", ln["id"] + ext)) for ln in lines for ext in (".mp3", ".words.json")},
        lines=made_from.script_lines(film_dir))
    return tl


def main(argv):
    _c.refuse_unknown(argv, valued=("gap", "seam", "end", "cap", "fps"), usage=_USAGE)
    vals = {k: _c.argflag(argv, k, None) for k in ("gap", "seam", "end", "cap", "fps")}
    pos = [a for a in argv if not a.startswith("--") and a not in vals.values()]
    if len(pos) != 1 or not os.path.isfile(os.path.join(pos[0], "script.json")):
        print(_USAGE, file=sys.stderr)
        return 2
    kw = {k: float(v) for k, v in vals.items() if v is not None}
    try:
        tl = assemble(pos[0], **kw)
    except AssembleError as e:
        print("voice_assemble: %s" % e, file=sys.stderr)
        return 2
    d = tl["duration"]
    print("[voice_assemble] audio/voice.wav %.2f s (%d:%04.1f), %d lines, seams %s"
          % (d, d // 60, d % 60, len(tl["lines"]), tl["seams"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
