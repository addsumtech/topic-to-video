import json, os, subprocess, sys
import doctor


def test_evaluate_all_present_ok():
    results = [("ffmpeg", True, True, "x", "y"), ("PIL", True, True, "x", "y")]
    r = doctor.evaluate(results)
    assert r["ok"] is True and r["missing_required"] == [] and "ffmpeg" in r["present"]


def test_evaluate_missing_required_fails():
    results = [("ffmpeg", True, False, "rendering", "brew install ffmpeg")]
    r = doctor.evaluate(results)
    assert r["ok"] is False and r["missing_required"][0]["name"] == "ffmpeg"
    assert r["missing_required"][0]["install"] == "brew install ffmpeg"


def test_evaluate_missing_optional_is_not_failure():
    results = [("ffmpeg", True, True, "x", "y"), ("edge-tts", False, False, "neural voice", "pip install edge-tts")]
    r = doctor.evaluate(results)
    assert r["ok"] is True and r["missing_optional"][0]["name"] == "edge-tts"


def test_check_runs_real_probes():
    r = doctor.check()
    assert "ok" in r and isinstance(r["present"], list)


def test_main_json_exit_contract():
    out = subprocess.run([sys.executable, doctor.__file__, "--json"], capture_output=True, text=True)
    parsed = json.loads(out.stdout)
    # exit code must agree with the payload's ok flag (gate contract)
    assert (out.returncode == 0) == parsed["ok"]


def test_what_every_film_imports_is_required():
    """doctor said OK with numpy or scipy blocked, and Chrome, which draws every designed film, was optional (audit, 2026-12-29)."""
    required = {c[0] for c in doctor.CHECKS if c[1]}
    assert {"ffmpeg", "ffprobe", "PIL", "numpy", "scipy", "Google Chrome"} <= required
    readme = open(os.path.join(os.path.dirname(doctor.__file__), "..", "README.md"), encoding="utf-8").read()
    assert "pip install numpy scipy pillow" in readme


def test_chrome_draws_with_what_the_machine_has(monkeypatch):
    """Metal was written into the film page's launch: Chrome has it on a Mac only."""
    import _filmpage as fp
    for platform, asked, want in (("darwin", None, "metal"), ("win32", None, "d3d11"), ("linux", None, "swiftshader"),
                                  ("linux", "angle", "gl"), ("darwin", "swangle", "swiftshader"), ("linux", "egl", "egl")):
        monkeypatch.setattr(fp.sys, "platform", platform)
        monkeypatch.setenv("REMOTION_GL", asked) if asked else monkeypatch.delenv("REMOTION_GL", raising=False)
        assert fp.gl_flags()[0] == "--use-angle=" + want, (platform, asked)
