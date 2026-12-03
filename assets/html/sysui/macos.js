// macos.js — the macOS 27 (Golden Gate) desktop a film shows on a Mac's screen, laid out by the browser and measured
// from real references. WHY: a probe's laptop showed a hand-drawn desktop (gradient wallpaper, flat placeholder Dock,
// toy Notes window) and the user saw at once it was nothing like a Mac (2026-12-03): every object, UI included, is
// built to its real reference. Every number below carries where it was measured (references/director-toolbox.md,
// "macOS system UI: real, measured").
//
//   await MacOS.load('macos/');                                 // this Mac's icons + wallpaper (scripts/macos_icons.py)
//   const html = MacOS.desktop({t, menu: {app: 'Notes'}, dock: {running: ['finder'], launch: {app: 'notes', at: 1.2}},
//                               windows: [MacOS.window({x: 300, y: 120, w: 760, h: 460, title: 'Weekend plan', body})]});
//   await Stage3D.screen(canvas, html, {size: [1512, 982], css: MacOS.css(), name: 'mac'});   // st.laptop's screen
//   // full frame: <style>${MacOS.css()}</style> + the same markup in a 1512x982 box scaled to the frame
//
// Real vs lookalike: window chrome, menu bar, Dock geometry and glass, magnification and launch bounce are measured; the
// type is the system font (SF Pro through -apple-system, on macOS). The app icons and the wallpaper are THIS Mac's own,
// read at film time by scripts/macos_icons.py into the film's folder and loaded with `await MacOS.load('macos/')`
// (Apple's artwork: never committed or shipped). Without them the drawn LOOKALIKES below stand in, loudly (a console
// error and data-lookalike in the markup, which the screen lint reports as red). Animation is a pure function of t.
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MacOS = factory();
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // ---- measured constants (points; light appearance) ----------------------------------------------------------------
  const M = {
    screen: [1512, 982],            // 14" MacBook Pro default "looks like" size (3024x1964 @2x), st.laptop's display
    menu: {
      h: 34,                        // notched laptop: = ceil(NSScreen.safeAreaInsets.top); this Mac (macOS 27.0.1) reads
                                    // 33.5 -> visibleFrame starts 34 below the top; a 14" MBP reads 34 (Apple dev forums 779268)
      notchW: 150,                  // full-frame only (st.laptop has its own): devices.js's 30 mm notch at the display's 10 px/mm
      hFlat: 28,                    // no notch (iMac M6 image: menu titles' caps centred 14 pt from the top)
      font: 13,                     // NSFont.menuBarFont(ofSize: 0) = 13 pt (this Mac)
      inset: 21,                    // Apple logo / clock to the screen edge (Apple newsroom iMac M6 image, pt-scaled)
      logoW: 12.5, appX: 54.2,      // logo glyph width; the app name's left edge (same image)
      gap: 20.5,                    // between menu titles' boxes (ink gaps 21.2-21.4 in the same image, minus side bearings)
      statusGap: 24,                // between status glyphs (same image: Wi-Fi, Control Center, Siri centres 40.3 / 36.2 apart)
    },
    win: {
      radius: 16,                   // continuous corner, extent 17.5 (screencapture -l of an AppKit window, macOS 27.0.1)
      titleH: 32,                   // titled window, no toolbar (AppKit: frame - contentLayoutRect)
      toolbarH: 52,                 // unified toolbar window (same)
      light: 14, lightPitch: 23,    // traffic light diameter and centre-to-centre (standardWindowButton frames)
      lightInsetTitle: 16,          // first light's centre from the window's left/top edge, titled window
      lightInsetToolbar: 26,        // same, toolbar window (centre of the 52-pt bar)
      sidebarW: 180, rowH: 32,      // SwiftUI NavigationSplitView sidebar width and row pitch (same capture)
      button: 36,                   // toolbar glass button / capsule height, 8 pt from the top
      shadow: '0 0 0 0.5px rgba(0,0,0,0.2), 0 18px 40px rgba(0,0,0,0.40)',   // fitted to the captured key-window shadow (rms 0.002)
    },
    dock: {
      tile: 48,                     // the Dock's default tilesize (macos-defaults.com, tested Catalina..Sequoia); the ratios
                                    // below were measured at 64 (iMac M6 image: squircle 51.5 = 0.805 x 64, Apple's 824/1024 grid)
      pitch: 68 / 64,               // centre-to-centre per tile (Finder->Safari->Messages dots 67.75-68 apart, iMac M6 image)
      padY: 9 / 64,                 // panel 82 tall around a 64 tile (top and bottom glass edges 1172 / 1254)
      padX: 5.75 / 64,              // panel edge to the first slot (squircle 14 pt in from the panel's end)
      radius: 24 / 64,              // panel corner, traced on the end cap (circle fit 24-25)
      bottom: 6 / 64,               // panel to the screen's bottom edge
      dot: 3.5 / 64, dotY: 4.5 / 64,   // running-indicator dot diameter, its centre above the panel's bottom edge
      sep: 28 / 64,                 // separator slot (Settings -> Downloads squircles 44.5 apart vs 16.5 between apps)
      sepInset: 10.25 / 64,         // separator line's ends from the panel's top and bottom
      large: 128,                   // magnified size, the Dock's default largesize
      reach: 3,                     // magnification reaches 3 pitches either side; cosine falloff (measured on a macOS 26
                                    // screen recording: (s-1)/(smax-1) = 1, 0.87, 0.48, 0.04 at 0, 1, 2, 3 pitches)
      bounceH: 1 / 3, bounceT: 0.70,   // launch bounce: height x tile, period s; a gravity parabola (tracked frame by frame
                                       // on a screen recording of a launching app: 20 px of a 57 px icon, 21 frames at 30 fps)
      pressed: 0.47,                // a held icon's darkening: sRGB x 0.47 (a macOS 27 screen recording, 25 fps, a click on
                                    // Mail: 4 frames at 0.44 / 0.47 / 0.51 of R / G / B, on and off in one frame, no fade)
    },
    // the Dock's app-name label (pt, fixed: it does not scale with the tile). Measured on a macOS 27 screen recording
    // (sysui_refs/motion, "Mail" over the Dock), its scale read from its own menu bar (1.24 px/pt): a capsule 26 tall,
    // SF 14 (ink width and cap height both fit 14), 13.5 each side of the text, a 45-degree tail 7.4 deep with rounded
    // tip and fillets, its tip 2 above the panel; glass = white at 0.53 over what is behind (0.49-0.57 per channel).
    label: {font: 14, h: 26, pad: 13.5, tail: 7.45, gap: 2, glass: 0.53},
    // LIQUID GLASS (Dock, label, menu): what is behind, saturated x1.3 (fitted on BOTH references, the newsroom iMac image
    // over a light blue wallpaper and the macOS 27 recording over a dark one: rms 6), plus a white veil: the Dock's 0 over
    // the light ground and 0.09 over the dark one (0.06 used), the label's and the menu's 0.53. Rims on the Dock: a bright
    // line 1.3 pt along the top (+0.34 white at its peak, a glow fading over 3 pt under it), a fainter one along the
    // bottom, a hair of dark outside (-8 levels); no drop shadow is visible under either reference. NOT measured: the blur
    // radius (both wallpapers are smooth behind the glass) and the lensing at the edges.
    glass: {sat: 1.3, blur: 6, dock: 0.06,
      rim: 'inset 0 1.3px 0 rgba(255,255,255,0.34),inset 0 3px 5px -2px rgba(255,255,255,0.12),inset 0 -1px 0 rgba(255,255,255,0.15),0 0 0 0.5px rgba(0,0,0,0.07)'},
    // the Calendar tile's day and date, drawn by the Dock on the icon (newsroom iMac image: "Wed" / "1", in the 1024 box)
    cal: {dow: {y: 333, size: 160, weight: 600, color: 'rgb(255,58,63)'}, day: {y: 782, size: 529, weight: 400}},
    // a menu dropped from the menu bar: an NSMenu of generic items captured on this Mac (screencapture -l of its own
    // window, macOS 27.0.1, 2x) under a status item of its own
    drop: {
      dx: -15, dy: 1,               // menu left = the title's text left - 15 (the item text then sits under the title's);
                                    // menu top = the bar's bottom + 1 (window bounds vs the status button's frame)
      pad: 5, row: 24,              // first row 5 below the top; rows 24 apart (highlight 24 tall)
      inset: 5, hlRadius: 6,        // highlight 5 in from either side, corners 6
      textX: 16, font: 13,          // item text box 16 from the menu's left edge (ink at 17); NSFont.menuFont = 13; the
                                    // capture's item text is black (vibrancy), shortcuts and disabled items tertiaryLabel 0.26
      sep: 11, sepLine: 5, sepInset: 16,   // separator row 11 tall, a 1-pt line 5 down it, 16 in from either side
      keyC: 23.7, modsEnd: 30.1, modW: 13.75, gap: 22.3,   // shortcut: the key's column centred 23.7 from the right
                                    // edge, modifiers in 13.75-pt cells ending 30.1 from it; 22.3 after the longest title
      radius: 12,                   // corner (alpha profile of the capture: continuous, ~12)
      glass: 0.53,                  // the material white at 0.53 (the capture, flattened over black, reads 136/255)
      shadow: '0 0 0 0.5px rgba(0,0,0,0.2), 0 3.9px 15.8px rgba(0,0,0,0.255)',   // fitted to the capture's shadow (rms 0.002)
    },
    // the traffic lights' glyphs, shown while the pointer is over the three (hover capture of an AppKit window on this
    // Mac: NSThemeFrame's _mouseInGroup: answered yes, nothing moved). Fills do not change; glyphs in pt of the 14 light.
    lightGlyph: {close: '#951d12', min: '#b34d1f', zoom: '#4d8625'},
    // the window's open on launch is NOT measured (APPROXIMATE): WindowServer animates it outside the window's own pixels,
    // so a window capture cannot see it, and screen capture is not used here; no screen recording of a launch was found.
    open: {dur: 0.22, scale0: 0.94},
  };

  const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const r2 = (v) => Math.round(v * 100) / 100;

  // ---- motion: pure functions of time ---------------------------------------------------------------------------------
  // magnification scale of each of n slots for a pointer at `px` (in slot units from the first slot's centre; null = none)
  function magnify(n, px, o) {
    o = o || {};
    const tile = o.tile || M.dock.tile, smax = (o.large || M.dock.large) / tile, reach = o.reach || M.dock.reach;
    const out = [];
    for (let i = 0; i < n; i++) {
      if (px == null || smax <= 1) { out.push(1); continue; }
      const d = Math.abs(i - px) / reach;
      out.push(d >= 1 ? 1 : 1 + (smax - 1) * Math.cos(d * Math.PI / 2));
    }
    return out;
  }
  // a launching app's lift (pt) at time t for a launch at t0: `count` gravity hops, then still
  function bounce(t, t0, o) {
    o = o || {};
    const tile = o.tile || M.dock.tile, T = o.period || M.dock.bounceT, n = o.count == null ? 2 : o.count;
    const u = (t - t0) / T;
    if (!(u > 0) || u >= n) return 0;
    const f = u - Math.floor(u);
    return 4 * M.dock.bounceH * tile * f * (1 - f);
  }

  // ---- the Dock's layout (pure): where every tile is for a given set of options at time t ---------------------------
  function dockLayout(o) {
    o = o || {};
    const [W, H] = o.size || M.screen, D = M.dock;
    const items = o.items || [], t = o.t || 0;
    // the real Dock shrinks its tiles when they do not fit the screen
    let tile = o.tile || D.tile;
    const slotsW = (tl) => items.reduce((s, it) => s + (it.sep ? D.sep * tl : D.pitch * tl), 0) + 2 * D.padX * tl;
    const maxW = W - 2 * 8;
    if (slotsW(tile) > maxW) tile = tile * maxW / slotsW(tile);
    const P = D.pitch * tile;
    const apps = items.map((it, i) => i).filter((i) => !items[i].sep);
    // pointer: o.hover = slot index (fractional allowed) among the apps, or null
    const sc = magnify(apps.length, o.hover == null ? null : o.hover, {tile, large: o.large});
    const scaleOf = new Map(apps.map((i, k) => [i, sc[k]]));
    const panelH = tile + 2 * D.padY * tile;
    const widths = items.map((it, i) => (it.sep ? D.sep * tile : P * scaleOf.get(i)));
    const panelW = widths.reduce((a, b) => a + b, 0) + 2 * D.padX * tile;
    const panelX = (W - panelW) / 2, panelY = H - D.bottom * tile - panelH;
    const base = panelY + D.padY * tile + tile;   // the tiles' bottom edge (magnified icons grow up from it)
    let x = panelX + D.padX * tile;
    const out = items.map((it, i) => {
      const w = widths[i], cx = x + w / 2; x += w;
      if (it.sep) return {sep: true, x: cx, y0: panelY + D.sepInset * tile, y1: panelY + panelH - D.sepInset * tile};
      const s = tile * scaleOf.get(i);
      const lift = it.launchAt == null ? 0 : bounce(t, it.launchAt, {tile, count: it.bounces});
      return {id: it.id, cx, size: s, x: cx - s / 2, y: base - s - lift, lift, running: !!it.running,
        // the label's tip: 2 above the panel (above a magnified icon by as much: that case is not measured)
        labelY: base - s - D.padY * tile - M.label.gap,
        dot: {cx, cy: panelY + panelH - D.dotY * tile, d: Math.max(2.5, D.dot * tile)}};
    });
    return {tile, panel: {x: panelX, y: panelY, w: panelW, h: panelH, r: D.radius * tile}, items: out};
  }

  // ---- neutral app icons on Apple's macOS icon grid (1024 canvas, 824 body, continuous corners, top light) ---------
  // A superellipse (n = 5) is the continuous-corner rounded square of the icon grid.
  function squircle(cx, cy, half, n) {
    n = n || 5; const pts = [];
    for (let k = 0; k < 96; k++) {
      const a = k / 96 * 2 * Math.PI, c = Math.cos(a), s = Math.sin(a);
      pts.push(r2(cx + half * Math.sign(c) * Math.pow(Math.abs(c), 2 / n)) + ',' + r2(cy + half * Math.sign(s) * Math.pow(Math.abs(s), 2 / n)));
    }
    return 'M' + pts.join('L') + 'Z';
  }
  const BODY = squircle(512, 512, 412);
  // each: background gradient (top, bottom), glyph markup in the 1024 box
  const G = {
    files: ['#7cc8ff', '#2f8ef0', '<path d="M262 360h170l52 52h278q34 0 34 34v300q0 34-34 34H262q-34 0-34-34V394q0-34 34-34z" fill="#eaf6ff"/><path d="M228 470h568v276q0 34-34 34H262q-34 0-34-34z" fill="#fff"/>'],
    browser: ['#6d8bff', '#3046d6', '<circle cx="512" cy="512" r="250" fill="none" stroke="#fff" stroke-width="34"/><ellipse cx="512" cy="512" rx="112" ry="250" fill="none" stroke="#fff" stroke-width="30"/><path d="M272 430h480M272 594h480" stroke="#fff" stroke-width="30"/>'],
    mail: ['#ffb25a', '#f0741e', '<rect x="232" y="316" width="560" height="392" rx="44" fill="#fff"/><path d="M252 340l260 198 260-198" fill="none" stroke="#f3a25c" stroke-width="30" stroke-linejoin="round"/>'],
    chat: ['#5ee0c2', '#13a88a', '<path d="M512 262c-170 0-290 104-290 236 0 76 40 142 104 186-6 44-30 84-62 110 70 0 128-26 168-62 26 6 52 8 80 8 170 0 290-104 290-242S682 262 512 262z" fill="#fff"/>'],
    notes: ['#fffdf3', '#f1ead2', '<rect x="100" y="100" width="824" height="190" fill="#ffd34f"/><path d="M262 420h500M262 520h500M262 620h500M262 720h320" stroke="#d9d1b8" stroke-width="16"/>'],
    calendar: ['#ffffff', '#ecebef', '<text x="512" y="300" text-anchor="middle" font-family="-apple-system,system-ui" font-size="132" font-weight="600" fill="#ff3b30">WED</text><text x="512" y="728" text-anchor="middle" font-family="-apple-system,system-ui" font-size="430" font-weight="300" fill="#1d1d1f">1</text>'],
    music: ['#ff6f8c', '#e0254f', '<path d="M436 300l312-64v384" fill="none" stroke="#fff" stroke-width="40" stroke-linejoin="round"/><path d="M436 300v400" stroke="#fff" stroke-width="40"/><ellipse cx="370" cy="704" rx="88" ry="68" fill="#fff"/><ellipse cx="682" cy="624" rx="88" ry="68" fill="#fff"/>'],
    photos: ['#bfe7ff', '#77b8ea', '<circle cx="676" cy="356" r="72" fill="#fff6c8"/><path d="M100 760l232-276 150 168 104-108 338 296v184H100z" fill="#3c8f5a"/><path d="M100 820l256-212 190 168 120-96 258 160v84H100z" fill="#2c7348"/>'],
    settings: ['#c9cbd2', '#8d9099', '<g transform="translate(512 512)"><circle r="196" fill="none" stroke="#f4f5f7" stroke-width="64" stroke-dasharray="52 25.5"/><circle r="156" fill="#e6e8ec"/><circle r="84" fill="#9b9ea7"/><circle r="52" fill="#f4f5f7"/></g>'],
    terminal: ['#4a4d55', '#1c1d21', '<path d="M290 380l136 112-136 112" fill="none" stroke="#7bf29a" stroke-width="44" stroke-linecap="round" stroke-linejoin="round"/><path d="M470 640h220" stroke="#e8e8ea" stroke-width="44" stroke-linecap="round"/>'],
  };
  // the Dock's two right-hand residents are not squircles: a folder stack and a frosted glass bin (as in the reference)
  const SHAPED = {
    downloads: (id) => '<defs><linearGradient id="' + id + 'f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4f7c9c"/><stop offset="1" stop-color="#365e7b"/></linearGradient>'
      + '<filter id="' + id + 's"><feGaussianBlur stdDeviation="8"/></filter></defs>'
      + '<path d="M44 248q0-52 52-52h262q36 0 60 26l40 46h470q52 0 52 52v578q0 52-52 52H96q-52 0-52-52z" fill="#000" opacity=".25" transform="translate(0 12)" filter="url(#' + id + 's)"/>'
      + '<path d="M44 248q0-52 52-52h262q36 0 60 26l40 46h470q52 0 52 52v578q0 52-52 52H96q-52 0-52-52z" fill="#2c516c"/>'
      + '<path d="M44 374q0-48 48-48h840q48 0 48 48v524q0 52-52 52H96q-52 0-52-52z" fill="url(#' + id + 'f)"/>'
      + '<path d="M44 374q0-48 48-48h840q48 0 48 48" fill="none" stroke="#fff" stroke-opacity=".28" stroke-width="6"/>'
      + '<circle cx="512" cy="640" r="150" fill="none" stroke="#2a4c64" stroke-width="24"/><path d="M512 548v172M448 660l64 64 64-64" fill="none" stroke="#2a4c64" stroke-width="24" stroke-linecap="round" stroke-linejoin="round"/>',
    trash: (id) => '<defs><linearGradient id="' + id + 't" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".62"/><stop offset=".5" stop-color="#fff" stop-opacity=".40"/><stop offset="1" stop-color="#fff" stop-opacity=".58"/></linearGradient>'
      + '<linearGradient id="' + id + 'v" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".0"/><stop offset="1" stop-color="#fff" stop-opacity=".35"/></linearGradient></defs>'
      + '<path d="M150 200h724l-50 680q-5 60-65 60H265q-60 0-65-60z" fill="url(#' + id + 't)" stroke="#fff" stroke-opacity=".85" stroke-width="9"/>'
      + '<path d="M150 200h724l-50 680q-5 60-65 60H265q-60 0-65-60z" fill="url(#' + id + 'v)"/>'
      + '<path d="M352 300l20 560M512 300v560M672 300l-20 560" stroke="#fff" stroke-opacity=".42" stroke-width="12"/>'
      + '<rect x="120" y="120" width="784" height="120" rx="60" fill="#fff" fill-opacity=".78" stroke="#fff" stroke-width="7"/>'
      + '<rect x="160" y="150" width="704" height="54" rx="27" fill="#000" fill-opacity=".06"/>',
  };

  // ---- THIS Mac's own icons and wallpaper (scripts/macos_icons.py writes them into the film's folder at film time; they
  // are Apple's artwork, never committed or shipped). The default: `await MacOS.load('macos/')` once, then the Dock is
  // macOS 27's default Dock with the real icons and the desktop the real default wallpaper. Without them every part
  // falls back to the drawn LOOKALIKES below, says so on the console and marks the markup data-lookalike, which the
  // screen lint (stage_contacts_qa) reports as red: a lookalike is never a silent default.
  let REAL = null, warned = false;
  function lookalike(why) {
    if (!warned && typeof console !== 'undefined') console.error('[MacOS] LOOKALIKES on screen: ' + why + '. Run python3 scripts/macos_icons.py <film_dir> and await MacOS.load()');
    warned = true;
    return ' data-lookalike';
  }
  async function load(dir) {
    dir = dir || 'macos/'; if (!/\/$/.test(dir)) dir += '/';
    try {
      const r = await fetch(dir + 'macos.json'); if (!r.ok) throw new Error('HTTP ' + r.status);
      const m = await r.json();
      REAL = {apps: m.apps.map((a) => Object.assign({}, a, {src: dir + a.src})), wallpaper: m.wallpaper ? dir + m.wallpaper : null,
        face: m.calendarFace ? dir + m.calendarFace : null, missing: m.missing || []};
    } catch (e) { REAL = null; lookalike('no ' + dir + 'macos.json (' + e.message + ')'); }
    return !!REAL;
  }
  // a real app by id (the Dock's own, or one the extraction was asked for); throws when this Mac's icons are not loaded
  function app(id) {
    const a = REAL && REAL.apps.find((x) => x.id === id);
    if (!a) throw new Error('MacOS.app: no real icon "' + id + '"' + (REAL ? ' (have: ' + REAL.apps.map((x) => x.id).join(', ') + ')' : ' (await MacOS.load() first)'));
    return a;
  }
  // the default Dock of macOS 27 (the newsroom iMac image: 22 apps, a separator, Downloads, Trash), real icons; `add` =
  // ids a film puts in the Dock too (after the defaults, as a user's own); without real icons: the lookalike set
  function dockApps(add) {
    if (!REAL) return APPS;
    return REAL.apps.filter((a) => a.dock).concat((add || []).map(app), [{sep: true}], REAL.apps.filter((a) => a.end));
  }
  const APPS = [
    {id: 'files', name: 'Files'}, {id: 'browser', name: 'Browser'}, {id: 'mail', name: 'Mail'}, {id: 'chat', name: 'Chat'},
    {id: 'calendar', name: 'Calendar'}, {id: 'notes', name: 'Notes'}, {id: 'photos', name: 'Photos'}, {id: 'music', name: 'Music'},
    {id: 'terminal', name: 'Terminal'}, {id: 'settings', name: 'Settings'},
    {sep: true}, {id: 'downloads', name: 'Downloads'}, {id: 'trash', name: 'Trash'},
  ];
  // one icon as an SVG string (1024 box drawn at `size` pt); `src` = the product's own icon picture
  function icon(app, size, date) {
    const s = r2(size), id = 'i' + (app.id || 'x').replace(/[^a-z0-9]/gi, '');
    if (app.src && app.id === 'calendar' && REAL && REAL.face) {   // the Dock draws the day and the date on the tile
      const C = M.cal, d = date || {dow: 'Wed', day: 1};
      return '<span class="mac-icon mac-cal" data-overlap-ok style="width:' + s + 'px;height:' + s + 'px"><img src="' + esc(REAL.face) + '" alt="Calendar"/>'
        + '<svg viewBox="0 0 1024 1024"><text x="512" y="' + C.dow.y + '" text-anchor="middle" font-family="-apple-system,BlinkMacSystemFont,system-ui" font-size="' + C.dow.size + '" font-weight="' + C.dow.weight + '" fill="' + C.dow.color + '">' + esc(d.dow) + '</text>'
        + '<text x="512" y="' + C.day.y + '" text-anchor="middle" font-family="-apple-system,BlinkMacSystemFont,system-ui" font-size="' + C.day.size + '" font-weight="' + C.day.weight + '" fill="#000">' + esc(d.day) + '</text></svg></span>';
    }
    if (app.src) return '<img class="mac-icon" src="' + esc(app.src) + '" style="width:' + s + 'px;height:' + s + 'px" alt="' + esc(app.name || '') + '"/>';
    if (SHAPED[app.id]) return '<svg class="mac-icon"' + lookalike('drawn ' + app.id + ' icon') + ' width="' + s + '" height="' + s + '" viewBox="0 0 1024 1024">' + SHAPED[app.id](id) + '</svg>';
    const g = G[app.id];
    if (!g) throw new Error('MacOS.icon: no icon "' + app.id + '" (give {id, name, src} for your own, or one of ' + Object.keys(G).join(', ') + ')');
    return '<svg class="mac-icon"' + lookalike('drawn ' + app.id + ' icon') + ' width="' + s + '" height="' + s + '" viewBox="0 0 1024 1024"><defs>'
      + '<linearGradient id="' + id + 'b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="' + g[0] + '"/><stop offset="1" stop-color="' + g[1] + '"/></linearGradient>'
      + '<linearGradient id="' + id + 'r" x1="0" y1="0" x2="0.35" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".85"/><stop offset=".45" stop-color="#fff" stop-opacity=".18"/><stop offset="1" stop-color="#fff" stop-opacity=".45"/></linearGradient>'
      + '<radialGradient id="' + id + 'g" cx=".3" cy=".08" r=".75"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
      + '<clipPath id="' + id + 'c"><path d="' + BODY + '"/></clipPath>'
      + '<filter id="' + id + 's" x="-10%" y="-10%" width="120%" height="130%"><feGaussianBlur stdDeviation="9"/></filter></defs>'
      + '<path d="' + BODY + '" fill="#000" opacity=".28" transform="translate(0 12)" filter="url(#' + id + 's)"/>'
      + '<path d="' + BODY + '" fill="url(#' + id + 'b)"/>'
      + '<g clip-path="url(#' + id + 'c)">' + g[2] + '<path d="' + BODY + '" fill="url(#' + id + 'g)"/></g>'
      + '<path d="' + BODY + '" fill="none" stroke="url(#' + id + 'r)" stroke-width="7"/>'
      + '<path d="' + BODY + '" fill="none" stroke="#000" stroke-opacity=".10" stroke-width="2"/></svg>';
  }

  // ---- markup ---------------------------------------------------------------------------------------------------------
  const STATUS = {
    battery: '<svg width="25" height="12" viewBox="0 0 25 12"><rect x=".5" y=".5" width="21" height="11" rx="3.2" fill="none" stroke="currentColor" stroke-opacity=".45"/><rect x="2" y="2" width="16" height="8" rx="1.9" fill="currentColor"/><path d="M23 4v4a2 2 0 0 0 0-4z" fill="currentColor" fill-opacity=".45"/></svg>',
    wifi: '<svg width="17" height="12" viewBox="0 0 17 12"><path d="M8.5 11.6l2.3-2.6a3.2 3.2 0 0 0-4.6 0zM4.3 7.3a6 6 0 0 1 8.4 0l1.5-1.7a8.3 8.3 0 0 0-11.4 0zM1.4 4a10.2 10.2 0 0 1 14.2 0l1.4-1.6a12.4 12.4 0 0 0-17 0z" fill="currentColor"/></svg>',
    control: '<svg width="14" height="13" viewBox="0 0 14 13"><rect x=".6" y=".6" width="12.8" height="5" rx="2.5" fill="none" stroke="currentColor" stroke-width="1.2"/><circle cx="10.9" cy="3.1" r="1.6" fill="currentColor"/><rect x=".6" y="7.4" width="12.8" height="5" rx="2.5" fill="currentColor"/><circle cx="3.1" cy="9.9" r="1.6" fill="#000" fill-opacity=".001" stroke="currentColor"/></svg>',
    search: '<svg width="14" height="14" viewBox="0 0 14 14"><circle cx="5.8" cy="5.8" r="4.6" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M9.2 9.2l3.9 3.9" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  };
  // the menu bar: Apple menu (the system font's own glyph), the app's name in bold, its menus; status glyphs and clock
  function menuBar(o) {
    o = o || {};
    const W = (o.size || M.screen)[0], h = o.h || (o.notch === false ? M.menu.hFlat : M.menu.h), tone = o.tone || 'dark';
    const menus = o.menus || ['File', 'Edit', 'View', 'Window', 'Help'];
    const status = o.status || ['battery', 'wifi', 'control', 'search'];
    const clock = o.clock == null ? 'Wed Apr 1  9:41 AM' : o.clock;
    // `open: {title, items, highlight}` drops that title's menu (`dropdown`), attached to the title as the real one is
    const op = o.open, drop = (name) => (op && op.title === name ? dropdown(Object.assign({barH: h}, op)) : '');
    let left = '<span class="mac-apple">\uF8FF</span><b>' + esc(o.app || 'Finder') + drop(o.app || 'Finder') + '</b>';
    for (const m of menus) left += '<span>' + esc(m) + drop(m) + '</span>';
    if (op && op.title !== (o.app || 'Finder') && !menus.includes(op.title)) throw new Error('MacOS.menuBar: open.title "' + op.title + '" is not a menu title (' + menus.join(', ') + ')');
    let right = '';
    for (const s of status) {
      if (!STATUS[s]) throw new Error('MacOS.menuBar: no status item "' + s + '" (' + Object.keys(STATUS).join(', ') + ')');
      right += '<i class="mac-st">' + STATUS[s] + '</i>';
    }
    right += '<span class="mac-clock">' + esc(clock).replace(/ {2}/g, '&#160;&#160;') + '</span>';
    return '<div class="mac-menubar mac-' + tone + '" style="width:' + W + 'px;height:' + h + 'px">'
      + '<div class="mac-menus">' + left + '</div><div class="mac-status">' + right + '</div></div>';
  }

  // a dropped menu: items [{label, keys: '⇧⌘W', sub: true, disabled: true} | {sep: true}]; `highlight` = the index lit
  // (as under the pointer; the CSS also lights the item under uikit's pointer). Placed under its title by menuBar.
  const MODS = '⌃⌥⇧⌘';
  function dropdown(o) {
    const D = M.drop, items = o.items || [];
    const split = (k) => { k = k || ''; let i = 0; while (i < k.length && MODS.includes(k[i])) i++; return [k.slice(0, i), k.slice(i)]; };
    const nm = Math.max(0, ...items.map((it) => split(it.keys)[0].length));
    let h = '<div class="mac-drop" data-overlap-ok style="top:calc(50% + ' + r2(o.barH / 2 + D.dy) + 'px)">';
    items.forEach((it, i) => {
      if (it.sep) { h += '<div class="mac-msep"></div>'; return; }
      const [mods, key] = split(it.keys);
      h += '<div class="mac-mi' + (it.disabled ? ' mac-dis' : '') + (o.highlight === i ? ' mac-hl' : '') + '" data-i="' + i + '"><span class="mac-mt">' + esc(it.label) + '</span>'
        + '<span class="mac-mods" style="width:' + r2(nm * D.modW) + 'px">' + [...mods].map((c) => '<i>' + c + '</i>').join('') + '</span>'
        + '<span class="mac-key">' + (it.sub ? '<svg width="6" height="10" viewBox="0 0 6 10"><path d="M1 0.8L5 5L1 9.2" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>' : esc(key)) + '</span></div>';
    });
    return h + '</div>';
  }
  // APPROXIMATE (not measured, see M.open): a window appearing as its app finishes launching, {opacity, scale} at t
  function opening(t, t0) {
    const k = Math.min(1, Math.max(0, (t - t0) / M.open.dur)), e = 1 - Math.pow(1 - k, 3);
    return {opacity: e, scale: M.open.scale0 + (1 - M.open.scale0) * e};
  }

  function dock(o) {
    o = o || {};
    const apps = o.apps || dockApps(o.add), running = new Set(o.running || []);
    // the Calendar tile's day and date: `date: {dow: 'Wed', day: 1}`, else the menu bar clock's default (Wed Apr 1)
    const date = o.date || {dow: 'Wed', day: 1};
    const items = apps.map((a) => (a.sep ? {sep: true} : {id: a.id, running: running.has(a.id) || (o.launch && o.launch.app === a.id && o.t >= o.launch.at),
      launchAt: o.launch && o.launch.app === a.id ? o.launch.at : null, bounces: o.launch && o.launch.bounces}));
    const L = dockLayout({size: o.size, items, t: o.t || 0, tile: o.tile, hover: o.hover, large: o.large});
    const p = L.panel;
    let h = '<div class="mac-dock" data-overlap-ok style="left:' + r2(p.x) + 'px;top:' + r2(p.y) + 'px;width:' + r2(p.w) + 'px;height:' + r2(p.h) + 'px;border-radius:' + r2(p.r) + 'px"></div>';
    L.items.forEach((it, i) => {
      if (it.sep) { h += '<div class="mac-sep" style="left:' + r2(it.x - 0.5) + 'px;top:' + r2(it.y0) + 'px;height:' + r2(it.y1 - it.y0) + 'px"></div>'; return; }
      const app = apps[i];
      h += '<div class="mac-tile' + (o.pressed === app.id ? ' mac-pressed' : '') + '" data-app="' + esc(app.id) + '" style="left:' + r2(it.x) + 'px;top:' + r2(it.y) + 'px;width:' + r2(it.size) + 'px;height:' + r2(it.size) + 'px">' + icon(app, it.size, date) + '</div>';
      // the name label: shown for `label: id`, and by the CSS while the pointer is over the tile (uikit's hover); hidden
      // ones are display:none, so the screen lint does not read their words as ink (visibility/opacity did not stop it);
      // a shown one floats over the Dock by design (a bouncing icon rises under it): data-overlap-ok
      h += '<div class="mac-label' + (o.label === app.id ? ' mac-on' : '') + '" data-overlap-ok style="left:' + r2(it.cx) + 'px;top:' + r2(it.labelY) + 'px"><span>' + esc(app.name || app.id) + '</span>' + TAIL + '</div>';
      if (it.running) h += '<div class="mac-dot" style="left:' + r2(it.dot.cx - it.dot.d / 2) + 'px;top:' + r2(it.dot.cy - it.dot.d / 2) + 'px;width:' + r2(it.dot.d) + 'px;height:' + r2(it.dot.d) + 'px"></div>';
    });
    return h;
  }

  // the label's tail (pt): 45-degree flanks to a tip rounded ~1, fillets ~3 where they meet the capsule
  // (a box clipped to that path, so the glass behind it is the same material as the capsule's)
  const TAIL_PATH = 'M0 0H0.96Q2.2 0 3.08 0.88L9.29 7.09Q10 7.8 10.71 7.09L16.92 0.88Q17.8 0 19.04 0H20Z';
  const TAIL = '<i class="mac-tail"></i>';
  // the lights' hover glyphs in the 14-pt light (measured on the 2x hover capture): x 7 across at 1.6, a bar 8 x 1.5 with
  // round ends, the zoom (full-screen) pair of right triangles with 4.5-pt legs
  const LGLYPH = {
    close: '<svg viewBox="0 0 14 14"><path d="M4 4L10 10M10 4L4 10" stroke="' + M.lightGlyph.close + '" stroke-width="1.6"/></svg>',
    min: '<svg viewBox="0 0 14 14"><path d="M3.75 7H10.25" stroke="' + M.lightGlyph.min + '" stroke-width="1.5" stroke-linecap="round"/></svg>',
    zoom: '<svg viewBox="0 0 14 14"><path d="M4.1 4.1H8.6L4.1 8.6ZM9.9 9.9V5.4L5.4 9.9Z" fill="' + M.lightGlyph.zoom + '" stroke="' + M.lightGlyph.zoom + '" stroke-width="0.4" stroke-linejoin="round"/></svg>',
  };
  const GLYPH = {
    sidebar: '<svg width="20" height="16" viewBox="0 0 20 16"><rect x="1" y="1" width="18" height="14" rx="3.5" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M7.5 1.5v13" stroke="currentColor" stroke-width="1.5"/><path d="M3.3 4.5h2.4M3.3 7h2.4M3.3 9.5h2.4" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>',
    back: '<svg width="10" height="17" viewBox="0 0 10 17"><path d="M8.5 1.2L1.6 8.5l6.9 7.3" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    grid: '<svg width="17" height="17" viewBox="0 0 17 17"><g fill="none" stroke="currentColor" stroke-width="1.4"><rect x=".7" y=".7" width="6.4" height="6.4" rx="1.6"/><rect x="9.9" y=".7" width="6.4" height="6.4" rx="1.6"/><rect x=".7" y="9.9" width="6.4" height="6.4" rx="1.6"/><rect x="9.9" y="9.9" width="6.4" height="6.4" rx="1.6"/></g></svg>',
    search: '<svg width="18" height="18" viewBox="0 0 18 18"><circle cx="7.4" cy="7.4" r="6" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M11.8 11.8l5 5" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>',
    share: '<svg width="15" height="19" viewBox="0 0 15 19"><path d="M7.5 1.5v11M3.8 5l3.7-3.6L11.2 5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M5 8H2.6Q1 8 1 9.6v6.8Q1 18 2.6 18h9.8q1.6 0 1.6-1.6V9.6Q14 8 12.4 8H10" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>',
    compose: '<svg width="18" height="18" viewBox="0 0 18 18"><path d="M9 2.5H4Q1.5 2.5 1.5 5v9q0 2.5 2.5 2.5h9q2.5 0 2.5-2.5V9" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M14.6 1.4l2 2-7.8 7.8-2.7.7.7-2.7z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg>',
    clock: '<svg width="18" height="18" viewBox="0 0 18 18"><circle cx="9" cy="9" r="7.7" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M9 4.2V9H5.6" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>',
    apps: '<svg width="18" height="18" viewBox="0 0 18 18"><g fill="none" stroke="currentColor" stroke-width="1.3"><rect x=".8" y=".8" width="6.8" height="6.8" rx="1.6"/><rect x="10.4" y=".8" width="6.8" height="6.8" rx="1.6"/><rect x=".8" y="10.4" width="6.8" height="6.8" rx="1.6"/><rect x="10.4" y="10.4" width="6.8" height="6.8" rx="1.6"/></g></svg>',
    desktop: '<svg width="20" height="16" viewBox="0 0 20 16"><rect x=".8" y=".8" width="18.4" height="14.4" rx="2.6" fill="none" stroke="currentColor" stroke-width="1.4"/><rect x="4" y="10.6" width="12" height="2" rx="1" fill="currentColor"/></svg>',
    doc: '<svg width="15" height="18" viewBox="0 0 15 18"><path d="M2.8.8h6l5.4 5.4v9.2q0 2-2 2H2.8q-2 0-2-2V2.8q0-2 2-2z" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M8.8.8v3.6q0 1.8 1.8 1.8h3.6" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>',
    download: '<svg width="18" height="18" viewBox="0 0 18 18"><circle cx="9" cy="9" r="7.7" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M9 4.6v8.4M5.6 9.8L9 13.2l3.4-3.4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    folder: '<svg width="19" height="15" viewBox="0 0 19 15"><path d="M2.6.8h4.6l1.8 2h7.4q1.8 0 1.8 1.8v8q0 1.6-1.8 1.6H2.6Q.8 14.2.8 12.6V2.6Q.8.8 2.6.8z" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M.8 5h17.4" stroke="currentColor" stroke-width="1.3"/></svg>',
  };
  // an app window with the real chrome: traffic lights, a title bar (32) or a unified toolbar (52), an optional sidebar
  function win(o) {
    o = o || {};
    const W = M.win, tb = o.toolbar !== false && (o.toolbar || o.sidebar || o.buttons), barH = tb ? W.toolbarH : W.titleH;
    const inset = tb ? W.lightInsetToolbar : W.lightInsetTitle, active = o.active !== false;
    // the three lights in one group: the glyphs show while the pointer is over the group (`lights: 'hover'` shows them)
    let lights = '<div class="mac-lights' + (o.lights === 'hover' ? ' mac-on' : '') + '" style="left:' + r2(inset - W.light / 2) + 'px;top:' + r2(barH / 2 - W.light / 2) + 'px;width:' + r2(2 * W.lightPitch + W.light) + 'px;height:' + W.light + 'px">';
    ['close', 'min', 'zoom'].forEach((k, i) => {
      lights += '<i class="mac-tl mac-tl-' + k + '" style="left:' + r2(i * W.lightPitch) + 'px;top:0">' + LGLYPH[k] + '</i>';
    });
    lights += '</div>';
    const sbW = o.sidebar ? (o.sidebar.width || W.sidebarW) : 0;
    let side = '';
    if (o.sidebar) {
      side = '<div class="mac-side" style="width:' + sbW + 'px;padding-top:' + barH + 'px">';
      for (const sec of (o.sidebar.sections || [])) {
        if (sec.title) side += '<div class="mac-side-h">' + esc(sec.title) + '</div>';
        for (const it of sec.items || []) {
          side += '<div class="mac-row' + (it.selected ? ' mac-sel' : '') + '"><span class="mac-row-g">' + (GLYPH[it.icon] || '') + '</span><span>' + esc(it.label) + '</span></div>';
        }
      }
      side += '</div><div class="mac-side-btn mac-glass" style="left:' + (sbW - 8 - W.button) + 'px">' + GLYPH.sidebar + '</div>';
    }
    let bar;
    if (tb) {
      const btns = (o.buttons || []).map((g) => '<span>' + (GLYPH[g] || '') + '</span>').join('');
      bar = '<div class="mac-toolbar" style="left:' + sbW + 'px;height:' + barH + 'px">'
        + (o.back ? '<div class="mac-glass mac-round">' + GLYPH.back + '</div>' : '')
        + '<div class="mac-title' + (o.sidebar ? '' : ' mac-title-pad') + '">' + esc(o.title || '') + '</div>'
        + (btns ? '<div class="mac-glass mac-capsule">' + btns + '</div>' : '') + '</div>';
    } else {
      bar = '<div class="mac-titlebar" style="height:' + barH + 'px"><span>' + esc(o.title || '') + '</span></div>';
    }
    return '<div class="mac-window' + (active ? '' : ' mac-inactive') + '" style="left:' + r2(o.x || 0) + 'px;top:' + r2(o.y || 0) + 'px;width:' + r2(o.w || 760) + 'px;height:' + r2(o.h || 460) + 'px'
      + (o.style ? ';' + o.style : '') + '">' + side
      + '<div class="mac-content" style="left:' + sbW + 'px;top:' + barH + 'px">' + (o.body || '') + '</div>'
      + bar + lights + '</div>';
  }

  // the default wallpaper's look: silk folds in warm grey (a LOOKALIKE of macOS 27's default; Apple's picture is not
  // licensed for films). `{src}` = any picture you may use; `{css}` = any background.
  function wallpaper(o) {
    o = o || {};
    const [W, H] = o.size || M.screen;
    // the desktop's ground: under everything by construction (data-overlap-ok: the screen lint's overlap check skips it).
    // A picture is an <img> (a url() inside an inline style broke Stage3D.screen's inlining: its quotes ended the attribute)
    const src = o.src || (!o.css && REAL && REAL.wallpaper);
    if (src) return '<img class="mac-wall" data-overlap-ok src="' + esc(src) + '" alt=""/>';
    if (o.css) return '<div class="mac-wall" data-overlap-ok style="background:' + o.css + '"></div>';
    return '<svg class="mac-wall" data-overlap-ok' + lookalike('drawn wallpaper') + ' width="' + W + '" height="' + H + '" viewBox="0 0 1512 982" preserveAspectRatio="xMidYMid slice"><defs>'
      + '<linearGradient id="wg0" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6e6259"/><stop offset=".55" stop-color="#4a4049"/><stop offset="1" stop-color="#2c2a36"/></linearGradient>'
      + '<linearGradient id="wg1" x1="0" y1="0" x2="1" y2=".4"><stop offset="0" stop-color="#e9ddd0"/><stop offset=".5" stop-color="#b9a898"/><stop offset="1" stop-color="#5f5560"/></linearGradient>'
      + '<linearGradient id="wg2" x1="1" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6eee4"/><stop offset=".6" stop-color="#cdbfb1"/><stop offset="1" stop-color="#7b6f74"/></linearGradient>'
      + '<linearGradient id="wg3" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#3b3546"/><stop offset=".5" stop-color="#8d7f86"/><stop offset="1" stop-color="#d9cbbd"/></linearGradient>'
      + '<radialGradient id="wvig" cx=".5" cy=".45" r=".75"><stop offset=".6" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".22"/></radialGradient>'
      + '<filter id="wsoft" x="-5%" y="-5%" width="110%" height="110%"><feGaussianBlur stdDeviation="6"/></filter>'
      + '<filter id="wglow" x="-5%" y="-5%" width="110%" height="110%"><feGaussianBlur stdDeviation="2.2"/></filter></defs>'
      + '<rect width="1512" height="982" fill="url(#wg0)"/>'
      + '<path d="M-40 140C260 60 470 260 640 520S980 1010 1560 900V1040H-40z" fill="url(#wg3)" filter="url(#wsoft)"/>'
      + '<path d="M820 -40C760 180 900 360 1120 470S1500 640 1560 760V-40z" fill="url(#wg2)" filter="url(#wsoft)"/>'
      + '<path d="M-40 -40H700C560 120 560 300 420 470S120 640 -40 700z" fill="url(#wg1)" filter="url(#wsoft)"/>'
      + '<path d="M700 -40C560 120 560 300 420 470S120 640 -40 700" fill="none" stroke="#fff6ea" stroke-opacity=".75" stroke-width="3" filter="url(#wglow)"/>'
      + '<path d="M820 -40C760 180 900 360 1120 470S1500 640 1560 760" fill="none" stroke="#fffaf2" stroke-opacity=".8" stroke-width="3" filter="url(#wglow)"/>'
      + '<path d="M-40 140C260 60 470 260 640 520S980 1010 1560 900" fill="none" stroke="#efe3d6" stroke-opacity=".55" stroke-width="2.5" filter="url(#wglow)"/>'
      + '<path d="M1060 1040C1120 860 1280 760 1560 720V1040z" fill="#2a2733" opacity=".55" filter="url(#wsoft)"/>'
      + '<path d="M-40 520C180 430 330 520 470 700S700 1000 820 1040H-40z" fill="url(#wg3)" opacity=".55" filter="url(#wsoft)"/>'
      + '<path d="M-40 520C180 430 330 520 470 700S700 1000 820 1040" fill="none" stroke="#f3e8dc" stroke-opacity=".45" stroke-width="2" filter="url(#wglow)"/>'
      + '<path d="M900 -40C900 120 1010 250 1200 330S1500 420 1560 520" fill="none" stroke="#fffaf2" stroke-opacity=".5" stroke-width="1.6" filter="url(#wglow)"/>'
      + '<path d="M560 -40C470 130 470 250 360 400S90 560 -40 580" fill="none" stroke="#fff6ea" stroke-opacity=".35" stroke-width="1.6" filter="url(#wglow)"/>'
      + '<rect width="1512" height="982" fill="url(#wvig)"/>'
      + '</svg>';
  }

  // the whole screen at time t
  function desktop(o) {
    o = o || {};
    const size = o.size || M.screen, t = o.t || 0;
    return '<div class="mac-root" style="width:' + size[0] + 'px;height:' + size[1] + 'px">'
      + wallpaper(Object.assign({size}, o.wallpaper || {}))
      + (o.windows || []).join('')
      + (o.dock === false ? '' : dock(Object.assign({size, t}, o.dock || {})))
      + (o.menu === false ? '' : menuBar(Object.assign({size}, o.menu || {})))
      + (o.notch ? '<div class="mac-notch" style="left:' + r2((size[0] - M.menu.notchW) / 2) + 'px;width:' + M.menu.notchW + 'px;height:' + M.menu.h + 'px"></div>' : '')
      + '</div>';
  }

  function css() {
    const W = M.win, glassF = 'blur(' + M.glass.blur + 'px) saturate(' + M.glass.sat + ')';
    return `.mac-root{position:relative;overflow:hidden;font-family:-apple-system,BlinkMacSystemFont,system-ui,sans-serif;-webkit-font-smoothing:antialiased;font-feature-settings:"tnum" 0;color:#000}
.mac-root *{box-sizing:border-box;margin:0;padding:0}
.mac-wall{position:absolute;left:0;top:0;width:100%;height:100%;display:block;object-fit:cover}
.mac-menubar{position:absolute;left:0;top:0;display:flex;align-items:center;justify-content:space-between;font-size:${M.menu.font}px;letter-spacing:-0.08px;padding:0 ${M.menu.inset}px;white-space:nowrap}
.mac-menubar.mac-dark{color:rgba(0,0,0,0.88)}.mac-menubar.mac-light{color:#fff;text-shadow:0 0 6px rgba(0,0,0,0.18)}
.mac-menus{display:flex;align-items:center;gap:${M.menu.gap}px}.mac-menus b{font-weight:700;margin-left:${r2(M.menu.appX - M.menu.inset - M.menu.logoW - M.menu.gap)}px}
.mac-apple{font-size:16px;width:${M.menu.logoW}px;display:inline-block;text-align:center;line-height:1;transform:translateY(-0.5px)}
.mac-status{display:flex;align-items:center;gap:${M.menu.statusGap}px}.mac-st{display:flex;align-items:center;font-style:normal}.mac-clock{margin-left:-${M.menu.statusGap - 17}px}
.mac-dock{position:absolute;background:rgba(255,255,255,${M.glass.dock});-webkit-backdrop-filter:${glassF};backdrop-filter:${glassF};box-shadow:${M.glass.rim}}
.mac-sep{position:absolute;width:1px;background:rgba(0,0,0,0.22)}
.mac-tile{position:absolute}.mac-icon{display:block;width:100%;height:100%}
.mac-tile:active .mac-icon,.mac-pressed .mac-icon{filter:brightness(${M.dock.pressed})}
.mac-label{position:absolute;transform:translate(-50%,-100%);display:none;flex-direction:column;align-items:center;pointer-events:none}
.mac-label span{height:${M.label.h}px;line-height:${M.label.h}px;padding:0 ${M.label.pad}px;border-radius:${M.label.h / 2}px;font-size:${M.label.font}px;letter-spacing:-0.15px;white-space:nowrap;background:rgba(255,255,255,${M.label.glass});-webkit-backdrop-filter:${glassF};backdrop-filter:${glassF};color:rgba(0,0,0,0.85);box-shadow:inset 0 0.5px 0 rgba(255,255,255,0.45)}
.mac-tail{display:block;width:20px;height:8px;clip-path:path('${TAIL_PATH}');background:rgba(255,255,255,${M.label.glass});-webkit-backdrop-filter:${glassF};backdrop-filter:${glassF};margin-bottom:-${r2(8 - M.label.tail)}px}
.mac-cal{position:relative;display:block}.mac-cal img,.mac-cal svg{position:absolute;left:0;top:0;width:100%;height:100%}
.mac-label.mac-on,.mac-tile:hover+.mac-label{display:flex}
.mac-dot{position:absolute;border-radius:50%;background:rgba(0,0,0,0.78)}
.mac-notch{position:absolute;top:0;background:#000;border-radius:0 0 8px 8px}
.mac-window{position:absolute;border-radius:${W.radius}px;background:#fff;box-shadow:${W.shadow};overflow:hidden}
.mac-content{position:absolute;right:0;bottom:0;overflow:hidden}
.mac-titlebar{position:absolute;left:0;right:0;top:0;display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:700;color:rgba(0,0,0,0.66);box-shadow:0 0.5px 0 rgba(0,0,0,0.1)}
.mac-titlebar span{position:absolute;left:84px}
.mac-toolbar{position:absolute;right:0;top:0;display:flex;align-items:center;padding:0 8px;gap:12px;box-shadow:0 0.5px 0 rgba(0,0,0,0.1);background:#fff}
.mac-title{font-size:15px;font-weight:700;color:rgba(0,0,0,0.70);flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mac-title-pad{padding-left:76px}
.mac-glass{height:${W.button}px;display:flex;align-items:center;justify-content:center;background:rgba(255,255,255,0.88);border-radius:${W.button / 2}px;box-shadow:0 0 0 0.5px rgba(0,0,0,0.10),0 1px 4px rgba(0,0,0,0.08);color:rgba(0,0,0,0.85)}
.mac-round{width:${W.button}px}.mac-capsule{padding:0 4px}.mac-capsule span{width:34px;display:flex;justify-content:center}
.mac-side{position:absolute;left:0;top:0;bottom:0;background:#ededed;font-size:13px}
.mac-side-btn{position:absolute;top:8px;width:${W.button}px;background:rgba(255,255,255,0.55)}
.mac-side-h{font-size:11px;font-weight:600;color:#a0a0a0;padding:3px 0 3px 14px;line-height:13px}
.mac-row{display:flex;align-items:center;height:${W.rowH}px;margin:0 10px;padding-left:8px;border-radius:8px;gap:9px;color:#000}
.mac-row-g{width:20px;display:flex;justify-content:center;color:#0575fa}
.mac-sel{background:#2f6eed;color:#fff;font-weight:600}.mac-sel .mac-row-g{color:#fff}
.mac-lights{position:absolute}
.mac-tl{position:absolute;width:${W.light}px;height:${W.light}px;border-radius:50%}
.mac-tl svg{position:absolute;left:0;top:0;width:100%;height:100%;visibility:hidden}.mac-lights:hover svg,.mac-lights.mac-on svg{visibility:visible}
.mac-tl-close{background:radial-gradient(circle at 50% 80%,#e99a90,#eb7a6c 62%,#ec7668);box-shadow:inset 0 0 0 0.5px rgba(180,20,15,0.3),inset 0.7px 0 0.5px rgba(170,10,10,0.6),inset -0.7px 0 0.5px rgba(170,10,10,0.6),inset 0 -0.5px 0.5px rgba(170,10,10,0.35),0 0.5px 1px rgba(0,0,0,0.12)}
.mac-tl-min{background:radial-gradient(circle at 50% 80%,#f8d86a,#f2c052 62%,#f1bb4c);box-shadow:inset 0 0 0 0.5px rgba(170,100,10,0.3),inset 0.7px 0 0.5px rgba(150,60,5,0.6),inset -0.7px 0 0.5px rgba(150,60,5,0.6),inset 0 -0.5px 0.5px rgba(150,60,5,0.35),0 0.5px 1px rgba(0,0,0,0.12)}
.mac-tl-zoom{background:radial-gradient(circle at 50% 80%,#aedb8c,#84cc55 62%,#7cc94b);box-shadow:inset 0 0 0 0.5px rgba(20,110,20,0.3),inset 0.7px 0 0.5px rgba(10,80,10,0.6),inset -0.7px 0 0.5px rgba(10,80,10,0.6),inset 0 -0.5px 0.5px rgba(10,80,10,0.35),0 0.5px 1px rgba(0,0,0,0.12)}
.mac-inactive .mac-lights:not(:hover):not(.mac-on) .mac-tl{background:#dcdcdc;box-shadow:inset 0 0 0 0.5px rgba(0,0,0,0.12)}
.mac-menus>span,.mac-menus>b{position:relative}
.mac-drop{position:absolute;left:${M.drop.dx}px;padding:${M.drop.pad}px 0;border-radius:${M.drop.radius}px;background:rgba(255,255,255,${M.drop.glass});-webkit-backdrop-filter:${glassF};backdrop-filter:${glassF};box-shadow:${M.drop.shadow},inset 0 0 0 0.5px rgba(255,255,255,0.9);font-size:${M.drop.font}px;font-weight:400;letter-spacing:-0.08px;color:#000;text-shadow:none;white-space:nowrap;width:max-content}
.mac-mi{display:flex;align-items:center;height:${M.drop.row}px;margin:0 ${M.drop.inset}px;padding-left:${M.drop.textX - M.drop.inset}px;border-radius:${M.drop.hlRadius}px}
.mac-mt{flex:1;padding-right:${M.drop.gap}px}
.mac-mods{display:flex;justify-content:flex-end;color:rgba(0,0,0,0.26)}.mac-mods i{font-style:normal;width:${M.drop.modW}px;text-align:center}
.mac-key{width:12px;margin:0 ${r2(M.drop.keyC - 6 - M.drop.inset)}px 0 ${r2(M.drop.modsEnd - M.drop.keyC - 6)}px;text-align:center;color:rgba(0,0,0,0.26);display:flex;justify-content:center}
.mac-mi .mac-key svg{color:#000}
.mac-dis{color:rgba(0,0,0,0.26)}
.mac-mi.mac-hl,.mac-mi:not(.mac-dis):hover{background:#3478f6;color:#fff}.mac-mi.mac-hl span,.mac-mi:not(.mac-dis):hover span,.mac-mi.mac-hl .mac-key svg,.mac-mi:not(.mac-dis):hover .mac-key svg{color:#fff}
.mac-msep{height:${M.drop.sep}px;margin:0 ${M.drop.sepInset}px;background:linear-gradient(rgba(0,0,0,0.098),rgba(0,0,0,0.098)) 0 ${M.drop.sepLine}px/100% 1px no-repeat}`;
  }

  return {M, APPS, magnify, bounce, dockLayout, icon, menuBar, dock, window: win, wallpaper, desktop, css, opening, load, app, dockApps,
    get real() { return !!REAL; }};
}));
