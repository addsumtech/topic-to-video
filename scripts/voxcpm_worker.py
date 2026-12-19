"""voxcpm_worker — VoxCPM2 inside its own venv (scripts/voxcpm_setup.py makes it), the model loaded ONCE per process.

    <venv>/bin/python scripts/voxcpm_worker.py <model folder>

Run by tts.py, never by hand: one JSON job per stdin line, {"text", "out", "seed", "steps", "cfg", and "instruct" or
"ref_audio"}; one JSON line back per job, {"out"} or {"error"}. The audio is written to "out" (any extension ffmpeg
writes). WHY A SEPARATE PYTHON: mlx-audio pulls numpy 2.5 and transformers 5, which would replace the versions the
user's own tools run on. Anything the libraries print goes to stderr; stdout carries only the answers.
"""
import json
import os
import subprocess
import sys


def main(model_dir):
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)                                   # a library's print() must not corrupt the answer stream
    os.environ["HF_HUB_OFFLINE"] = "1"              # loaded from its folder: nothing is fetched
    from pathlib import Path
    import mlx.core as mx
    import numpy as np
    from mlx_audio.tts.utils import load_model
    model = load_model(Path(model_dir))
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            job = json.loads(line)
            kw = {k: job[k] for k in ("instruct", "ref_audio") if job.get(k)}
            mx.random.seed(int(job["seed"]))
            parts = list(model.generate(text=job["text"], inference_timesteps=int(job["steps"]),
                                        cfg_value=float(job["cfg"]), **kw))
            if not parts:
                raise RuntimeError("VoxCPM2 returned no audio")
            audio = np.concatenate([np.asarray(p.audio, dtype=np.float32).reshape(-1) for p in parts])
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(parts[0].sample_rate), "-ac", "1",
                            "-i", "-", job["out"]], input=audio.tobytes(), check=True)
            answers.write(json.dumps({"out": job["out"]}) + "\n")
        except Exception as e:                      # noqa: BLE001 — the caller raises it with the line it was voicing
            answers.write(json.dumps({"error": "%s: %s" % (type(e).__name__, e)}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
