"""film_qc: a film of type only has no textured picture for the glide check to judge — that is OK, not red
(GSAP demo 2026-11-26: a type-only film went red on 'glide' with NOTHING TO JUDGE)."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_a_type_only_film_passes_glide_with_nothing_to_judge(tmp_path):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x0b0c0d:s=1920x1080:d=2:r=30",
                    "-pix_fmt", "yuv420p", str(tmp_path / "final.mp4")], check=True)
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 30, "frames": 60, "cuts": [],
                                                    "segments": [{"start": 0, "end": 60, "kind": "shot"}]}))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "film_qc.py"), str(tmp_path), "--only", "glide"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "OK   glide (nothing to judge)" in r.stdout, r.stdout + r.stderr


def test_the_facts_are_judged_on_the_words_just_read_off_the_page(tmp_path):
    """`facts` and `copy` ran side by side: facts read the words of the run before, or none, and said OK (2026-12-29)."""
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import film_qc
    ran = []

    class Done:
        returncode, stdout, stderr = 0, "", ""

    def run(cmd, **k):
        name = os.path.basename(cmd[1])
        if name == "film_copy_qa.py":
            import time
            time.sleep(0.3)
        ran.append(name)
        return Done()
    (tmp_path / "film.html").write_text("<html></html>")
    (tmp_path / "final.mp4").write_bytes(b"x")
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 30, "frames": 60}))
    real, film_qc.subprocess.run = subprocess.run, run
    count, film_qc._frame_count = film_qc._frame_count, lambda v: 60
    try:
        assert film_qc.main([str(tmp_path)]) == 0
        assert ran.index("film_copy_qa.py") < ran.index("fact_qa.py"), ran
        ran.clear()
        assert film_qc.main([str(tmp_path), "--only", "facts"]) == 0 and ran == ["film_copy_qa.py", "fact_qa.py"], ran
    finally:
        film_qc.subprocess.run, film_qc._frame_count = real, count
