#!/usr/bin/env python3
"""toon_cast — the model sheet of a film acted by drawn figures (assets/html/toon): everybody in it side by side at one scale,
with what they carry and, small beside them, as the widest shot shows them; then the things the film drew itself, with their size.

    python3 scripts/toon_cast.py <film_dir> [--page film.html] [--out design/objects.jpg]

It is read from the page, so nobody is left out: the film is worked out twice a second (nothing drawn), everybody with an `id`
who is not in a crowd is noted, and `Toon.lineup` draws them. Look at it for two people who could be taken for each other, for
clothes and hats against the sources, for a thing whose parts are wrong, and show it to the user with the keyframes.

WHY. The guide asked for a line-up of the cast and every film wrote its own page for one, or none did (2026-12-31).
Exit 0 written, 2 usage error, a page that cannot be read or one without the kit.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = "usage: toon_cast.py <film_dir> [--page film.html] [--out design/objects.jpg]"
_READ = """(async (T) => { if (!window.Toon || !Toon.lineup) return null; Toon.cast = {}; Toon.dry = true;
  try { for (const t of T) await window.seek(t); } finally { Toon.dry = false; }
  window.__cast = Object.values(Toon.cast).sort((a, b) => a.first - b.first); Toon.cast = null;
  return {cast: __cast.map((c) => [c.id, c.who.tall || 1.7, Math.round(c.least), +c.first.toFixed(1)]), own: Toon.OWN.map((n) => [n, Toon.THINGS[n].h])}; })(%s)"""
_DRAW = """(() => { document.querySelectorAll('[data-caption]').forEach((e) => { e.style.visibility = 'hidden'; }); const s = Toon.stage;
  return Toon.lineup(s, __cast, Toon.OWN, %d); })()"""


def main(argv):
    _c.refuse_unknown(argv, valued=("page", "out"), usage=_USAGE)
    page, out = _c.argflag(argv, "page", "film.html"), _c.argflag(argv, "out", os.path.join("design", "objects.jpg"))
    args = [a for a in argv if not a.startswith("--") and a not in (page, out)]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    if not os.path.isfile(os.path.join(d, page)):
        print("toon_cast: no page at %s" % os.path.join(d, page), file=sys.stderr)
        return 2
    import _filmpage as fp
    from PIL import Image
    port, srv = fp.serve(d)
    try:
        pg = fp.FilmPage(port, page)
        try:
            end = max([s["end"] for s in pg.film_shots() or []] or [0])
            got = pg.ev(_READ % json.dumps([i / 2 for i in range(int(end * 2) + 1)]), True)
            if not got or not (got["cast"] or got["own"]):
                print("toon_cast: %s" % ("nobody in this film has an id: T.person({id: 'ana', ...})" if got else
                                         "%s does not use this kit (assets/html/toon), or an older copy of it" % page), file=sys.stderr)
                return 2
            with tempfile.TemporaryDirectory(prefix="toon_cast_") as td:
                ims, n = [], 1
                while len(ims) < n:
                    n = pg.ev(_DRAW % len(ims))
                    pg.shot(os.path.join(td, "%d.png" % len(ims)), "png")
                    ims.append(Image.open(os.path.join(td, "%d.png" % len(ims))).convert("RGB"))
        finally:
            pg.close()
    except fp.PageError as e:
        print("toon_cast: %s" % e, file=sys.stderr)
        return 2
    finally:
        srv.shutdown()
    sheet = Image.new("RGB", (ims[0].width, sum(i.height for i in ims)))
    for k, im in enumerate(ims):
        sheet.paste(im, (0, k * im.height))
    path = os.path.join(d, out)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sheet.save(path, quality=90)
    print("[toon_cast] %s  %d people, %d things of the film's own" % (os.path.relpath(path, d), len(got["cast"]), len(got["own"])))
    for name, tall, least, first in got["cast"]:
        print("  %-14s %.2f m, first at %.1f s, %d px high in the widest shot" % (name, tall, first, least))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
