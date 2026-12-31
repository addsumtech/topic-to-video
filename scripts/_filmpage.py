"""_filmpage — load a director-path film page (film.html) the way every frame tool must: served over local http (WebGL
textures need same-origin loads), headless Chrome with the GPU, the page READY before frame 0.

READY means, in order: the document loaded; `window.filmReady` (when the page defines it) resolved to "ok" (anything
starting "ERR" or a rejection fails loudly); every FontFace loaded (`document.fonts.ready`, and none in status
"error"); `window.seek` is a function. A page that draws canvas text before its fonts load draws it in a fallback font
in one render page and the real one in another (Grok Bot 2026-11-18: an arrow changed shape frame to frame), so the
fonts are part of ready, not an afterthought.
"""
import base64
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
from _cdp import _WS  # noqa: E402


class PageError(RuntimeError):
    """The page could not be made ready (it threw, its filmReady failed, a font failed, no window.seek)."""


_MAC_LOAD = re.compile(r"""MacOS\.load\(\s*(?:['"]([^'"]*)['"])?\s*\)""")
_MAC_CURSORS = re.compile(r"""UIKit\.cursors\(\s*['"]([^'"]*)['"]""")


def ensure_mac_assets(root):
    """A page under `root` (top level or one folder down) that loads this Mac's real icons and wallpaper
    (`MacOS.load(dir)`, sysui) or pointers (`UIKit.cursors(dir)`) gets them extracted into the folder it names when they
    are missing, before any tool loads it: a film never falls back to the drawn lookalikes because nobody ran the
    extractor (the user, 2026-12-03: realism is done on the user's machine by default, never the old imitation).
    Apple's artwork stays in the film folder (.gitignore: macos/, cursors/). Off a Mac it says so loudly; the page then
    shows the lookalikes and stage_contacts_qa reports them red. Returns the list of folders written."""
    here = os.path.dirname(os.path.abspath(__file__))
    pages = [os.path.join(root, f) for f in os.listdir(root) if f.endswith(".html")]
    for sub in os.listdir(root):
        p = os.path.join(root, sub)
        if os.path.isdir(p) and not sub.startswith((".", "node_modules", "work")):
            pages += [os.path.join(p, f) for f in os.listdir(p) if f.endswith(".html")]
    need = {}
    for page in pages:
        try:
            html = open(page, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        base = os.path.dirname(page)
        for m in _MAC_LOAD.finditer(html):
            dest = os.path.normpath(os.path.join(base, m.group(1) or "macos/"))
            if not os.path.isfile(os.path.join(dest, "macos.json")):
                need[dest] = ("macos_icons.py", "macos")
        for m in _MAC_CURSORS.finditer(html):
            dest = os.path.normpath(os.path.join(base, m.group(1)))
            if not os.path.isfile(os.path.join(dest, "cursors.json")):
                need[dest] = ("macos_cursors.py", "cursors")
    written = []
    for dest, (script, leaf) in sorted(need.items()):
        if os.path.basename(dest) != leaf:
            print("[mac assets] %s: the extractor writes <dir>/%s/, so load it from a folder named %s/" % (dest, leaf, leaf),
                  file=sys.stderr)
            continue
        if sys.platform != "darwin":
            print("[mac assets] NOT a Mac: %s has no real Apple %s; the page shows LOOKALIKES (red in stage_contacts_qa)."
                  " Render on a Mac, or ask the user." % (dest, leaf), file=sys.stderr)
            continue
        r = subprocess.run([sys.executable, os.path.join(here, script), os.path.dirname(dest)],
                           capture_output=True, text=True)
        last = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()[-1:]
        if r.returncode == 0:
            written.append(dest)
            print("[mac assets] %s" % (last[0] if last else dest), file=sys.stderr)
        else:
            print("[mac assets] FAILED for %s (exit %d): %s; the page shows LOOKALIKES (red in stage_contacts_qa)"
                  % (dest, r.returncode, last[0] if last else "no output"), file=sys.stderr)
    return written


PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".svg", ".mp4", ".mov", ".webm")


def serve(root):
    """Serve `root` on a free local port in a daemon thread. Returns (port, server). This Mac's real icons, wallpaper
    and pointers are extracted first for any page that loads them (ensure_mac_assets). A picture or a clip the page asks for that
    is not there is said at once and kept in server.missing: Chrome draws nothing in its place, and the capture looks done.
    `server.sources(known)` is every file the pages asked for so far, by content ({path: made_from.stamp}, None for one that
    is not there): what a frame was drawn from is what was loaded, not a list of folders somebody keeps."""
    ensure_mac_assets(root)
    missing, asked = [], {}

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=root, **k)

        def log_message(self, *a):
            pass

        def send_head(self):
            p = self.translate_path(self.path)
            rel = os.path.relpath(p, root)
            if rel not in asked and not os.path.isdir(p):
                try:
                    st = os.stat(p)
                    asked[rel] = (st.st_size, st.st_mtime_ns)
                except OSError:
                    asked[rel] = None
            return super().send_head()

        def send_error(self, code, *a, **k):
            p = urllib.parse.unquote(self.path.split("?")[0]).lstrip("/")
            if code == 404 and p.lower().endswith(PICTURES) and p not in missing:
                missing.append(p)
                if len(missing) <= 10:
                    print("[page] MISSING %s: the page shows it and there is no such file" % p, file=sys.stderr, flush=True)
            super().send_error(code, *a, **k)

    class TS(socketserver.ThreadingMixIn, socketserver.TCPServer):
        daemon_threads = True
        allow_reuse_address = True
        # the default backlog (5) refuses connections when several pages load dozens of files at once: images then
        # fail to load at random (measured: cast PNGs 'failed' in 2 of 3 runs with two pages)
        request_queue_size = 256

    s = TS(("127.0.0.1", 0), H)
    s.missing = missing

    def sources(known=None):
        import made_from
        out = {}
        for rel, was in sorted(dict(asked).items()):
            now = made_from.stamp(os.path.join(root, rel), (known or {}).get(rel))
            if was != (now and (now["size"], now["mtime_ns"])):      # written again after a page had read it
                now = dict(now or {}, torn=True)
            out[rel] = now
        return out
    s.sources = sources
    threading.Thread(target=s.serve_forever, daemon=True).start()
    # port -> the folder it serves, so FilmPage can read the page's declared size; in the environment, because render
    # workers are spawned processes that inherit it (a module dict was empty there)
    os.environ["TTV_FILMPAGE_ROOT_%d" % s.server_address[1]] = os.path.abspath(root)
    return s.server_address[1], s


def page_size(path):
    """(W, H) a film page declares with <meta name="film-size" content="1080x1920">; (1920, 1080) when it declares none.
    WHY: every frame tool opened a 1920x1080 window, so a vertical (9:16) page was captured cropped to its top half."""
    try:
        head = open(path, encoding="utf-8", errors="replace").read(20000)
    except OSError:
        return 1920, 1080
    m = re.search(r'<meta\s+name=["\']film-size["\']\s+content=["\'](\d+)x(\d+)["\']', head)
    return (int(m.group(1)), int(m.group(2))) if m else (1920, 1080)


# Installed before the page's own scripts: records canvas text drawn while its font was not loaded yet. Such text is
# drawn in a fallback face, and whether the font was ready depends on each page's timing: the race that made an arrow
# change shape between render pages. Deterministic where a two-page probe only catches the race when it happens.
EARLY_TEXT_HOOK = r"""
(() => { const early = window.__earlyCanvasText = [];
  for (const C of [window.CanvasRenderingContext2D, window.OffscreenCanvasRenderingContext2D]) { if (!C) continue;
    for (const m of ['fillText', 'strokeText']) { const f = C.prototype[m];
      C.prototype[m] = function (txt) { try { if (document.fonts && !document.fonts.check(this.font, String(txt)) && early.length < 50)
        early.push(this.font + ' :: ' + String(txt).slice(0, 60)); } catch (e) {} return f.apply(this, arguments); }; } } })();
(() => { const errs = window.__pageErrors = [];      // what the page threw or failed to load, for a missing window.seek
  // a failed load names its element; a module's failed IMPORT is not in the event, so the fetches that came back
  // >= 400 are named from resource timing (an inline module said "failed to load undefined")
  const what = (t) => { const own = t && (t.src || t.href);
    const bad = performance.getEntriesByType('resource').filter((r) => r.responseStatus >= 400)
      .map((r) => r.name + ' (' + r.responseStatus + ')');
    return (own || (t && t.tagName ? 'an inline <' + t.tagName.toLowerCase() + (t.type ? ' type=' + t.type : '') + '>'
      : String(t))) + (bad.length ? '; failed fetches: ' + bad.slice(0, 5).join(', ')
      : own ? '' : ' (a failed import: the browser names none; check its import paths)'); };
  addEventListener('error', (e) => { if (errs.length < 5) errs.push(e.error ? String(e.error.stack || e.error)
    : e.message ? e.message + ' (' + e.filename + ':' + e.lineno + ')' : 'failed to load ' + what(e.target)); }, true);
  addEventListener('unhandledrejection', (e) => { if (errs.length < 5) errs.push('unhandled rejection: ' +
    String(e.reason && e.reason.stack || e.reason)); }); })();
"""


def gl_flags():
    """Chrome's drawing backend for this machine. WHY: Metal was written in, and it exists on a Mac only. REMOTION_GL
    overrides it, as it does remotion_segments.default_gl: "angle" is the machine's GPU, "swangle" the software one."""
    mac = sys.platform == "darwin"
    gl = os.environ.get("REMOTION_GL") or ("angle" if mac else "swangle")
    if gl in ("swangle", "swiftshader"):
        return ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    return ["--use-angle=" + ({True: "metal", False: "gl"}[mac] if gl == "angle" else gl)]


class FilmPage:
    """One headless Chrome page on the film. `init_script` runs before any of the page's own scripts."""

    def __init__(self, port, page="film.html", W=None, H=None, init_script=None, timeout=300):
        if W is None or H is None:
            root = os.environ.get("TTV_FILMPAGE_ROOT_%d" % port)
            W, H = page_size(os.path.join(root, page)) if root else (1920, 1080)
        self.prof = tempfile.mkdtemp(prefix="filmpage_")
        self.n = 0
        self.proc = subprocess.Popen(
            [_c.find_chrome(), "--headless=new", "--hide-scrollbars", "--no-sandbox", *gl_flags(),
             "--ignore-gpu-blocklist", "--force-color-profile=srgb", "--remote-debugging-port=0", "--user-data-dir=" + self.prof,
             "--window-size=%d,%d" % (W, H), "--force-device-scale-factor=1", "about:blank"],
            stderr=subprocess.PIPE, stdout=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 60
            while True:
                line = self.proc.stderr.readline().decode("utf-8", "replace")
                m = re.search(r"ws://([\d.]+):(\d+)(/devtools/\S+)", line)
                if m:
                    break
                if (not line and self.proc.poll() is not None) or time.monotonic() > deadline:
                    raise PageError("chrome exited before listening")
            self.ws = _WS(m.group(1), int(m.group(2)), m.group(3), timeout)
            tgt = self.cmd("Target.createTarget", {"url": "about:blank"})["result"]["targetId"]
            self.sid = self.cmd("Target.attachToTarget", {"targetId": tgt, "flatten": True})["result"]["sessionId"]
            self.cmd("Emulation.setDeviceMetricsOverride", {"width": W, "height": H, "deviceScaleFactor": 1,
                                                            "mobile": False}, self.sid)
            self.cmd("Page.enable", {}, self.sid)
            self.cmd("Page.addScriptToEvaluateOnNewDocument", {"source": EARLY_TEXT_HOOK}, self.sid)
            if init_script:
                self.cmd("Page.addScriptToEvaluateOnNewDocument", {"source": init_script}, self.sid)
            self.cmd("Page.navigate", {"url": "http://127.0.0.1:%d/%s" % (port, page)}, self.sid)
            self._ready()
        except Exception:
            self.close()
            raise

    def _ready(self):
        for _ in range(1200):
            if self.ev("document.readyState") == "complete":
                break
            time.sleep(0.05)
        else:
            raise PageError("the page never finished loading")
        v = self.ev("(async () => { try { if (window.filmReady === undefined) return 'ok';"
                    " const r = await window.filmReady; return r === undefined ? 'ok' : String(r); }"
                    " catch (e) { return 'ERR ' + (e && e.stack || e); } })()", True)
        if v != "ok" and not (isinstance(v, str) and not v.startswith("ERR") and v.strip()):
            raise PageError("window.filmReady failed: %s" % v)
        # every DECLARED face is loaded now, not only those the first frame uses: a face first used mid-film stayed
        # 'unloaded' after document.fonts.ready and loaded only when its element appeared — a race in each render page
        bad = self.ev("(async () => { await Promise.all([...document.fonts].map(f => f.status === 'unloaded' ? f.load().catch(() => null) : null));"
                      " await document.fonts.ready;"
                      " return [...document.fonts].filter(f => f.status === 'error').map(f => f.family + ' ' + f.weight); })()", True)
        if bad:
            raise PageError("font(s) failed to load: %s (canvas/DOM text would fall back per page)" % ", ".join(bad))
        early = self.ev("window.__earlyCanvasText || []")
        if early:
            raise PageError("canvas text was drawn before its font loaded (it falls back to another face, differently in "
                            "each render page): %s. Draw it after `await document.fonts.load(...)`, e.g. in filmReady"
                            % "; ".join(sorted(set(early))[:5]))
        if self.ev("typeof window.seek") != "function":
            errs = self.ev("window.__pageErrors || []")
            raise PageError("the page has no window.seek(t) (did its scripts load and run? a script that fails to load "
                            "or throws leaves no seek)" + ("; the page's first error: %s" % errs[0][:1200] if errs else
                                                           "; the page reported no error"))

    def cmd(self, method, params=None, sid=None):
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params or {}}
        if sid:
            msg["sessionId"] = sid
        self.ws.send(msg)
        while True:
            r = self.ws.recv()
            if r.get("id") == self.n:
                if "error" in r:
                    raise PageError("%s: %s" % (method, r["error"]))
                return r

    def ev(self, expr, aw=False):
        r = self.cmd("Runtime.evaluate", {"expression": expr, "awaitPromise": aw, "returnByValue": True}, self.sid)
        res = r["result"]
        if "exceptionDetails" in res:
            e = res["exceptionDetails"]                   # what the page's own code threw, with the lines it came from; the rest is the protocol's
            raise PageError(((e.get("exception") or {}).get("description") or json.dumps(e))[:1500])
        return res["result"].get("value")

    def seek(self, t):
        """seek(t), await it when it returns a promise, then two animation frames so the picture is presented."""
        self.ev("(async () => { const r = window.seek(%r); if (r && r.then) await r;"
                " await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); })()" % float(t), True)

    def film_shots(self):
        """The shots the page draws, as it says: `window.filmShots = [{id, start, end}, ...]` (seconds), built from the
        table its seek reads. None when the page sets none; PageError when it is not that shape. WHY: the MRI page's
        hand-written table ran b07 to 57.8 s while shot_plan.json said 57.5, and nothing compared them (2026-12-18)."""
        v = self.ev("window.filmShots === undefined ? null : window.filmShots")
        if v is None:
            return None
        num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)   # noqa: E731
        if not (isinstance(v, list) and v and all(isinstance(s, dict) and isinstance(s.get("id"), str) and num(s.get("start"))
                                                  and num(s.get("end")) for s in v)):
            raise PageError("window.filmShots must be [{id, start, end}, ...] in seconds, the shots the page draws; got %s"
                            % json.dumps(v)[:300])
        return [{"id": s["id"], "start": float(s["start"]), "end": float(s["end"])} for s in v]

    def film_cuts(self):
        """`window.filmCuts = [seconds, ...]`: the cuts INSIDE its shots, when the page makes any (a shot of three quick
        framings), so the film's cut plan has them; None when it sets none."""
        v = self.ev("window.filmCuts === undefined ? null : window.filmCuts")
        if v is None:
            return None
        if not (isinstance(v, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)):
            raise PageError("window.filmCuts must be [seconds, ...], the cuts inside the page's shots; got %s" % json.dumps(v)[:200])
        return [float(x) for x in v]

    def shot(self, path, fmt="jpeg", quality=95):
        p = {"format": fmt}
        if fmt == "jpeg":
            p["quality"] = quality
        d = self.cmd("Page.captureScreenshot", p, self.sid)["result"]["data"]
        with open(path, "wb") as f:
            f.write(base64.b64decode(d))

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(10)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        shutil.rmtree(self.prof, ignore_errors=True)


def film_frames_count(film_dir, fps):
    """Frames in the film: _plan.json "frames", else timeline.json "duration" x fps. None when neither exists. A plan
    that film_plan.py wrote for another length of the timeline gives way to the timeline (the voice was joined again)."""
    import film_plan
    try:
        with open(os.path.join(film_dir, film_plan.NAME), encoding="utf-8") as fh:
            plan = json.load(fh)
    except (OSError, ValueError):
        plan = {}
    n = plan.get("frames") and int(round(plan["frames"] * fps / float(plan.get("fps") or fps)))     # a 15 fps preview
    clock = film_plan.clock_frames(film_dir, fps)
    if n and clock and abs(n - clock) > 1 and plan.get("by") == "film_plan":
        return clock
    return n or clock
