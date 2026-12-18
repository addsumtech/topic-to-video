"""scripts/_cdp.py: a Chrome that fails says why. The glide-census test failed in a full suite at a bare `assert chrome`
(keyframe_qa._open_cdp turns any launch error into None) or on an unloaded page (shot() fell through after 30 s with
the page still loading), with no message either way (audit 2026-12-18). Launch failures are now logged by _cdp itself
(so a caller that swallows them still leaves the reason in stderr), a command with no answer names itself, and a page
that never finishes loading raises."""
import http.server
import os
import socketserver
import stat
import sys
import threading
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _cdp  # noqa: E402
import scenes  # noqa: E402


def _fake_chrome(tmp_path, body):
    p = tmp_path / "fake_chrome.sh"
    p.write_text("#!/bin/sh\n" + body + "\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


def test_a_chrome_that_dies_at_launch_says_what_it_printed(tmp_path, capsys):
    bad = _fake_chrome(tmp_path, "echo GPU process is not usable. Goodbye. >&2; exit 3")
    with pytest.raises(_cdp.CDPUnavailable, match="Goodbye") as e:
        _cdp.Chrome(bad, 320, 200, timeout=5)
    assert "exit 3" in str(e.value)
    assert "Goodbye" in capsys.readouterr().err          # logged where a swallowing caller still leaves it


def test_a_chrome_that_never_listens_times_out_by_name(tmp_path, capsys):
    mute = _fake_chrome(tmp_path, "echo 'starting...' >&2; sleep 30")
    t0 = time.monotonic()
    with pytest.raises(_cdp.CDPUnavailable, match=r"no DevTools endpoint within 1\.0 s") as e:
        _cdp.Chrome(mute, 320, 200, timeout=1.0)
    assert time.monotonic() - t0 < 10 and "starting..." in str(e.value)
    assert "DevTools" in capsys.readouterr().err


def test_keyframe_qa_s_swallowed_launch_error_still_reaches_stderr(tmp_path, monkeypatch, capsys):
    # keyframe_qa._open_cdp returns None on any error (its fallback); the reason must not vanish with it
    import keyframe_qa as kq
    monkeypatch.setattr(scenes, "_chrome_bin", lambda meta: str(tmp_path / "no_such_chrome"))
    assert kq._open_cdp({}, 320, 200) is None
    err = capsys.readouterr().err
    assert "no_such_chrome" in err, err


class _Slow(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/slow.png"):
            time.sleep(8)                                    # longer than the shot's timeout: readyState stays
        body = b"<html><body><img src='/slow.png'></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.mark.skipif(not scenes._chrome_bin({}), reason="Chrome not installed")
def test_a_page_that_never_finishes_loading_raises_instead_of_being_shot(tmp_path):
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Slow)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with _cdp.Chrome(scenes._chrome_bin({}), 320, 200, timeout=2) as c:
            with pytest.raises(_cdp.CDPUnavailable, match="still 'loading'|still 'interactive'"):
                c.shot("http://127.0.0.1:%d/" % srv.server_address[1], str(tmp_path / "x.jpg"))
        assert not os.path.exists(tmp_path / "x.jpg")
    finally:
        srv.shutdown()
