# simplex-noise 4.0.3 — vendored, unmodified

`simplex-noise.js` is the package's ES-module build, copied byte for byte from the npm package `simplex-noise@4.0.3`
(published 2024-07-26; tarball shasum `e60b840ecfb9ac972870c8c7979bd867a5b4032f`, the registry's own),
`dist/esm/simplex-noise.js` (its source map is not vendored; the trailing sourceMappingURL comment is harmless):

| file | bytes | sha256 |
|---|---|---|
| simplex-noise.js | 18735 | 64e571e6d28da06fdd230110b8ce242285e76137e7258938f3b68a0fd6ff8146 |

`tests/test_motion_kit.py` pins the hash.

ON A FILM PAGE (a classic page, served over http as film_frames does): load it with a dynamic import inside
filmReady — `const {createNoise2D} = await import('../simplex-noise/simplex-noise.js')` — which rejects loudly when it
cannot load (file:// refuses module loads). ALWAYS pass a seeded PRNG (`createNoise2D(mulberry32(seed))`): the
default argument is Math.random, and a field built from it differs in every render page. Build the texture or field
ONCE at load; a frame only reads it.

---

MIT License (the package's LICENSE file, verbatim):

MIT License

Copyright (c) 2018 Jonas Wagner

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
