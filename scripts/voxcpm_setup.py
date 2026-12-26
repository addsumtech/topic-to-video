#!/usr/bin/env python3
"""voxcpm_setup — the local VoxCPM2 voice: is it here, should the user be asked, install it, use their own voice clip.

    python3 scripts/voxcpm_setup.py status                      # one line: ready | ask: <why> | edge: <why>
    python3 scripts/voxcpm_setup.py install                     # venv + mlx-audio + the model + local word timings
    python3 scripts/voxcpm_setup.py reference <film_dir> <clip> # the film's voice cloned from the user's own clip

STATUS is what the voice checkpoint (SKILL.md step 4) reads before it asks anything:
  ready         VoxCPM2 is the film's default voice;
  ask: …        Apple Silicon, not installed, never declined: ask the user (download ~3.5 GB, or edge-tts);
  edge: …       not Apple Silicon, or the user chose edge-tts (profile `default voice_engine edge`): never asked.
INSTALL is idempotent, shows each download's progress and verifies the result: the skill's own venv
(tts.voxcpm_venv(), TTV_VOXCPM_VENV overrides) with mlx-audio in it — never the user's Python, whose numpy and
transformers mlx-audio would replace — marked ready only once that python has imported mlx_audio; the model
mlx-community/VoxCPM2-8bit (3.0 GB) into the Hugging Face cache; faster-whisper for the skill's python and its `small`
model (464 MB), which times the words of every voice but edge's locally (scripts/word_align.py). Exit 0 ready, 1 a step failed (named).
REFERENCE copies a clip — the user's OWN voice, or one they have the right to use, never anyone else's — into the film
as voxcpm_ref_<hash>.wav and records `voxcpm:ref=…` as the film's voice, so every line (and any line voiced again) is
cloned from it. 5-15 s of clean speech; no transcript is needed (mlx-audio's VoxCPM2 clones from the audio alone).
"""
import hashlib
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tts  # noqa: E402
import user_profile  # noqa: E402

FASTER_WHISPER = "faster-whisper"


def declined():
    """The user's remembered 'use edge-tts' (user_profile `default voice_engine edge`), or None."""
    row = (user_profile.load().get("defaults", {}).get(user_profile.ANY) or {}).get("voice_engine") or {}
    return row if row.get("value") == "edge" else None


def status():
    _m, why = tts.voxcpm_status()
    if not why:
        return "ready"
    if not tts.apple_silicon():
        return "edge: " + why
    row = declined()
    if row:
        return ('edge: the user chose edge-tts ("%s"); to install VoxCPM2 later: %s'
                % (row.get("said", ""), tts.VOXCPM_SETUP))
    return "ask: VoxCPM2 is " + why


def _run(cmd, env=None):
    print("[voxcpm_setup] $ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, env=env).returncode == 0


def _download(python, repo):
    """snapshot_download through `python` (it has huggingface_hub): idempotent, its progress bars shown, verified."""
    env = {k: v for k, v in os.environ.items() if k not in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")}
    return _run([python, "-c", "from huggingface_hub import snapshot_download as s; print(s(%r))" % repo], env=env)


def install():
    if not tts.apple_silicon():
        print("[voxcpm_setup] not Apple Silicon: VoxCPM2 runs on MLX, an M-series Mac only — the voice stays edge-tts")
        return 1
    venv, py = tts.voxcpm_venv(), tts.voxcpm_python()
    if not os.path.isfile(tts.voxcpm_marker()):
        if not os.path.isfile(py) and not _run([sys.executable, "-m", "venv", venv]):
            print("[voxcpm_setup] could not create the venv %s" % venv)
            return 1
        if not (_run([py, "-m", "pip", "install", "-U", "pip"]) and _run([py, "-m", "pip", "install", "mlx-audio"])):
            print("[voxcpm_setup] pip install mlx-audio failed in %s (its message is above)" % venv)
            return 1
        if not _run([py, "-c", "import mlx_audio.tts.utils"]):
            print("[voxcpm_setup] mlx-audio installed but does not import in %s" % venv)
            return 1
        open(tts.voxcpm_marker(), "w").write("mlx_audio imported\n")
    if not tts._have_module("faster_whisper") and not _run([sys.executable, "-m", "pip", "install", FASTER_WHISPER]):
        print("[voxcpm_setup] pip install faster-whisper failed (the local word timings need it)")
        return 1
    for repo in (tts.VOXCPM_REPO, tts.WHISPER_REPO):
        if not _download(py, repo):
            print("[voxcpm_setup] the download of %s failed (its message is above); run this again to resume" % repo)
            return 1
    _m, why = tts.voxcpm_status()
    if why:
        print("[voxcpm_setup] installed, and still not ready: %s" % why)
        return 1
    print("[voxcpm_setup] ready: VoxCPM2 is the default voice (local, offline)")
    return 0


def reference(film_dir, clip):
    """Copy `clip` into the film as a mono WAV and record it as the film's voice. Returns the recorded spec."""
    import _common
    import script_audition
    if not os.path.isfile(clip):
        raise ValueError("no clip at %s" % clip)
    dur = _common.audio_duration(clip)
    if not 3.0 <= dur <= 60.0:
        raise ValueError("the clip is %.1f s: give 5-15 s of clean speech" % dur)
    digest = hashlib.sha1(open(clip, "rb").read()).hexdigest()[:8]
    name = "voxcpm_ref_%s.wav" % digest
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-ac", "1", os.path.join(film_dir, name)], check=True)
    spec = "voxcpm:ref=" + name
    script_audition.record_voice(film_dir, spec)
    return spec


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("install")
    r = sub.add_parser("reference")
    r.add_argument("film_dir")
    r.add_argument("clip", help="the user's own voice, or one they have the right to use")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        print(status())
        return 0
    if a.cmd == "install":
        return install()
    try:
        spec = reference(a.film_dir, a.clip)
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        print("[voxcpm_setup] %s" % e)
        return 1
    print("[voxcpm_setup] the film's voice is %s (cloned from your clip; every line and any re-voiced line)" % spec)
    if tts.voxcpm_status()[1]:
        print("[voxcpm_setup] VoxCPM2 is not ready yet: %s" % tts.voxcpm_status()[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
