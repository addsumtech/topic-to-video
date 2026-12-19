#!/usr/bin/env python3
"""voice_compare — the same few lines in edge and in VoxCPM2, into two files, to choose the default voice by ear.

    python3 scripts/voice_compare.py "第一句。" "第二句。" ["第三句。"] --out-dir <dir> [--language zh] [--gender female]

Writes <dir>/edge.wav and <dir>/voxcpm.wav (48 kHz mono, the lines joined by 0.5 s) and <dir>/text.txt (the lines,
and the voice each file speaks in). Each engine is the one the film would get: edge's default voice for the language
(tts.resolve_edge_voice) and VoxCPM2's default designed voice (tts.voxcpm_voice, its clip kept in <dir>), both through
tts.speak, the pronunciation layer included. Exit 0 written · 2 an engine could not speak (the reason printed).
"""
import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tts  # noqa: E402

GAP = 0.5


def _join(parts, out):
    ins, chain, labels = [], [], []
    for i, p in enumerate(parts):
        ins += ["-i", p]
        chain.append("[%d:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono[p%d]" % (i, i))
        labels.append("[p%d]" % i)
        if i < len(parts) - 1:
            chain.append("anullsrc=r=48000:cl=mono,atrim=0:%.3f,aformat=sample_fmts=fltp[g%d]" % (GAP, i))
            labels.append("[g%d]" % i)
    chain.append("%sconcat=n=%d:v=0:a=1[out]" % ("".join(labels), len(labels)))
    subprocess.run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex", ";".join(chain), "-map", "[out]",
                    "-ar", "48000", "-ac", "1", out], check=True)


def compare(lines, out_dir, language=None, gender="female"):
    lang = language or tts._detect_language([{"narration": t} for t in lines])
    meta = {"language": lang, "voice_gender": gender}
    os.makedirs(out_dir, exist_ok=True)
    edge = tts.resolve_edge_voice(lang, gender=gender)
    if not edge:
        raise RuntimeError("edge has no voice in this skill's catalog for language %r" % lang)
    _mdir, why = tts.voxcpm_status()
    if why:
        raise RuntimeError("VoxCPM2 cannot speak here: " + why)
    _rec, vox = tts.voxcpm_voice("auto", meta, out_dir, lines)
    voices = [("edge", "edge", edge), ("voxcpm", "voxcpm", vox)]
    work = os.path.join(out_dir, ".clips")
    os.makedirs(work, exist_ok=True)
    for label, prov, name in voices:
        parts = []
        for i, text in enumerate(lines):
            p = os.path.join(work, "%s_%02d.mp3" % (label, i))
            tts.speak_retrying(text, p, meta, prov, name)
            parts.append(p)
        _join(parts, os.path.join(out_dir, label + ".wav"))
    with open(os.path.join(out_dir, "text.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n\n")
        fh.write("edge.wav   — edge:%s (online)\n" % edge)
        fh.write("voxcpm.wav — VoxCPM2 (local), designed voice: %s (seed %d)\n" % (tts.voxcpm_design(meta), tts.VOXCPM_SEED))
    return [os.path.join(out_dir, label + ".wav") for label, _p, _n in voices]


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("lines", nargs="+")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--language")
    ap.add_argument("--gender", choices=("female", "male"), default="female")
    a = ap.parse_args(argv)
    try:
        for p in compare(a.lines, a.out_dir, a.language, a.gender):
            print("[voice_compare] %s" % p)
    except Exception as e:                                         # noqa: BLE001 — report which engine and why
        print("[voice_compare] could not compare: %s%s" % (e, tts.failure_hint("edge", e)))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
