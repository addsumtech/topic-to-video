/* toon/film.js — a toon film's clock, cuts and captions. Last of the kit; starter.html is a whole page that uses it.
 *
 *   Toon.film({font: 'Baloo', shots: [
 *     {id: 'beach', from: 'l01', draw(t, F) { s.begin(t, ...); ...; s.end(); }},      // cuts in just before line l01 is spoken
 *     {id: 'skull', from: ['l03', 'skull'], draw(t, F) {...}},                        // ...or just before that word of it
 *     {id: 'end', from: 41.5, draw(t, F) {...}}]});                                    // ...or at a second
 *   F.cue('l03', 'skull')      the second the word begins (a word the line does not have is an error)
 *   F.cue('l03', 'skull', 1)   the second it ends          F.line('l03') -> {start, end, text, words}
 *   F.cue('l03', 'skull#2')    the second time the line says it
 *   {id, from, draw, bed: 'sea', floor: 'sand', sounds: (F) => [[F.cue('l03', 'skull'), 'crack', -14], ...]}    // what is heard: scripts/toon_foley.py
 *   F.start, F.end             this shot's own              F.on(t, at, d = .3) 0 -> 1 from `at` over d seconds
 * It reads timeline.json (voice_assemble.py), sets window.seek, filmShots and filmReady, and shows the captions of the spoken
 * lines in ONE home, phrase by phrase, in ink or in paper by what lies behind them (a shot may say
 * caption: 'paper' | 'ink' | 0). Nothing is laid under them: keep the ground quiet there (ground's and water's `quiet`).
 */
(function (root) {
  'use strict';
  const T = root.Toon, {clamp, smooth} = T, LEAD = .13;
  // a line in phrases a viewer reads at a glance: sentence by sentence (the next one is not given away), at its punctuation, then in halves; a phrase is up to `max` characters
  // a phrase does not end on a word that leans on the next one, and starts well on one that joins
  const HANG = /\b(?:a|an|the|this|that|these|those|my|your|his|her|its|our|their|of|to|in|on|at|by|for|from|with|and|or|but|so|as|is|are|was|were|be|no|not|very|how|who|which|when|where|what|[A-Z][a-z]+ of|\w+'s)\s*$/i, LINK = /^(?:and|or|but|so|because|that|which|who|when|where|while|until|how|what|than|with|from|into|to)\b/i;
  function phrases(l, max) {
    const W = (l.words || []).map((w) => ({s: w.w, t: w.t})); if (!W.length) return [{t: l.start, s: l.text}];
    let at = 0; for (const w of W) { const i = l.text.indexOf(w.s, at); w.i = i < 0 ? at : i; at = w.i + w.s.length; }
    const cut = (a, b) => { const s = l.text.slice(W[a].i, b < W.length ? W[b].i : undefined).trim(); if (s.length <= max || b - a < 2) return [{t: W[a].t, s}]; let best = 0, k = a + 1; for (let j = a + 1; j < b; j++) { const L = l.text.slice(W[a].i, W[j].i), u = L.trim().length / s.length, v = (/[.!?;:\u2014\u3002\uff01\uff1f\uff1b\uff1a]\s*$/.test(L) ? 3 : /[,\uff0c\u3001]\s*$/.test(L) ? 2.4 : LINK.test(l.text.slice(W[j].i)) ? 1.5 : 1) - (HANG.test(L) ? 1.1 : 0) - 2.6 * Math.abs(u - .5); if (v > best) { best = v; k = j; } } return [...cut(a, k), ...cut(k, b)]; };
    const q = []; let a = 0; for (let j = 1; j <= W.length; j++) if (j === W.length || /[.!?\u3002\uff01\uff1f]['"\u2019\u201d)]*\s*$/.test(l.text.slice(W[a].i, W[j].i)) && !/\b(?:Mr|Mrs|Ms|Dr|St|B\.C|A\.D|[A-Z])\.\s*$/.test(l.text.slice(W[a].i, W[j].i))) { q.push(...cut(a, j)); a = j; } q[0].t = l.start; return q;
  }
  function film(o) {
    T.faces = o.font || '';      // the film's own faces, for scripts/toon_qa.py: a letter none of them has is drawn by some face of the machine
    const cv = o.canvas || document.querySelector('canvas'), W = cv.width, H = cv.height, u = Math.min(W, H) / 1080, tall = H > W, L = {}, F = {W, H, line: (id) => { if (!L[id]) throw new Error('Toon.film: no line "' + id + '" in timeline.json; there are ' + Object.keys(L).join(' ')); return L[id]; }, on: T.on};
    const ms = document.querySelector('meta[name="film-size"]'), size = ms ? ms.content : '1920x1080'; if (W + 'x' + H !== size) throw new Error(`Toon.film: the canvas is ${W}x${H} and the page is captured at ${size}: put <meta name="film-size" content="${W}x${H}"> in its head`);
    F.cue = (id, word, end) => { if (end > 1) throw new Error('Toon.film: F.cue(line, word, 1) is where the word ends; the ' + end + 'th time it is said is F.cue(line, "' + word + '#' + end + '")'); const l = F.line(id); let n = 0; const low = l.text.toLowerCase(), m = /^(.+)#(\d+)$/.exec(String(word)); let k = low.indexOf(String(m ? m[1] : word).toLowerCase()); if (m) { for (let i = 1; i < +m[2] && k >= 0; i++) k = low.indexOf(m[1].toLowerCase(), k + 1); word = m[1]; } if (k < 0) throw new Error('Toon.film: line ' + id + ' does not say "' + word + '": ' + l.text); const last = k + word.length; let hit = null; for (let i = 0; i < l.words.length; i++) { const w = l.words[i], j = l.text.indexOf(w.w, n), a = j < 0 ? n : j; n = a + w.w.length; if (!hit && k < n) { hit = w; if (!end) return w.t; } if (hit && last <= n) return i + 1 < l.words.length ? l.words[i + 1].t : l.end; } return l.start; };
    const cap = document.createElement('div'); cap.setAttribute('data-caption', ''); let px = (o.capSize || 56) * u; const foot = (o.capY || (tall ? .656 : .979)) * H;      // the skill's one home (references/captions.md): its last line ends here
    Object.assign(cap.style, {position: 'absolute', left: W * (tall ? .176 : .15) + 'px', width: W * (tall ? .648 : .70) + 'px', top: foot + 'px', transform: 'translateY(-100%)', textAlign: 'center', whiteSpace: 'pre-line', textWrap: 'balance', font: `700 ${px}px/1.18 ${o.font || 'sans-serif'}`, letterSpacing: o.capSpacing || 'normal'}); document.body.style.margin = 0; document.body.appendChild(cap);
    let shots = [], cues = [];
    const shotAt = (t) => { let k = 0; for (let i = 0; i < shots.length; i++) if (t >= shots[i].start - 1e-6) k = i; return shots[k]; };
    const paint = (s, t) => { F.start = s.start; F.end = s.end; F.id = s.id; T.year = s.year == null ? o.year : s.year; T.where = s.where || o.where; T.home = s.caption === 0 ? null : [W * (tall ? .176 : .15), foot - px * 2.36, W * (tall ? .824 : .85), foot]; s.draw(t, F); if (o.after) o.after(t, F); };
    const seek = (t) => { const s = shotAt(t), c = cues.find((q) => t >= q.a && t < q.b), dark = c && s.caption !== 0 && (s.caption ? s.caption === 'paper' : tone(s, c)); paint(s, t); cap.textContent = c && s.caption !== 0 ? c.s : ''; if (c) { cap.dataset.on = dark ? 'paper' : 'ink'; cap.style.color = dark ? '#fdf8ec' : T.INK; const e = dark ? 'rgba(18,16,24,.80)' : 'rgba(253,249,238,.92)', r = (px * .035).toFixed(1); cap.style.textShadow = [[1, 1], [-1, 1], [1, -1], [-1, -1], [0, 1.4], [0, -1.4], [1.4, 0], [-1.4, 0]].map(([x, y]) => `${x * r}px ${y * r}px 0 ${e}`).join(','); cap.style.opacity = Math.min(clamp((t - c.a) / .08 + .2), 1); } };
    // ink or paper: how light the caption's home is in the middle of the shot, and under this caption when that is clearly otherwise: a shot that goes dark takes its last
    // words with it. Asked when a caption is first drawn, not for every shot as the page opens: a film of 143 shots took half a minute to open
    const light = (s, t) => { paint(s, t); const h = Math.round(px * 1.6), y = Math.round(foot - h), d = cv.getContext('2d').getImageData(Math.round(W * .2), clamp(y, 0, H - h), Math.round(W * .6), h).data; let v = 0, n = 0; for (let i = 0; i < d.length; i += 4 * 37) { v += .2126 * d[i] + .7152 * d[i + 1] + .0722 * d[i + 2]; n++; } return v / n; };
    const tone = (s, c) => { if (T.dry) return false; if (s.lit == null) s.lit = light(s, s.start + (s.end - s.start) * .6); const k = c.lit || (c.lit = {}); if (k[s.id] == null) k[s.id] = light(s, (Math.max(c.a, s.start) + Math.min(c.b, s.end)) / 2); const dark = s.lit < 118; return dark ? k[s.id] < 146 : k[s.id] < 90; };
    // what scripts/toon_qa.py asks: where the caption's words are now and, when the frame is drawn, how much of the ground there is another tone
    T.caption = (drawn) => { if (!cap.textContent) return null; const r = document.createRange(); r.selectNodeContents(cap); const q = [...r.getClientRects()], c = cv.getBoundingClientRect(), k = W / c.width; if (!q.length) return null; const box = [Math.min(...q.map((b) => b.left)) - c.left, Math.min(...q.map((b) => b.top)) - c.top, Math.max(...q.map((b) => b.right)) - c.left, Math.max(...q.map((b) => b.bottom)) - c.top].map((v) => Math.round(v * k)), out = {s: cap.textContent, box, lines: q.map((b) => [b.left - c.left, b.top - c.top + b.height * .2, b.right - c.left, b.bottom - c.top - b.height * .2].map((v) => Math.round(v * k)))};      // lines: each as high as its letters
      // each line of it, against every stroke drawn over the picture: does the stroke enter the letters?
      const S = T.stage && T.stage.strokes || [], enters = (a, b, r) => { let u = 0, v = 1; const d = [b[0] - a[0], b[1] - a[1]]; for (const [p, w] of [[-d[0], a[0] - r[0]], [d[0], r[2] - a[0]], [-d[1], a[1] - r[1]], [d[1], r[3] - a[1]]]) { if (!p) { if (w < 0) return false; } else if (p < 0) u = Math.max(u, w / p); else v = Math.min(v, w / p); } return u <= v; };
      out.touch = q.some((b) => { const e = (b.bottom - b.top) * .18, l = [(b.left - c.left) * k, (b.top - c.top + e) * k, (b.right - c.left) * k, (b.bottom - c.top - e) * k]; return S.some(([a, z]) => enters(a, z, l)); });
      if (drawn) { const x = clamp(box[0], 0, W - 2), y = clamp(box[1], 0, H - 2), d = cv.getContext('2d').getImageData(x, y, Math.max(1, Math.min(W, box[2]) - x), Math.max(1, Math.min(H, box[3]) - y)).data, v = []; for (let i = 0; i < d.length; i += 4 * 11) v.push(.2126 * d[i] + .7152 * d[i + 1] + .0722 * d[i + 2]); const m = [...v].sort((a, b) => a - b)[v.length >> 1]; out.other = v.filter((l) => Math.abs(l - m) > 46).length / v.length; out.lit = Math.round(m); out.on = cap.dataset.on; } return out; };
    root.seek = seek;
    root.filmReady = (async () => {
      const tl = o.timeline || await (await fetch('timeline.json')).json(); for (const l of tl.lines) L[l.id] = l; F.duration = tl.duration;
      const fam = (o.font || '').split(',').map((f) => f.trim()).filter((f) => f && !/^(sans-serif|serif)$/.test(f)); for (const f of fam) await document.fonts.load(`700 40px ${f}`, 'Aa0' + tl.lines.map((l) => l.text).join('').slice(0, 400)); await document.fonts.ready; if (o.ready) await o.ready(F);
      shots = o.shots.map((s) => { const f = s.from == null ? 0 : s.from, t = typeof f === 'number' ? f : Array.isArray(f) ? F.cue(f[0], f[1]) - LEAD + (f[2] || 0) : F.line(f).start - LEAD; return Object.assign({}, s, {start: Math.max(0, t)}); }); shots[0].start = 0; shots.forEach((s, i) => { s.end = i + 1 < shots.length ? shots[i + 1].start : tl.duration; if (s.end <= s.start) throw new Error('Toon.film: shot ' + s.id + ' ends before it begins: is the order of `from` right?'); });
      const max = o.capMax || (tl.lines.some((l) => /[\u3040-\u9fff]/.test(l.text)) ? (tall ? 13 : 20) : tall ? 40 : 46); cues = []; for (const l of tl.lines) { const q = phrases(l, max); q.forEach((c, i) => cues.push({s: c.s.replace(/[,\uff0c\u3002\u3001;\uff1b:\uff1a]$/, '').replace(/([^.])\.$/, '$1'), a: c.t - (i ? .02 : .06), b: i + 1 < q.length ? q[i + 1].t - .02 : l.end + .25})); } cues.forEach((c, i) => { if (cues[i + 1]) c.b = Math.min(c.b, cues[i + 1].a); });
      // the words change with the picture: a caption about to end or to begin at a cut does it on the cut, not some frames into the new shot
      for (const {start: k} of shots.slice(1)) for (const c of cues) { if (c.a > k - .02 && c.a < k + .22) c.a = k; else if (c.a < k && c.b > k && c.b < k + .3) c.b = k; }
      if (!o.capSize && cues.length) {      // 56 is what most letters need to read on a phone; a face that is small for its size (round ones are) gets more, until this film's own words are as tall
        const g = document.createElement('canvas').getContext('2d'); g.font = `700 100px ${o.font || 'sans-serif'}`; const ink = cues.map((c) => { const m = g.measureText(c.s); return m.actualBoundingBoxAscent + m.actualBoundingBoxDescent; }).sort((a, b) => a - b)[cues.length >> 1];
        px = u * clamp(52 / (ink / 100), 56, 72); cap.style.fontSize = px + 'px'; }
      root.filmShots = shots.map((s) => ({id: s.id, start: s.start, end: s.end})); root.filmSounds = {shots: shots.map((s) => ({start: s.start, end: s.end, bed: s.bed || null, floor: s.floor || null})), cues: shots.flatMap((s) => { if (!s.sounds) return []; F.start = s.start; F.end = s.end; return s.sounds(F); }).concat(o.sounds ? o.sounds(F) : [])}; return 'ok';
    })();
    return F;
  }
  T.film = film; T.phrases = phrases;
})(typeof window !== 'undefined' ? window : globalThis);
