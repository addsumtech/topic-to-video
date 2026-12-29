#!/usr/bin/env python3
"""say — voice ONE line (or a file of lines) with the skill's voice layer, for a film with no storyboard.

    python3 scripts/say.py --lines <film_dir>/script.json --out-dir <film_dir>/voice [--voice …] [--speed 1.08]
    python3 scripts/say.py --lines <film_dir>/script.json --out-dir <film_dir>/voice --only l03,l07    # the lines that changed
    python3 scripts/say.py "一句台词" --out voice/l01.mp3 [--voice edge:zh-CN-XiaoxiaoNeural] [--speed …] [--lexicon …]
    python3 scripts/say.py --lines script.txt --out-dir voice/ [--voice …] [--speed …] [--lexicon …]

The voice layer (scripts/tts.py `speak`): the engines (VoxCPM2, local and offline, the default when installed; edge
neural, free; `minimax:` and `openai:` with the user's key; macOS `say`), the pronunciation lexicon ({written: spoken}, applied for the voice only and mapped back, so the
caption keeps the written word), Chinese-voice initialisms spelled out ("AI" as A-I), and, for edge, per-word
timings in <clip>.words.json under the WRITTEN words — the timeline captions and cuts are built from. Edge reports them;
every other voice's are worked out from its clip on this machine (scripts/word_align.py), nothing sent online. A transient
edge failure is retried; any other failure stops with its reason (never a silent fallback to a different voice).

THE VOICE is `tts.film_voice`, the one resolver `script_audition` plays: `--voice`, else the script's own `voice`, else
the default for the script's language (zh: edge Xiaoxiao). say.py had its own default (Yunyang), so a film followed
from the toolbox was voiced in a different voice from the one the user approved (2026-12).
--lines script.json voices each line of the director's script as voice/<line id>.mp3 — the clip voice_assemble reads —
with the script's voice, language and lexicon (`lexicon.json` beside it), read as the audition reads them. One line said
into a film's folder (--out <film_dir>/voice/l03.mp3) is said in that film's voice and lexicon too. A plain
text file voices one clip per non-empty line: l01.mp3, l02.mp3, … (two runs named clips l01 for ids L01; that only
held on a case-insensitive disk).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def voice_one(text, dest, voice, meta):
    import tts
    prov, name = tts._provider(voice)
    os.makedirs(os.path.dirname(os.path.abspath(dest)) or ".", exist_ok=True)
    if prov != "edge" and tts.aligner_status()[1]:                 # before the voice is made (and paid for)
        raise SystemExit("say: " + tts.aligner_status()[1])
    tts.speak_retrying(text, dest, meta, prov, name)
    if not os.path.exists(tts.words_path(dest)):
        # the timeline is built from per-word timings and only edge reports its own; no timings is an error here,
        # never a guess
        try:
            tts.align_words(text, dest, meta, prov, name)
        except RuntimeError as e:
            raise SystemExit("say: %s: %s" % (dest, e))
    return dest


def film_voice(voice, texts, language=None):
    """("provider:name", language) for these lines: tts.film_voice, the audition's resolver, never a default of our own."""
    import tts
    prov, name, lang, _note = tts.film_voice({"voice": voice or "auto", "language": language or "auto"},
                                             [{"narration": t} for t in texts])
    return "%s:%s" % (prov, name), lang


def one_voxcpm_voice(voice, meta, film_dir, texts):
    """(voice to speak with, voice to record) for a VoxCPM2 voice: the film's one voice clip (tts.voxcpm_voice)."""
    import tts
    try:
        rec, name = tts.voxcpm_voice(voice.split(":", 1)[1], meta, film_dir, texts)
    except ValueError as e:
        raise SystemExit("say: %s" % e)
    return "voxcpm:" + name, "voxcpm:" + rec


def script_lines(path):
    """[(line id, text)] and the script's meta (voice, language, lexicon) from a director script.json, read by the
    audition's own reader so the film is voiced as it was auditioned."""
    import script_audition
    if os.path.basename(path) != "script.json":
        raise SystemExit("say: --lines takes the film's script.json or a text file, not %s" % path)
    meta, slides = script_audition.load(os.path.dirname(os.path.abspath(path)))
    if not all(s.get("id") for s in slides):
        raise SystemExit("say: %s: storyboard.json beside it was read instead of script.json" % path)
    return [(s["id"], s["narration"]) for s in slides], meta


def film_of(out):
    """The film folder a clip is written into (the one holding a script.json, up to one folder above the clip), or None."""
    here = os.path.dirname(os.path.abspath(out))
    return next((d for d in (here, os.path.dirname(here)) if os.path.isfile(os.path.join(d, "script.json"))), None)


def main(argv):
    ap = argparse.ArgumentParser(description="voice one line or a file of lines with the skill's TTS layer")
    ap.add_argument("text", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--lines", help="a text file: one clip per non-empty line")
    ap.add_argument("--out-dir")
    ap.add_argument("--only", help="with --lines: just these line ids, comma-separated")
    ap.add_argument("--voice", help="voxcpm[:design=…|:ref=…] | edge:<id> | minimax:<id> | openai:<id> | say:<name> "
                                    "(default: the script's voice, "
                                    "else tts.film_voice's for its language, the voice the audition plays)")
    ap.add_argument("--speed", type=float, default=1.0, help="1.0 natural; edge handles about 0.7-1.3")
    ap.add_argument("--lexicon", help="JSON file {written: spoken}")
    a = ap.parse_args(argv)
    meta = {"tts_speed": a.speed}
    if a.lexicon:
        meta["tts_lexicon"] = json.load(open(a.lexicon, encoding="utf-8"))
    if a.lines:
        if not a.out_dir:
            ap.error("--lines needs --out-dir")
        smeta = {}
        if a.lines.endswith(".json"):
            items, smeta = script_lines(a.lines)
            if "tts_lexicon" in smeta and "tts_lexicon" not in meta:
                meta["tts_lexicon"] = smeta["tts_lexicon"]
        else:
            lines = [l.strip() for l in open(a.lines, encoding="utf-8") if l.strip()]
            items = [("l%02d" % i, line) for i, line in enumerate(lines, 1)]
        every = [t for _i, t in items]                   # the voice and language are the whole film's, whatever is said now
        if a.only:
            ids = [x.strip() for x in a.only.split(",") if x.strip()]
            lost = [i for i in ids if i not in {k for k, _t in items}]
            if lost:
                raise SystemExit("say: no line %s in %s" % (", ".join(lost), a.lines))
            items = [(i, t) for i, t in items if i in ids]
        voice, meta["language"] = film_voice(a.voice or smeta.get("voice"), every, smeta.get("language"))
        if voice.startswith("voxcpm:"):
            script = a.lines.endswith(".json")
            film_dir = os.path.dirname(os.path.abspath(a.lines)) if script else os.path.abspath(a.out_dir)
            voice, rec = one_voxcpm_voice(voice, meta, film_dir, every)
            if script and not a.voice:                 # the script's own voice, recorded so a re-voiced line matches
                import script_audition
                script_audition.record_voice(film_dir, rec)
            else:
                print("[say] VoxCPM2 voice: --voice %s voices another line in it" % voice)
        for lid, line in items:
            print("[say] %s" % voice_one(line, os.path.join(a.out_dir, "%s.mp3" % lid), voice, meta))
        return 0
    if not a.text or not a.out:
        ap.error("give a line and --out, or --lines with --out-dir")
    film, smeta, every = film_of(a.out), {}, [a.text]
    if film:
        lines, smeta = script_lines(os.path.join(film, "script.json"))
        every = [t for _i, t in lines] or every
        if "tts_lexicon" in smeta and "tts_lexicon" not in meta:
            meta["tts_lexicon"] = smeta["tts_lexicon"]
    voice, meta["language"] = film_voice(a.voice or smeta.get("voice"), every, smeta.get("language"))
    if voice.startswith("voxcpm:"):
        voice, _rec = one_voxcpm_voice(voice, meta, film or os.path.dirname(os.path.abspath(a.out)), every)
        print("[say] VoxCPM2 voice: --voice %s voices another line in it" % voice)
    print("[say] %s" % voice_one(a.text, a.out, voice, meta))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
