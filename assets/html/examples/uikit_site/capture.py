#!/usr/bin/env python3
"""capture.py — the uikit demo's screen, captured from the REAL slide-maker site (not drawn by hand).

    python3 assets/html/examples/uikit_site/capture.py <slides_maker-site folder>

Serves the site, opens it in headless Chrome at a 14" laptop's layout (1512x982) and at 1920x1080, drives it the way a
visitor would (the "No images needed" filter, a palette toggle, typing in the search box), and after each step keeps
the template library's markup exactly as the site's own script rendered it. Writes states.js (window.UIKIT_SITE: css +
the markup per state) and the pictures of the cards a screen shows (the first two rows), scaled down, beside this file.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "scripts"))
import _filmpage as fp  # noqa: E402

SITE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else sys.exit(__doc__)

GRAB = """(() => { const s = document.getElementById('languages').cloneNode(true);
  s.querySelectorAll('dialog, noscript, #vlLive, #vlEmpty').forEach(n => n.remove());
  s.querySelectorAll('#vlGrid > article').forEach((a, i) => { if (i >= 8) a.remove(); });   // two rows: all a screen shows
  s.querySelectorAll('img').forEach(i => { i.removeAttribute('loading'); i.removeAttribute('decoding'); });
  return s.outerHTML; })()"""
WAIT = "new Promise(r => setTimeout(r, 300))"


def css():
    """The page's own <style> and library.css; :root/body rules moved onto the screen's root (.site)."""
    html = open(os.path.join(SITE, "index.html"), encoding="utf-8").read()
    own = html.split("<style>", 1)[1].split("</style>", 1)[0]
    lib = open(os.path.join(SITE, "languages", "library.css"), encoding="utf-8").read()
    own = own.replace(":root {", ".site {").replace("html { scroll-behavior:smooth; }", "")
    own = own.replace("body { margin:0;", ".site { margin:0;")
    return own + "\n" + lib


def run(W, H, steps):
    port, srv = fp.serve(SITE)
    p = fp.FilmPage(port, "index.html", W=W, H=H, init_script="window.seek = () => {};")
    out = {}
    try:
        p.ev("(async () => { for (let i = 0; i < 40 && !document.querySelector('#vlGrid article'); i++) await %s; })()" % WAIT, True)
        for name, js in steps:
            if js:
                p.ev("(async () => { %s; await %s; })()" % (js, WAIT), True)
            out[name] = p.ev(GRAB)
    finally:
        p.close()
        srv.shutdown()
    return out


TYPE = "const q = document.getElementById('vlQ'); q.value = %r; q.dispatchEvent(new Event('input', {bubbles: true}))"
laptop = run(1512, 982, [
    ("all", None),
    ("drawn", "document.querySelector('#vlKinds [data-kind=drawn]').click()"),
    ("drawn_ink_night", "document.querySelector('#card-ink [data-ground=night]').click()"),
])
wide = run(1920, 1080, [("all", None)] + [("q_" + w, TYPE % w) for w in ("c", "ch", "cha", "chal", "chalk")])

# the pictures the states show, scaled down (the screen draws a card ~300 layout px wide)
pics = {}
for states in (laptop, wide):
    for k, v in states.items():
        for part in v.split('src="')[1:]:
            src = part.split('"', 1)[0]
            if src.startswith("/languages/media/"):
                lang, file = src.split("/")[3], src.split("/")[-1]
                pics[src] = "uikit_site/%s-%s" % (lang, file.replace("sample-", ""))
for k, states in (("laptop", laptop), ("wide", wide)):
    for s in states:
        for src, dst in pics.items():
            states[s] = states[s].replace('src="%s"' % src, 'src="%s"' % dst)
CLOSE = ("poster", "ink", "circuit")      # the cards the demo's close-up fills the frame with: drawn at ~900 px there
for src, dst in pics.items():
    subprocess.run(["sips", "-Z", "1000" if src.split("/")[3] in CLOSE else "480", "-s", "format", "jpeg", "-s", "formatOptions", "72",
                    os.path.join(SITE, src.lstrip("/")), "--out", os.path.join(HERE, os.path.basename(dst))],
                   check=True, stdout=subprocess.DEVNULL)
with open(os.path.join(HERE, "states.js"), "w", encoding="utf-8") as f:
    f.write("// captured from the slide-maker site (addsumtech, MIT) by capture.py on %s; do not edit by hand\n"
            % time.strftime("%Y-%m-%d"))
    f.write("window.UIKIT_SITE = %s;\n" % json.dumps({"css": css(), "laptop": laptop, "wide": wide}, ensure_ascii=False, indent=0))
print("states: laptop %s, wide %s; %d pictures" % (list(laptop), list(wide), len(pics)))
