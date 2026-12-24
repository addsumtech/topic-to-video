"""film_deliver.hold_true_peak: the delivered film's true peak is held to the mix's ceiling after the AAC encode —
an over-ceiling film is re-limited and its audio alone re-encoded (the picture untouched); a film under it is not
touched at all."""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_av  # noqa: E402
import film_deliver  # noqa: E402
import mix  # noqa: E402


def _film(tmp_path):
    """A 3 s film: a plain picture, and a mix of bright clicks under a quiet tone, limited like mix.py's master."""
    sr = mix.SR
    t = np.arange(3 * sr) / sr
    x = 0.05 * np.sin(2 * np.pi * 220 * t)
    rng = np.random.default_rng(5)
    for at in (0.5, 1.2, 2.1):
        i = int(at * sr)
        n = int(0.004 * sr)
        x[i:i + n] += 0.9 * rng.standard_normal(n) * np.exp(-np.arange(n) / (0.001 * sr))
    wav = str(tmp_path / "mix.wav")
    mix._write(wav, np.stack([x, x], axis=1) * 0.7)
    lim = str(tmp_path / "lim.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-af", "aresample=192000,alimiter=limit=%.5f:level=false,"
                    "aresample=48000" % 10 ** (-2.2 / 20), lim], check=True)
    vid = str(tmp_path / "final.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x180:d=3:r=30", "-i", lim,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", vid],
                   check=True)
    return vid, lim


def _video_md5(v):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", v, "-map", "0:v", "-c", "copy", "-f", "md5", "-"],
                          capture_output=True, text=True, check=True).stdout.strip()


def test_over_the_ceiling_is_relimited_and_only_the_audio_re_encoded(tmp_path):
    vid, wav = _film(tmp_path)
    tp0 = check_av.delivery_audio(vid)[2]
    target = tp0 - 0.6                                    # a ceiling the delivered file is over
    pic = _video_md5(vid)
    before, after = film_deliver.hold_true_peak(vid, wav, target)
    assert before == tp0 and after is not None and after <= target, (before, after, target)
    assert _video_md5(vid) == pic                                       # the picture is the same stream
    assert not [f for f in os.listdir(tmp_path) if f.startswith(".")]   # no temporaries left


def test_under_the_ceiling_the_film_is_not_touched(tmp_path):
    vid, wav = _film(tmp_path)
    h = hashlib.sha1(open(vid, "rb").read()).hexdigest()
    tp0 = check_av.delivery_audio(vid)[2]
    assert film_deliver.hold_true_peak(vid, wav, tp0 + 0.5) == (tp0, None)
    assert hashlib.sha1(open(vid, "rb").read()).hexdigest() == h


def test_the_films_sound_is_not_made_by_an_encoder_that_breaks_it(tmp_path, monkeypatch):
    """ffmpeg's own `aac` broke a voice's waveform in 4 places at 192k, in none at 320k (film_deliver.aac_args)."""
    def ran(*a, **k):
        return subprocess.CompletedProcess(a, 0, stdout=enc, stderr="")
    for enc, want in ((" A....D aac_at  AudioToolbox", "aac_at"), (" A....D aac   AAC", "aac")):
        film_deliver.aac_args.cache_clear()
        with monkeypatch.context() as m:
            m.setattr(film_deliver.subprocess, "run", ran)
            args = film_deliver.aac_args()
        assert args[1] == want and (want == "aac_at" or int(args[3][:-1]) >= 320), args
    film_deliver.aac_args.cache_clear()
    for ch in ("mono", "stereo"):                         # what this machine picks encodes both
        out = str(tmp_path / (ch + ".m4a"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1:r=48000,aformat=channel_layouts=" + ch,
                        *film_deliver.aac_args(), out], check=True)
        assert os.path.getsize(out) > 5000


def test_the_ceiling_is_the_mixs_own(tmp_path):
    wav = str(tmp_path / "mix.wav")
    assert film_deliver.mix_tp(wav) == film_deliver.DELIVERY_TP == -2.0
    json.dump({"tp": -3.0}, open(str(tmp_path / "mix.mix.json"), "w"))
    assert film_deliver.mix_tp(wav) == -3.0
