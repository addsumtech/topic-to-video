/* uikit.js — a cursor or the film's figure ACTS on a real app screen: the screen is the product's own markup,
 * laid out live (hidden) in the page so every element can be measured each frame, and painted onto the canvas a
 * device or the frame shows (Stage3D.screen). A cursor glides to a button, hovers (the site's own :hover look), presses
 * it, and the page really changes; a figure (lit 3D: the subject's own character or one designed for this film, never
 * a stock one) hops onto an element's top edge, rides it while it moves, stomps it as a click. Every frame is a pure
 * function of t (no clock, no timers, no Math.random).
 *
 *   <script src="stage3d.js"></script><script src="uikit.js"></script>   (+ sysui/macos.js for a Mac's desktop)
 *   const cur = await UIKit.cursors('cursors/');          // the Mac's own pointers: python3 scripts/macos_cursors.py <dir>
 *   const s = await UIKit.surface({html, css, size: [1512, 982], scale: 2});   // s.canvas -> st.laptop(s.canvas, ...)
 *   const ui = UIKit.timeline(s, {cursors: cur, start: [1200, 700]});
 *   ui.attach(st, lp);                                    // or ui.view2d({width: 1920, height: 1080}) for full frame
 *   ui.move('#kinds [data-kind=drawn]', 1.0, 1.7);        // eased approach; the pointer turns into the hand over it
 *   ui.click('#kinds [data-kind=drawn]', 1.9, {then: () => ui.attr('#kinds [data-kind=drawn]', 'aria-pressed', 'true')});
 *                                                         // {down: {filter: 'brightness(.5)'}}: the app's own pressed look
 *   ui.type('#q', 'chalk', 2.6, 9);                       // a real caret; the pointer hides while typing (macOS)
 *   ui.drag('.file', '.folder', 4.0, 4.8);                // the item lifted, following the closed hand
 *   const fig = ui.character(figure, {width: 64});      // the film's own figure (st.inflate group or any Object3D)
 *   fig.stand('.mac-dock', 0); fig.hopTo('.mac-tile[data-app=browser]', 1.4, 1.9); fig.press('.mac-tile[data-app=browser]', 2.3, {then});
 *   window.seek = async (t) => { await ui.seek(t); st.render(path(t)); };
 *   UIKit.pointer(layer, cur, 'pointinghand', xy, {scale, press})  // a pointer over a SCREENSHOT (no element to aim at):
 *                                                         // aim at a point measured in its pixels; presses are checked
 *
 * The screen's own CSS states are real: `:hover`, `:active`, `:focus`, `:focus-within` are rewritten to attributes the
 * timeline sets (data-hover on the element under the pointer and its ancestors, data-active while pressed, data-focus on
 * the last clicked control), so a button turns the colour its site gives it. Transitions are off (a frame is a pure
 * function of t). A target is an element, a selector (in the screen), or a function returning one (a morph clone).
 * State a click or a keystroke sets goes through ui.attr / ui.cls / ui.style / ui.text / ui.html: each frame starts from
 * the screen as first laid out and replays every action up to t, so seeking anywhere, in any order, gives one picture.
 */
(function (root) {
  'use strict';
  var clamp01 = function (x) { return x < 0 ? 0 : x > 1 ? 1 : x; };
  var lerp = function (a, b, k) { return a + (b - a) * k; };
  var smooth = function (x) { x = clamp01(x); return x * x * x * (x * (x * 6 - 15) + 10); };
  // a hand's reach: fast out, a long settle onto the target, no overshoot (minimum-jerk on front-loaded time)
  var reach = function (u) { return smooth(1 - Math.pow(1 - clamp01(u), 1.6)); };
  var S3 = function () { if (!root.Stage3D) throw new Error('uikit: load stage3d.js before uikit.js'); return root.Stage3D; };

  // ---- the Mac's pointers --------------------------------------------------------------------------------------
  // cursors.json + PNGs written by scripts/macos_cursors.py from this Mac's own cursors (NSCursor.arrow and the system's
  // vector cursor PDFs with their shadows): size and hot spot in points (= CSS px of the screen's layout), at 8x.
  function cursors(dir) {
    dir = dir || 'cursors/'; if (!/\/$/.test(dir)) dir += '/';
    return fetch(dir + 'cursors.json').then(function (r) {
      if (!r.ok) throw new Error('UIKit.cursors: no ' + dir + 'cursors.json (python3 scripts/macos_cursors.py <film_dir>)');
      return r.json();
    }).then(function (meta) {
      var out = {}, jobs = [];
      ['arrow', 'pointinghand', 'ibeam', 'openhand', 'closedhand'].forEach(function (k) {
        if (!meta[k]) throw new Error('UIKit.cursors: cursors.json has no "' + k + '"');
        var im = new Image(); im.src = dir + k + '.png';
        jobs.push(im.decode().then(function () { out[k] = {img: im, size: meta[k].size, hot: meta[k].hot}; },
          function () { throw new Error('UIKit.cursors: cannot load ' + dir + k + '.png'); }));
      });
      return Promise.all(jobs).then(function () { return out; });
    });
  }
  // the same pointer in a colour (an agent's cursor): black ink -> the colour, white stays white, the shadow stays
  var tinted = new WeakMap();
  function tint(c, color) {
    var m = tinted.get(c.img) || {}; if (m[color]) return m[color];
    var cv = document.createElement('canvas'); cv.width = c.img.naturalWidth; cv.height = c.img.naturalHeight;
    var g = cv.getContext('2d', {willReadFrequently: true}); g.drawImage(c.img, 0, 0);
    var d = g.getImageData(0, 0, cv.width, cv.height), p = d.data;
    g.fillStyle = color; g.fillRect(0, 0, 1, 1); var q = g.getImageData(0, 0, 1, 1).data;
    for (var i = 0; i < p.length; i += 4) {
      if (p[i + 3] < 160) continue;                       // the soft shadow keeps its grey
      var L = (p[i] + p[i + 1] + p[i + 2]) / 765;
      p[i] = lerp(q[0], 255, L); p[i + 1] = lerp(q[1], 255, L); p[i + 2] = lerp(q[2], 255, L);
    }
    g.putImageData(d, 0, 0); m[color] = {img: cv, size: c.size, hot: c.hot}; tinted.set(c.img, m); return m[color];
  }

  // ---- the screen: live markup, measured, painted ----------------------------------------------------------------
  var STATE_CSS = '*,*::before,*::after{transition:none!important;animation:none!important;caret-color:transparent!important}';
  function stateCss(css) {
    return STATE_CSS + (css || '')
      .replace(/:focus-within\b/g, ':has([data-focus])').replace(/:focus-visible\b/g, '[data-focus-visible]')
      .replace(/:focus\b/g, '[data-focus]').replace(/:hover\b/g, '[data-hover]').replace(/:active\b/g, '[data-active]');
  }
  // o: {html, css, size: [w, h] (layout CSS px), scale (canvas px per layout px, 2), fonts {family: url}, name}
  function surface(o) {
    if (!o || !o.html || !o.size) throw new Error('UIKit.surface: give {html, size: [w, h]} (and css, scale, fonts)');
    var w = o.size[0], h = o.size[1], k = o.scale || 2, css = stateCss(o.css);
    var canvas = document.createElement('canvas'); canvas.width = Math.round(w * k); canvas.height = Math.round(h * k);
    // laid out off the page (left -30000) at the screen's own size: measured, never seen
    var host = document.createElement('div');
    host.style.cssText = 'position:fixed;left:-30000px;top:0;width:' + w + 'px;height:' + (2 * h) + 'px;contain:layout';   // pointer-events stay: the screen's own decide what is under the pointer
    document.body.appendChild(host);
    var sh = host.attachShadow({mode: 'open'});
    var box = 'width:' + w + 'px;height:' + h + 'px;overflow:hidden;position:relative;margin:0';
    sh.innerHTML = '<style>:host{all:initial}' + css + '</style><div id="r" style="' + box + '">' + o.html + '</div>'
      + '<div id="x" style="' + box + '"></div>';
    var faces = '';
    Object.keys(o.fonts || {}).forEach(function (f) { faces += '@font-face{font-family:"' + f + '";src:url("' + o.fonts[f] + '");font-weight:100 900}'; });
    if (faces) { var st = document.createElement('style'); st.textContent = faces; document.head.appendChild(st); }
    var s = {
      canvas: canvas, size: [w, h], scale: k, css: css, fonts: o.fonts, name: o.name || 'uikit',
      root: sh.getElementById('r'),
      scratch: sh.getElementById('x'),       // laid out like the screen, never painted: morph states, measuring
      q: function (sel) {
        if (typeof sel === 'function') sel = sel();
        if (sel && sel.nodeType === 1) return sel;
        var el = s.root.querySelector(sel);
        if (!el) throw new Error('UIKit: no element "' + sel + '" in the screen ' + s.name);
        return el;
      },
      // an element's box now (layout px, transforms included: a moving element is measured where it is drawn)
      rect: function (sel) {
        var r = s.q(sel).getBoundingClientRect(), b = s.root.getBoundingClientRect();
        return {x: r.left - b.left, y: r.top - b.top, w: r.width, h: r.height};
      },
      at: function (sel, ax, ay) {
        var r = s.rect(sel); return [r.x + r.w * (ax == null ? 0.5 : ax), r.y + r.h * (ay == null ? 0.5 : ay)];
      },
      settle: function () {
        var ims = s.root.querySelectorAll('img'), jobs = [];
        for (var i = 0; i < ims.length; i++) if (!ims[i].complete) jobs.push(ims[i].decode().catch(function () {}));
        return Promise.all(jobs);
      },
      // the live markup -> the canvas (cached per state by Stage3D.screen), then `over(g)` draws on top in layout px
      paint: function (over) {
        return S3().screen(canvas, s.root.innerHTML, {size: [w, h], css: css, fonts: o.fonts, name: s.name}).then(function () {
          if (!over) return canvas;
          var g = canvas.getContext('2d'); g.save(); g.setTransform(k, 0, 0, k, 0, 0); over(g); g.restore(); return canvas;
        });
      },
    };
    // painted once now: the canvas then knows its layout size (st.screenPoint / frameRegion read it before any seek)
    return Promise.all([document.fonts.ready, s.settle()]).then(function () { return s.paint(); }).then(function () { return s; });
  }

  // ---- the timeline ---------------------------------------------------------------------------------------------
  // o: {cursors (UIKit.cursors), start: [x, y] layout px or a target, agent: {color, label} (an agent's cursor), hide}
  function timeline(s, o) {
    o = o || {};
    var acts = [], hooks = [], chars = [], touched = [], view = null;
    var ui = {surface: s};

    // -- state each frame starts from: every change goes through here and is undone before the next frame
    function touch(el, kind, name) {
      for (var i = 0; i < touched.length; i++) { var e = touched[i]; if (e.el === el && e.kind === kind && e.name === name) return; }
      var v = kind === 'attr' ? el.getAttribute(name) : kind === 'style' ? el.style.getPropertyValue(name)
        : Array.prototype.slice.call(el.childNodes);
      touched.push({el: el, kind: kind, name: name, v: v});
    }
    function reset() {
      for (var i = touched.length - 1; i >= 0; i--) {
        var e = touched[i];
        if (e.kind === 'attr') { if (e.v == null) e.el.removeAttribute(e.name); else e.el.setAttribute(e.name, e.v); }
        else if (e.kind === 'style') e.el.style.setProperty(e.name, e.v);
        else e.el.replaceChildren.apply(e.el, e.v);
      }
      touched = [];
    }
    ui.attr = function (sel, name, v) { var el = s.q(sel); touch(el, 'attr', name); if (v == null) el.removeAttribute(name); else el.setAttribute(name, String(v)); };
    ui.cls = function (sel, name, on) { var el = s.q(sel); touch(el, 'attr', 'class'); el.classList.toggle(name, on !== false); };
    ui.style = function (sel, prop, v) { var el = s.q(sel); touch(el, 'style', prop); el.style.setProperty(prop, v); };
    ui.text = function (sel, text) { var el = s.q(sel); touch(el, 'kids'); el.textContent = text; };
    ui.html = function (sel, html) { var el = s.q(sel); touch(el, 'kids'); el.innerHTML = html; };
    // move an element by (dx, dy) on top of whatever moved it already this frame (a hook, a press): CSS `translate`
    var nudge = function (sel, dx, dy) {
      var el = s.q(sel), v = (el.style.translate || '0px 0px').split(/\s+/).map(parseFloat);
      ui.style(el, 'translate', ((v[0] || 0) + dx).toFixed(2) + 'px ' + ((v[1] || 0) + dy).toFixed(2) + 'px');
    };
    ui.hook = function (fn) { hooks.push(fn); return ui; };     // fn(t) each frame before the actions (Moments.morph.draw)

    // -- where the screen is seen: on a device in a 3D stage, or as the frame itself
    ui.attach = function (st, dev) {
      view = {st: st, dev: dev,
        world: function (x, y) { return st.screenPoint(dev, x, y); },
        frame: function (x, y) { return st.toScreen(st.screenPoint(dev, x, y).pos); },
        size: [st.renderer.domElement.clientWidth || st.renderer.domElement.width, st.renderer.domElement.clientHeight || st.renderer.domElement.height],
        done: function () { dev.userData.refresh(); }};
      return ui;
    };
    // full frame: the screen drawn by the page into a 2D canvas, `zoom` x about the layout point (cx, cy)
    ui.view2d = function (vo) {
      var W = vo.width || 1920, H = vo.height || 1080, cam = {cx: s.size[0] / 2, cy: s.size[1] / 2, zoom: W / s.size[0]};
      view = {cam: cam, size: [W, H],
        frame: function (x, y) { return [W / 2 + (x - cam.cx) * cam.zoom, H / 2 + (y - cam.cy) * cam.zoom, 1]; },
        set: function (c) { if (c.cx != null) cam.cx = c.cx; if (c.cy != null) cam.cy = c.cy; if (c.zoom) cam.zoom = c.zoom;
          if (cam.zoom * s.size[0] < W - 0.5 || cam.zoom * s.size[1] < H - 0.5) throw new Error('UIKit.view2d: zoom ' + cam.zoom + ' leaves the frame larger than the screen');
          if (cam.zoom > s.scale + 1e-6) throw new Error('UIKit.view2d: zoom ' + cam.zoom + ' draws the screen past its pixels (scale ' + s.scale + ')');
          var hw = W / 2 / cam.zoom, hh = H / 2 / cam.zoom;      // the view stays on the screen
          cam.cx = Math.min(s.size[0] - hw, Math.max(hw, cam.cx)); cam.cy = Math.min(s.size[1] - hh, Math.max(hh, cam.cy)); },
        draw: function (g) {
          var sw = W / cam.zoom, sh = H / cam.zoom, k = s.scale;
          g.imageSmoothingQuality = 'high';
          g.drawImage(s.canvas, (cam.cx - sw / 2) * k, (cam.cy - sh / 2) * k, sw * k, sh * k, 0, 0, W, H); },
        done: function () {}};
      return view;
    };

    // -- the cursor's path: a list of legs; each leg's ends are measured NOW, so a moving target is followed
    var anchor = function (tg, at) { return Array.isArray(tg) ? tg.slice() : s.at(tg, at ? at[0] : 0.5, at ? at[1] : 0.5); };   // [x, y]: a point
    // A leg AIMS at its target as it is now (a hand follows a moving button) and then RESTS where it arrived: a mouse
    // does not ride the element away (a sent bubble flies off from under a still pointer). The rest point is the
    // target's place at the leg's end, measured once on the screen's state at that time (ui.seek primes it).
    var legs = [], primed = false;      // {t0, t1, to: target, at, arc, drag?, rest}
    function cursorAt(t) {
      var p = Array.isArray(o.start) ? o.start.slice() : o.start ? (o.startAt || anchor(o.start)) : [s.size[0] * 0.6, s.size[1] * 0.7];
      for (var i = 0; i < legs.length; i++) {
        var L = legs[i]; if (t < L.t0) break;
        var q = t >= L.t1 && L.rest ? L.rest : anchor(L.to, L.at);
        if (t >= L.t1) { p = q; continue; }
        var u = (t - L.t0) / (L.t1 - L.t0), e = reach(u), dx = q[0] - p[0], dy = q[1] - p[1], d = Math.hypot(dx, dy);
        // a slight bow, as a wrist turns: perpendicular, toward the top of the screen
        var nx = d ? -dy / d : 0, ny = d ? dx / d : 0; if (ny > 0) { nx = -nx; ny = -ny; }
        var bow = (L.arc == null ? 0.06 : L.arc) * d * Math.sin(Math.PI * e);
        return [p[0] + dx * e + nx * bow, p[1] + dy * e + ny * bow];
      }
      return p;
    }
    ui.cursorAt = cursorAt;
    ui.move = function (to, t0, t1, mo) {
      mo = mo || {}; if (!(t1 > t0)) throw new Error('ui.move: t1 must be after t0');
      legs.push({t0: t0, t1: t1, to: to, at: mo.at, arc: mo.arc}); legs.sort(function (a, b) { return a.t0 - b.t0; }); primed = false; return ui;
    };
    // the point the camera should look at: the cursor a little earlier, averaged (the cursor leads, the camera follows)
    ui.follow = function (t, fo) {
      // a smooth (raised-cosine) average over `window` s centred `lag` s back: the camera starts after the cursor and
      // lands after it, never jerks with it
      fo = fo || {}; var lag = fo.lag == null ? 0.3 : fo.lag, win = fo.window == null ? 0.9 : fo.window, n = 19, x = 0, y = 0, sw = 0;
      for (var i = 0; i < n; i++) { var u = i / (n - 1), wt = 1 - Math.cos(2 * Math.PI * (i + 1) / (n + 1)), p = cursorAt(t - lag + win * (u - 0.5));
        x += wt * p[0]; y += wt * p[1]; sw += wt; }
      return [x / sw, y / sw];
    };

    // -- actions on the screen (each: when it acts, what it does to the DOM, what it draws)
    var PRESS = 0.11, RELEASE = 0.2;
    function pressAmount(t, at) { if (t < at || t > at + PRESS + RELEASE) return 0; return t < at + PRESS ? smooth((t - at) / 0.05) : 1 - smooth((t - at - PRESS) / RELEASE); }
    function chainAttr(el, name) { for (var e = el; e && e !== s.root; e = e.parentElement) ui.attr(e, name, ''); }
    var FOCUSABLE = /^(INPUT|TEXTAREA|SELECT|BUTTON|A)$/;
    ui.click = function (tg, t, co) {
      co = co || {};
      acts.push({t: t, kind: 'click', tg: tg, apply: function (now) {
        if (now < t) return;
        var el = s.q(tg), down = now < t + PRESS;
        if (down) chainAttr(el, 'data-active');
        if (down && co.down) Object.keys(co.down).forEach(function (k) { ui.style(el, k, co.down[k]); });   // the app's own pressed look
        var pr = pressAmount(now, t) * (co.press == null ? 0.03 : co.press);
        if (pr > 0) ui.style(el, 'scale', String(1 - pr));
        if (co.then) co.then(now - t);
      }, focus: co.focus !== false && function () { var el = s.q(tg); return FOCUSABLE.test(el.tagName) || el.isContentEditable ? el : null; },
        ripple: co.ripple});
      acts.sort(function (a, b) { return a.t - b.t; }); return ui;
    };
    // type `text` into an input (its value attribute) or any element (its text), `cps` keys a second at a human
    // rhythm (seeded jitter); then(n) for the state each keystroke shows (a list filtering as the site does)
    ui.type = function (tg, text, t0, cps, yo) {
      yo = yo || {}; cps = cps || 9; var rnd = S3().rng(yo.seed || 7), at = [t0], i;
      for (i = 1; i < text.length; i++) at.push(at[i - 1] + (0.65 + 0.7 * rnd()) / cps + (text[i - 1] === ' ' ? 0.6 / cps : 0));
      var a = {t: t0, kind: 'type', tg: tg, keys: at, text: text, end: at[at.length - 1], apply: function (now) {
        if (now < t0) return;
        var n = 0; while (n < at.length && now >= at[n]) n++;
        var el = s.q(tg), v = text.slice(0, n);
        if (/^(INPUT|TEXTAREA)$/.test(el.tagName)) ui.attr(el, 'value', v); else ui.text(el, v);
        ui.attr(el, 'data-focus', '');
        if (yo.then) yo.then(n, now);
      }};
      acts.push(a); acts.sort(function (p, q) { return p.t - q.t; }); return ui;
    };
    // press on `tg`, carry it to `to` (a target, or [x, y]) and let go; the item rides lifted under the pointer
    ui.drag = function (tg, to, t0, t1, dro) {
      dro = dro || {};
      legs.push({t0: t0, t1: t1, to: to, at: dro.at, arc: 0.03, drag: true}); legs.sort(function (a, b) { return a.t0 - b.t0; }); primed = false;
      acts.push({t: t0, kind: 'drag', tg: tg, t1: t1, apply: function (now) {
        if (now < t0) return;
        var el = s.q(tg);
        if (now < t1 + 0.18) {
          // where the pointer is now, against where it took the item: the item follows that offset, lifted
          var c = cursorAt(Math.min(now, t1)), g = cursorAt(t0), lift = smooth((now - t0) / 0.12) * (1 - smooth((now - t1) / 0.18));
          nudge(el, c[0] - g[0], c[1] - g[1]);
          ui.style(el, 'scale', String(1 + 0.04 * lift));
          ui.style(el, 'box-shadow', '0 ' + (14 * lift).toFixed(1) + 'px ' + (30 * lift).toFixed(1) + 'px rgba(0,0,0,' + (0.22 * lift).toFixed(3) + ')');
          ui.style(el, 'position', getComputedStyle(el).position === 'static' ? 'relative' : getComputedStyle(el).position);
          ui.style(el, 'z-index', '50');
        }
        if (now >= t1 && dro.then) dro.then(now - t1);
      }});
      acts.sort(function (a, b) { return a.t - b.t; }); return ui;
    };

    // which pointer the Mac shows at a point: the screen's own CSS cursor of what is under it, an I-beam over
    // selectable text and text fields (as a browser does), the closed hand while dragging what CSS calls grab
    function hit(x, y) {
      var best = null, b = s.root.getBoundingClientRect();
      (function walk(el) {
        for (var c = el.firstElementChild; c; c = c.nextElementSibling) {
          var cs = getComputedStyle(c);
          if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity < 0.05 || cs.pointerEvents === 'none') continue;
          var r = c.getBoundingClientRect();
          if (x >= r.left - b.left && x <= r.right - b.left && y >= r.top - b.top && y <= r.bottom - b.top) best = c;
          walk(c);
        }
      })(s.root);
      return best;
    }
    function overText(el, x, y) {
      var b = s.root.getBoundingClientRect();
      for (var n = el.firstChild; n; n = n.nextSibling) {
        if (n.nodeType !== 3 || !n.textContent.trim()) continue;
        var rg = document.createRange(); rg.selectNodeContents(n); var rs = rg.getClientRects();
        for (var i = 0; i < rs.length; i++) if (x >= rs[i].left - b.left && x <= rs[i].right - b.left && y >= rs[i].top - b.top && y <= rs[i].bottom - b.top) return true;
      }
      return false;
    }
    function pointerKind(el, x, y) {
      if (!el) return 'arrow';
      var c = getComputedStyle(el).cursor;
      if (c === 'pointer') return 'pointinghand';
      if (c === 'text' || c === 'vertical-text') return 'ibeam';
      if (c === 'grab') return 'openhand';
      if (c === 'grabbing') return 'closedhand';
      if (c === 'auto') {
        if (/^(INPUT|TEXTAREA)$/.test(el.tagName) && !/^(button|submit|checkbox|radio|range|color|file)$/.test(el.type)) return 'ibeam';
        if (el.isContentEditable) return 'ibeam';
        if (getComputedStyle(el).userSelect !== 'none' && overText(el, x, y)) return 'ibeam';
      }
      return 'arrow';
    }

    // -- a figure that stands on, hops between, rides and presses elements of the screen. It is whatever the FILM
    // supplies: the subject's own character (a brand's mascot, the product's icon as a body) or one designed for this
    // film; never a stock one. An st.inflate group keeps its eyes and squashes its body; any other Object3D is taken
    // as built, standing on its own y = 0 (its feet), facing +z.
    ui.character = function (group, co) {
      co = co || {};
      if (!view || !view.st) throw new Error('ui.character: attach the screen to a device first (ui.attach(st, device))');
      var dims = null, back0;
      var measure = function () {      // on first use: an st.inflate group knows its size only once it has loaded
        if (dims) return;
        dims = group.userData.size;
        if (dims) { back0 = (co.back == null ? 0.3 : co.back) * dims[0] / 2; return; }      // inflate's back dome
        var T0 = view.st.THREE, keep = [group.position.clone(), group.quaternion.clone(), group.scale.clone()];
        group.position.set(0, 0, 0); group.quaternion.identity(); group.scale.set(1, 1, 1); group.updateMatrixWorld(true);
        var bb = new T0.Box3().setFromObject(group);
        group.position.copy(keep[0]); group.quaternion.copy(keep[1]); group.scale.copy(keep[2]);
        if (bb.isEmpty()) throw new Error('ui.character: the figure has no geometry');
        dims = [bb.max.x - bb.min.x, bb.max.y - bb.min.y]; back0 = -bb.min.z;
        if (Math.abs(bb.min.y) > 0.02 * dims[1]) throw new Error('ui.character: stand the figure on its own y = 0 (its lowest point is at ' + bb.min.y.toFixed(3) + ')');
      };
      var segs = [], wpx = co.width || 64, squash = co.squash == null ? 0.16 : co.squash;
      if (squash > 0.3) throw new Error('ui.character: squash ' + squash + ' flattens the body (0.3 at most; volume is kept)');
      var blinkAt = [], rnd = S3().rng(co.seed || 11); for (var bt = 0.8 + rnd() * 1.5; bt < 600; bt += 2.4 + rnd() * 2.2) blinkAt.push(bt);
      var ch = {group: group, width: wpx};
      ch.stand = function (tg, t, so) { segs.push({t0: t, t1: t, kind: 'stand', to: tg, at: (so && so.at) || 0.5}); sortS(); return ch; };
      // a hop from where it stands to the top edge of `tg`: anticipation, an arc, a volume-keeping landing
      ch.hopTo = function (tg, t0, t1, ho) {
        ho = ho || {}; if (!(t1 > t0)) throw new Error('char.hopTo: t1 must be after t0');
        segs.push({t0: t0, t1: t1, kind: 'hop', to: tg, at: ho.at || 0.5, height: ho.height}); sortS(); return ch;
      };
      // a stomp on what it stands on, as a click: crouch, a small jump, the landing presses the element at `t`
      ch.press = function (tg, t, po) {
        po = po || {};
        segs.push({t0: t - 0.34, t1: t + 0.3, kind: 'press', to: tg, at: po.at || 0.5, hit: t}); sortS();
        acts.push({t: t, kind: 'stomp', tg: tg, apply: function (now) {
          if (now < t) return;
          var el = s.q(tg); if (now < t + PRESS) { chainAttr(el, 'data-active'); if (po.down) Object.keys(po.down).forEach(function (k) { ui.style(el, k, po.down[k]); }); }
          var pr = pressAmount(now, t);
          if (pr > 0) { nudge(el, 0, 2 * pr); ui.style(el, 'scale', String(1 - 0.03 * pr)); }
          if (po.then) po.then(now - t);
        }});
        acts.sort(function (a, b) { return a.t - b.t; }); return ch;
      };
      // carry `item` (an element of the screen) on its head while it hops to `to`; then(dt) after it is set down
      ch.carry = function (item, to, t0, t1, co2) {
        co2 = co2 || {};
        ch.hopTo(to, t0 + 0.25, t1 - 0.2, co2);
        acts.push({t: t0, kind: 'carry', tg: item, apply: function (now) {
          if (now < t0) return;
          var el = s.q(item);
          if (now < t1) {
            var r = s.rect(el), p = ch.pose(now), head = [p.x, p.y - p.h - 4];
            var k = smooth((now - t0) / 0.25) * (1 - smooth((now - (t1 - 0.2)) / 0.2));
            var dx = (head[0] - (r.x + r.w / 2)) * k, dy = (head[1] - (r.y + r.h)) * k;
            nudge(el, dx, dy);
            ui.style(el, 'position', getComputedStyle(el).position === 'static' ? 'relative' : getComputedStyle(el).position);
            ui.style(el, 'z-index', '50');
          }
          if (now >= t1 && co2.then) co2.then(now - t1);
        }});
        acts.sort(function (a, b) { return a.t - b.t; }); return ch;
      };
      function sortS() { segs.sort(function (a, b) { return a.t0 - b.t0; }); }
      var foot = function (tg, at) { var r = s.rect(tg); return [r.x + r.w * at, r.y]; };
      var H = function () { measure(); return wpx * dims[1] / dims[0]; };
      // its pose at t, in layout px: feet (x, y), body height h, squash, a turn toward where it goes, where it looks
      ch.pose = function (t) {
        if (!segs.length || t < segs[0].t0) throw new Error('char: nothing places it before ' + (segs.length ? segs[0].t0 : '?') + ' s (char.stand(target, t))');
        var cur = null, i;
        for (i = 0; i < segs.length && segs[i].t0 <= t; i++) cur = i;
        var g = segs[cur], h = H(), p = {x: 0, y: 0, h: h, sx: 1, sy: 1, turn: 0, lx: 0, ly: 0.2, air: 0};
        var on = function (k) { for (var j = k; j >= 0; j--) if (segs[j].kind !== 'press') return segs[j]; return segs[0]; };
        if (g.kind === 'hop' && t < g.t1) {
          var from = on(cur - 1), A = foot(from.to, from.at), B = foot(g.to, g.at);
          var u = (t - g.t0) / (g.t1 - g.t0), hp = S3().hop(u, {height: 1, squash: squash, stretch: 0.08, antic: 0.22, land: 0.18});
          var ua = clamp01((u - 0.22) / 0.6), e = smooth(ua), lift = (g.height || h * 0.9) + 0.35 * Math.abs(B[1] - A[1]);
          p.x = lerp(A[0], B[0], e); p.gy = lerp(A[1], B[1], e); p.y = p.gy - lift * hp.y; p.sx = hp.sx; p.sy = hp.sy; p.air = hp.y;
          p.turn = 0.38 * Math.sign(B[0] - A[0]) * Math.sin(Math.PI * clamp01(u * 1.1)) * Math.min(1, Math.abs(B[0] - A[0]) / h);
          p.lx = clamp01(Math.abs(B[0] - A[0]) / (2 * h)) * Math.sign(B[0] - A[0]); p.ly = B[1] > A[1] ? 0.7 : -0.3;
        } else {
          var base = on(cur), F = foot(base.to, base.at); p.x = F[0]; p.y = p.gy = F[1];
          if (g.kind === 'press' && t < g.t1) {
            // crouch 0.14 s, up 0.1 s, down onto the element at `hit`, a short landing squash
            var c = (t - g.t0), up = g.hit - g.t0 - 0.24, jy = 0, sy = 1;
            if (c < 0.14) sy = 1 - squash * 0.8 * Math.sin(Math.PI / 2 * c / 0.14);
            else if (t < g.hit) { var v = (c - 0.14) / Math.max(0.05, up + 0.1); jy = Math.sin(Math.PI * clamp01(v)) * h * 0.28; sy = 1 + 0.06 * Math.sin(Math.PI * clamp01(v)); }
            else sy = 1 - squash * Math.sin(Math.PI * clamp01((t - g.hit) / (g.t1 - g.hit)));
            p.y -= jy; p.sy = sy; p.sx = 1 / Math.sqrt(sy); p.air = jy / h; p.ly = 0.8;
          }
          // between actions: eyes on the next thing it will act on, from 0.5 s before
          var nx = segs[cur + 1];
          if (nx && nx.t0 - t < 0.5 && nx.kind !== 'stand') { var T = foot(nx.to, nx.at); p.lx = Math.max(-1, Math.min(1, (T[0] - p.x) / (2 * h))); p.ly = T[1] > p.y ? 0.7 : -0.2; }
        }
        p.blink = 0; for (i = 0; i < blinkAt.length; i++) { var d = Math.abs(t - blinkAt[i]); if (d < 0.08) p.blink = 1 - d / 0.08; if (blinkAt[i] > t + 1) break; }
        return p;
      };
      ch.place = function (t) {
        measure(); var p = ch.pose(t), sp = view.world(p.x, p.y), T = view.st.THREE, sc = wpx * sp.px / dims[0];
        group.position.copy(sp.pos).addScaledVector(sp.normal, back0 * sc + 2 * sp.px);   // its back just off the glass
        var m = new T.Matrix4().makeBasis(sp.right, sp.up, sp.normal);
        group.quaternion.setFromRotationMatrix(m).multiply(new T.Quaternion().setFromAxisAngle(new T.Vector3(0, 1, 0), p.turn));
        var body = group.userData.body;
        if (body) { group.scale.setScalar(sc); body.position.set(0, 0, 0); body.scale.set(p.sx, p.sy, p.sx); }
        else group.scale.set(sc * p.sx, sc * p.sy, sc * p.sx);
        S3().blink(group, p.blink); S3().look(group, p.lx, p.ly);
        return p;
      };
      // its shadow on the screen, on the ground line under it (the display takes no light): softer, smaller in the air
      ch.shadow = function (g, p) {
        var w = wpx * p.sx, a = 1 - Math.min(0.75, p.air);
        g.save(); g.filter = 'blur(' + (2 + 4 * p.air).toFixed(1) + 'px)'; g.fillStyle = 'rgba(15,18,30,' + (0.3 * a).toFixed(3) + ')';
        g.beginPath(); g.ellipse(p.x + 2, p.gy + 1.5, w * 0.44 * (1 - 0.3 * p.air), wpx * 0.07, 0, 0, Math.PI * 2); g.fill(); g.restore();
      };
      chars.push(ch); return ch;
    };

    // -- one frame
    // the screen's state at t: from the screen as first laid out, every hook and every action up to t
    function stateAt(t) {
      reset();
      for (var i = 0; i < hooks.length; i++) hooks[i](t);
      var focus = null, rip = null, typing = null, dragging = null;
      for (i = 0; i < acts.length; i++) {
        var a = acts[i]; if (t < a.t) continue;
        a.apply(t);
        if (a.kind === 'click') { focus = a.focus ? a.focus() : null; if (a.ripple && t < a.t + 0.4) rip = a; }
        if (a.kind === 'type') { focus = s.q(a.tg); typing = a; }
        if (a.kind === 'drag' && t < a.t1 + 0.05) dragging = a;
      }
      if (focus) ui.attr(focus, 'data-focus', '');
      return {focus: focus, rip: rip, typing: typing, dragging: dragging};
    }
    ui.seek = function (t) {
      if (!primed) {      // where the pointer starts and where each leg comes to rest (pure: the same in every page)
        legs.forEach(function (L) { L.rest = null; });
        if (o.start && !Array.isArray(o.start)) { stateAt(0); o.startAt = anchor(o.start); }
        legs.forEach(function (L) { stateAt(L.t1); L.rest = anchor(L.to, L.at); });
        primed = true;
      }
      var S = stateAt(t), focus = S.focus, rip = S.rip, typing = S.typing, dragging = S.dragging;
      return s.settle().then(function () {
        var c = o.cursors ? cursorAt(t) : null, kind = 'arrow', hidden = !!o.hide;
        // macOS hides the pointer while you type, until the mouse moves again
        if (typing && t >= typing.t) { var nextLeg = legs.filter(function (L) { return L.t0 > typing.t; })[0]; if (!nextLeg || t < nextLeg.t0) hidden = true; }
        if (c) {
          var under = hit(c[0], c[1]);
          if (under) chainAttr(under, 'data-hover');
          kind = dragging ? (pointerKind(s.q(dragging.tg), c[0], c[1]) === 'openhand' ? 'closedhand' : 'arrow') : pointerKind(under, c[0], c[1]);
        }
        var poses = chars.map(function (ch) { return ch.place(t); });
        // the caret of the field being typed into: solid while typing, then blinking (0.5 s on, 0.5 s off)
        var caret = null;
        if (focus && (typing ? focus === s.q(typing.tg) : /^(INPUT|TEXTAREA)$/.test(focus.tagName) || focus.isContentEditable)) {
          var since = typing ? t - typing.keys.filter(function (k) { return k <= t; }).pop() : t - 0;
          if (since < 0.5 || Math.floor((since - 0.5) / 0.5) % 2 === 1) caret = caretAt(focus);
        }
        return s.paint(function (g) {
          chars.forEach(function (ch, j) { ch.shadow(g, poses[j]); });
          if (caret) { g.fillStyle = caret.color; g.fillRect(caret.x - 1, caret.y, 2, caret.h); }
          if (rip) ripple(g, rip, t);
          if (c && !hidden) drawCursor(g, c, kind, t);
        }).then(function () {
          if (view) view.done();
          return {cursor: c, kind: kind, hidden: hidden, chars: poses};
        });
      });
    };
    function caretAt(el) {
      var b = s.root.getBoundingClientRect(), cs = getComputedStyle(el), color = cs.color;
      if (/^(INPUT|TEXTAREA)$/.test(el.tagName)) {
        var r = el.getBoundingClientRect(), g = document.createElement('canvas').getContext('2d');
        g.font = cs.fontStyle + ' ' + cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
        var fs = parseFloat(cs.fontSize), w = g.measureText(el.getAttribute('value') || '').width;
        return {x: r.left - b.left + parseFloat(cs.borderLeftWidth) + parseFloat(cs.paddingLeft) + w, y: r.top - b.top + r.height / 2 - fs * 0.6, h: fs * 1.2, color: color};
      }
      var rg = document.createRange(); rg.selectNodeContents(el); rg.collapse(false);
      var rr = rg.getClientRects()[0] || el.getBoundingClientRect(), f2 = parseFloat(cs.fontSize);
      return {x: rr.left - b.left, y: rr.top - b.top + (rr.height - f2 * 1.2) / 2, h: f2 * 1.2, color: color};
    }
    function drawCursor(g, c, kind, t) {
      var cur = o.cursors[kind]; if (o.agent) cur = tint(cur, o.agent.color || '#2f6bff');
      // the press: the pointer dips to 86 % for the click, as a capture tool shows it
      var k = 1;
      for (var i = 0; i < acts.length; i++) if (acts[i].kind === 'click' || acts[i].kind === 'drag') k = Math.min(k, 1 - 0.14 * pressAmount(t, acts[i].t));
      var sz = cur.size, hot = cur.hot;
      g.save(); g.translate(c[0], c[1]); g.scale(k, k); g.imageSmoothingQuality = 'high';
      g.drawImage(cur.img, -hot[0], -hot[1], sz[0], sz[1]);
      if (o.agent && o.agent.label) {
        g.font = '600 12px -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif';
        var tw = g.measureText(o.agent.label).width, x0 = sz[0] - hot[0] - 6, y0 = sz[1] - hot[1] - 10;
        g.fillStyle = o.agent.color || '#2f6bff'; g.beginPath(); g.roundRect(x0, y0, tw + 16, 22, 11); g.fill();
        g.fillStyle = '#fff'; g.textBaseline = 'middle'; g.fillText(o.agent.label, x0 + 8, y0 + 11.5);
      }
      g.restore();
    }
    // an optional ring where the click lands, its radius held inside the frame (never cut by the frame edge)
    function ripple(g, a, t) {
      var p = s.at(a.tg), v = (t - a.t) / 0.4, R = typeof a.ripple === 'number' ? a.ripple : 26;
      if (view) {
        var fits = function (r) {
          for (var i = 0; i < 16; i++) { var an = i / 16 * Math.PI * 2, f = view.frame(p[0] + r * Math.cos(an), p[1] + r * Math.sin(an));
            if (f[2] <= 0 || f[0] < 8 || f[1] < 8 || f[0] > view.size[0] - 8 || f[1] > view.size[1] - 8) return false; }
          return true; };
        var lo = 0, hi = R; if (!fits(hi)) { for (var it = 0; it < 14; it++) { var m = (lo + hi) / 2; if (fits(m)) lo = m; else hi = m; } R = lo; }
      }
      var r = R * (0.35 + 0.65 * (1 - Math.pow(1 - clamp01(v), 3)));
      g.save(); g.strokeStyle = 'rgba(255,255,255,' + (0.85 * (1 - clamp01(v))).toFixed(3) + ')'; g.lineWidth = 2;
      g.shadowColor = 'rgba(0,0,0,.25)'; g.shadowBlur = 3; g.beginPath(); g.arc(p[0], p[1], r, 0, Math.PI * 2); g.stroke(); g.restore();
    }
    return ui;
  }

  // A POINTER OVER A PICTURE (a screenshot on the stage: no element to aim at): this Mac's pointer as a page element in
  // `layer`, its hot spot on xy (layer px), at `scale` x its point size; `press: true` on the frames the button is down
  // (the pressed look). stage_contacts_qa checks every press lands ON something in the picture under it (CLICK-MISS).
  // Aim at a point MEASURED in the picture's pixels, never a typed guess: the Claude film's clicks were typed 63 px above
  // the + and 180 px left of the send button, and pressed on bare white (2026-12-04).
  function pointer(layer, cur, kind, xy, o) {
    o = o || {}; var c = cur && cur[kind];
    if (!c) throw new Error('UIKit.pointer: no "' + kind + '" in the cursors (UIKit.cursors)');
    var k = o.scale || 1, im = document.createElement('img');
    im.src = c.img.src; im.dataset.pointer = kind; im.dataset.hotX = xy[0]; im.dataset.hotY = xy[1]; if (o.press) im.dataset.press = '1';
    im.style.cssText = 'position:absolute;pointer-events:none;left:' + (xy[0] - c.hot[0] * k) + 'px;top:' + (xy[1] - c.hot[1] * k) + 'px;width:'
      + c.size[0] * k + 'px;height:' + c.size[1] * k + 'px' + (o.press ? ';filter:brightness(.55)' : '') + (o.opacity != null ? ';opacity:' + o.opacity : '');
    layer.appendChild(im); return im;
  }

  root.UIKit = {cursors: cursors, surface: surface, timeline: timeline, reach: reach, pointer: pointer};
})(this);
