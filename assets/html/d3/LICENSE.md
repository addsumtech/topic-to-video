# D3 7.9.2 — vendored, unmodified

`d3.min.js` is D3's own minified UMD bundle (it sets `window.d3` as a classic script), copied byte for byte from the npm
package `d3@7.9.2` (published 2026-11-03; tarball shasum `25ceac8314c38a543387b6e56573414c67c1585e`, the registry's
own), `dist/d3.min.js`:

| file | bytes | sha256 |
|---|---|---|
| d3.min.js | 280622 | 912111098ea99503a6f4967361d2bbdc9dbf58cf9c678c8e27e5b02d1a07f0c1 |

`tests/test_motion_kit.py` pins the hash, so an upgrade is a deliberate change.

ON A FILM PAGE use only D3's PURE parts — scales and their ticks, d3-shape (line, area, arc, pie, curves),
d3-interpolate (incl. interpolateLab / interpolateHcl), d3-geo (projections, geoPath, geoCircle, geoGraticule,
geoInterpolate), d3-hierarchy — and compute every geometry from t inside window.seek(t). NEVER d3-transition or
d3-timer: they run on their own requestAnimationFrame clock and cannot be seeked.

The bundle includes code under other permissive licences, each named in the unminified `dist/d3.js` of the same
package: delaunator (in d3-delaunay; ISC, Copyright 2018 Vladimir Agafonkin).

---

ISC License (the package's LICENSE file, verbatim):

Copyright 2010-2026 Mike Bostock

Permission to use, copy, modify, and/or distribute this software for any purpose
with or without fee is hereby granted, provided that the above copyright notice
and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND
FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS
OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER
TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF
THIS SOFTWARE.
