#!/usr/bin/env python3
"""toon_foley — the sound of a toon film (assets/html/toon), made from what the page itself knows.

    python3 scripts/toon_foley.py <film_dir> [--page film.html] [--out audio/sfx.wav] [--steps] [--list]

By itself: a pop for each bubble, paper for each card; with --steps also a step for every foot that lands and a hoof for
every hoof (the kit knows where each one is), as loud as the walker is big in the frame and from their side. From the page: each
shot's `bed` (the air of the place) and `floor` (what is walked on), and its `sounds: (F) => [[second, name, dB], ...]` for
what visibly happens. Knocks, steps, cloth, air and water are synthesised here, the same every time. Animals, horns, drums
and crowds are RECORDINGS (scripts/soundlib.py `foley_map`, fetched once with `soundlib.py fetch`, free licences), another
take at each use; without the library they are LEFT OUT and named, and what was used is in audio/sfx.credits.json.
Then `mix.py --voice ... --sfx audio/sfx.wav`. Listen before delivery: no check here has ears.

WHY. Hand-written cue lists drift from the picture at every re-time; what is read from the page cannot. Steps are asked for
(--steps): they were on in every film until a listener asked for them, and the hooves, to go from an 11-minute history told
by a voice (2026-12-31): under a narrator hundreds of small knocks are only noise. They serve a scene without a voice, where a
walk is what happens; a crowd is then one rustle, not two hundred feet. An elephant, a horse and trumpets built from sine waves were heard at once for what they were
("is it imitating an elephant?", 2026-12-30, eight of them in 47 s): a living voice is a recording or it is silence, and once
or twice in a scene.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import soundlib  # noqa: E402

try:
    import numpy as np
    from scipy.signal import butter, sosfilt
except ImportError as e:
    raise SystemExit("toon_foley: needs numpy and scipy (%s)" % e)

SR = 48000
USAGE = "usage: toon_foley.py <film_dir> [--page film.html] [--out audio/sfx.wav] [--steps] [--list]"
STEP_DB, HOOF_DB, POP_DB, CARD_DB, BED_DB = -27, -22, -21, -24, -38
GAP = 0.055              # seconds between two steps heard apart: a squad falls together, not as a rattle


def band(x, lo, hi):
    return sosfilt(butter(2, [lo, min(hi, SR * .45)], "bandpass", fs=SR, output="sos"), x)


def norm(x):
    return x / (np.abs(x).max() + 1e-9)


def _t(d):
    return np.arange(int(d * SR)) / SR


def _noise(rng, d):
    return rng.standard_normal(int(d * SR))


def seq(parts):
    """several short sounds, [(second, sound), ...], as one"""
    out = np.zeros(max(int(t * SR) + len(x) for t, x in parts))
    for t, x in parts:
        out[int(t * SR):int(t * SR) + len(x)] += x
    return norm(out)


def tone(rng, d, f, decay, body=1.0, hiss=.3, lo=900, hi=5000, hd=90, fall=0.0):
    """a struck thing: a falling tone and a burst of noise"""
    t = _t(d)
    return norm(body * np.sin(2 * np.pi * f * (t - fall * t * t / 2)) * np.exp(-t * decay) + hiss * band(_noise(rng, d), lo, hi) * np.exp(-t * hd))


def small(x):
    """a deep sound a phone can play too: its overtones over 250 Hz, from a hard-driven copy, laid on top"""
    return norm(x + .55 * norm(sosfilt(butter(2, 250, "highpass", fs=SR, output="sos"), np.tanh(5 * x))))


def sweep(rng, d, a, b, up=True):
    u = np.linspace(0, 1, int(d * SR))
    v = u if up else 1 - u
    x = _noise(rng, d)
    return norm((band(x, a, a * 2.2) * (1 - v) + band(x, b * .5, b) * v) * np.sin(u * np.pi) ** 1.2)


def glide(rng, d, f0, f1, decay, power=.7, harm=0.0):
    t = _t(d)
    f = f0 + (f1 - f0) * (t / d) ** power
    p = 2 * np.pi * np.cumsum(f) / SR
    return norm((np.sin(p) + harm * np.sin(2 * p) + harm * .6 * np.sin(3 * p)) * np.exp(-t * decay) * np.minimum(1, t / .004))


# name -> (what it is, sound). `rng` differs at each use, so two alike are never the same sample
SOUNDS = {
    "tap": ("a light knock", lambda r: tone(r, .09, r.uniform(190, 240), 48, 1, .35, hd=130)),
    "thud": ("something heavy lands", lambda r: small(tone(r, .36, 128, 14, 1, .5, 220, 1600, 30, .9))),
    "boom": ("a blow far bigger than a person", lambda r: small(tone(r, 1.4, 62, 4.2, 1, .7, 60, 700, 6, .25))),
    "pop": ("something appears", lambda r: glide(r, .085, r.uniform(310, 360), r.uniform(820, 920), 26)),
    "blip": ("a small thing is right", lambda r: glide(r, .16, 660, 990, 16, .4)),
    "click": ("a switch, a hand of a clock", lambda r: tone(r, .035, 1250, 190, .5, 1, 1800, 7000, 260)),
    "whoosh": ("a thing flies past", lambda r: sweep(r, .42, 500, 3800)),
    "swish": ("a sleeve, a sword through air", lambda r: sweep(r, .20, 900, 5200)),
    "drop": ("a thing falls out of the air", lambda r: glide(r, .42, 900, 240, 3.4, 1.2)),
    "scratch": ("a pen, a brush on stone", lambda r: norm(band(_noise(r, .16) * (.35 + np.repeat(r.random(161), 48)[:int(.16 * SR)] ** 2), 1400, 6200) * np.sin(np.linspace(0, np.pi, int(.16 * SR))))),
    "scrape": ("a heavy thing dragged over a floor", lambda r: norm(band(_noise(r, .8) * (.3 + np.repeat(r.random(801), 48)[:int(.8 * SR)] ** 3), 180, 1500) * np.sin(np.linspace(0, np.pi, int(.8 * SR))) ** .5)),
    "paper": ("a sheet, a card, a page", lambda r: norm(band(_noise(r, .22) * np.repeat(r.random(221) ** 2, 48)[:int(.22 * SR)], 1800, 8000) * np.sin(np.linspace(0, np.pi, int(.22 * SR))) ** .6)),
    "dig": ("a pick, a hammer on rock", lambda r: norm(tone(r, .18, r.uniform(1700, 2100), 42, .55, 1, 1200, 6000, 60)[:int(.18 * SR)])),
    "crack": ("wood or stone breaks", lambda r: seq([(k * .035, tone(r, .20, r.uniform(300, 900), 60, .4, 1, 500, 5000, 80) * .9 ** k) for k in range(5)])),
    "crumble": ("rubble slides down", lambda r: seq([(r.uniform(0, .75), tone(r, .10, r.uniform(240, 700), 60, .5, 1, 400, 3500, 90) * r.uniform(.3, 1)) for _ in range(26)])),
    "clang": ("metal on metal", lambda r: norm(sum(np.sin(2 * np.pi * f * _t(.7)) * np.exp(-_t(.7) * d) for f, d in ((1180 * r.uniform(.96, 1.05), 9), (1973, 12), (2790, 16), (4120, 22))) + .6 * band(_noise(r, .7), 2000, 8000) * np.exp(-_t(.7) * 70))),
    "shield": ("a blow on a shield", lambda r: norm(tone(r, .30, 210, 24, 1, .8, 400, 3000, 50) + .25 * np.sin(2 * np.pi * 940 * _t(.30)) * np.exp(-_t(.30) * 30))),
    "arrow": ("an arrow passes", lambda r: norm(sweep(r, .30, 1800, 6500, False))),
    "munch": ("somebody chews", lambda r: seq([(k * .17 + r.uniform(0, .03), tone(r, .09, r.uniform(150, 260), 60, .35, 1, 700, 4200, 70) * (1 - .12 * k)) for k in range(4)])),
    "blow": ("breath let go", lambda r: norm(band(_noise(r, .9), 260, 2100) * np.sin(np.linspace(0, np.pi, int(.9 * SR))) ** .7 * (.8 + .2 * np.sin(2 * np.pi * 9 * _t(.9))))),
    "stretch": ("a skin, a rope, wood under load", lambda r: norm(np.sin(2 * np.pi * np.cumsum(150 + 170 * (_t(.7) / .7) ** 2 + 18 * np.sin(2 * np.pi * 23 * _t(.7))) / SR) * np.sin(np.linspace(0, np.pi, int(.7 * SR))) ** .6 * (.55 + .45 * np.repeat(r.random(701), 48)[:int(.7 * SR)]))),
    "snap": ("something taut lets go", lambda r: seq([(0, tone(r, .05, 1500, 150, .4, 1, 1200, 8000, 200)), (.012, glide(r, .16, 420, 170, 22) * .8)])),
    "growl": ("an empty stomach", lambda r: small(norm(np.sin(2 * np.pi * np.cumsum(105 + 42 * np.sin(2 * np.pi * 1.6 * _t(1.1)) + 16 * np.repeat(r.random(111), 480)[:int(1.1 * SR)]) / SR) * np.sin(np.linspace(0, np.pi, int(1.1 * SR))) * (.6 + .4 * np.sin(2 * np.pi * 17 * _t(1.1)))))),
    "pour": ("a liquid runs into a vessel", lambda r: seq([(k * .045, glide(r, .07, f, f * 1.35, 34) * .6) for k, f in enumerate(np.linspace(330, 620, 24) * r.uniform(.85, 1.2, 24))])),
    "splash": ("into water", lambda r: norm(band(_noise(r, .75), 350, 4200) * np.exp(-_t(.75) * 6) * np.minimum(1, _t(.75) / .02) * (.6 + .4 * np.repeat(r.random(751), 48)[:int(.75 * SR)]))),
    "bubbles": ("bubbles rise", lambda r: seq([(k * .09, glide(r, .08, f, f * 1.7, 30)) for k, f in enumerate(r.uniform(300, 700, 8))])),
    "bell": ("a bell", lambda r: norm(sum(a * np.sin(2 * np.pi * 523 * m * _t(1.8)) * np.exp(-_t(1.8) * d) for m, a, d in ((1, 1, 2), (2, .6, 3), (2.76, .5, 4), (5.4, .25, 8))))),
    "ring": ("an alarm clock", lambda r: norm(np.sign(np.sin(2 * np.pi * 24 * _t(.6))) * .5 * np.sin(2 * np.pi * 2350 * _t(.6)) + np.sin(2 * np.pi * 2960 * _t(.6)) * np.exp(-_t(.6) * 2))),
    "door": ("a door shuts", lambda r: norm(np.concatenate([.25 * sweep(r, .30, 300, 900), tone(r, .45, 96, 13, 1, .9, 150, 1800, 30)]))),
    "gasp": ("a crowd draws breath", lambda r: norm(sweep(r, .5, 700, 3000))),
    "rocket": ("engines", lambda r: norm(band(_noise(r, 2.4), 60, 1500) * np.minimum(1, _t(2.4) / .25) * np.minimum(1, (2.4 - _t(2.4)) / .8))),
    "signal": ("a radio message", lambda r: seq([(k * .10, glide(r, .06, 1500, 1540, 20, 1)) for k in range(4)])),
}
# what is walked on: (the tone's pitch, its share, the grit's band)
FLOORS = {"earth": (118, .8, 300, 2200), "stone": (190, .7, 900, 5200), "wood": (150, 1.0, 400, 2400), "sand": (90, .25, 700, 4200), "grass": (100, .35, 1200, 5600), "snow": (95, .2, 1600, 7000), "mud": (84, .5, 220, 1700), "water": (120, .2, 400, 3400)}
# the air of a place: (what it is, band, how it moves: swell seconds, depth)
BEDS = {"room": ("a quiet room", (70, 420), 9, .15), "wind": ("open country", (160, 900), 5, .6), "sea": ("waves on a shore", (180, 2600), 6.5, .85), "rain": ("rain", (900, 8000), 7, .15), "river": ("a wide river, slow", (240, 1700), 3.4, .3), "street": ("a town, far", (90, 900), 4, .3),
        "night": ("night, crickets", (120, 500), 8, .3), "deep": ("under water", (40, 260), 5, .5), "space": ("no air: a low hum", (45, 160), 11, .3), "crowd": ("many people, far", (250, 1500), 3, .35), "fire": ("a fire", (120, 1600), 1.1, .4)}


def bed(name, n, rng):
    _, (lo, hi), per, depth = BEDS[name]
    t = np.arange(n) / SR
    x = norm(band(rng.standard_normal(n), lo, hi)) * (1 - depth * (.5 + .5 * np.cos(2 * np.pi * t / per + rng.uniform(0, 6))))
    if name == "night":
        x = x + .5 * np.sin(2 * np.pi * 4300 * t) * (np.sin(2 * np.pi * 33 * t) > 0) * (np.sin(2 * np.pi * .9 * t) > .55)
    if name == "fire":
        k = rng.integers(0, n, max(1, int(n / SR * 9)))
        c = np.zeros(n)
        c[k] = rng.uniform(.3, 1, len(k))
        x = x + 6 * band(c, 900, 6000)
    return x / 3.0                         # a bed is judged by its body, not by its peak


def footstep(rng, floor, weight):
    f, body, lo, hi = FLOORS[floor]
    d = .10 + .10 * weight
    return tone(rng, d, f / (1 + 1.1 * weight) * rng.uniform(.92, 1.08), 40 - 22 * weight, body, 1 - .4 * weight, lo / (1 + weight), hi, 75 - 35 * weight)


def falls(frames, fps):
    """[(second, weight 0-1, dB under the loudest, pan -1..1)] of every foot and hoof that comes down, from Toon.frame()"""
    out, was = [], {}
    for i, f in enumerate(frames):
        now = {}
        for k, p in enumerate((f or {}).get("people", [])):
            if p["crowd"] or (p["on"] and p["y"] > .3):      # somebody carried does not walk
                continue
            key = (p["key"], p["z"])
            now[key] = p
            q = was.get(key)
            x = p["head"][0] / f["W"]
            if not q or not -.05 < x < 1.05:
                continue
            for s in (0, 1):
                moved = abs(p["x"] - q["x"]) > .004 or max(q["lift"]) > .10
                if q["lift"][s] > .012 >= p["lift"][s] and moved:
                    out.append((i / fps, .12 * p["tall"] / 1.7, 20 * np.log10(np.clip(p["px"] / (f["H"] * .42), .08, 1.2)), 2 * x - 1))
        for k, b in enumerate((f or {}).get("beasts", [])):
            key = ("beast", k, b["kind"], b["id"])
            now[key] = b
            q = was.get(key)
            x = (b["box"][0] + b["box"][2]) / 2 / f["W"]
            if q and b["falls"] is not None and q["falls"] is not None and b["falls"] != q["falls"] and -.1 < x < 1.1:
                out.append((i / fps, float(np.clip(b["h"] / 3.2, .1, 1)), 6 * (b["h"] > 2.2) + 20 * np.log10(np.clip((b["box"][3] - b["box"][1]) / (f["H"] * .55), .08, 1.2)), 2 * x - 1))
        was = now
    out.sort()
    keep = []
    for q in out:
        if keep and q[0] - keep[-1][0] < GAP:
            if q[2] > keep[-1][2]:
                keep[-1] = (keep[-1][0],) + q[1:]
        else:
            keep.append(q)
    return keep


def arrivals(frames, kind):
    """seconds a bubble or a card comes in: one more of them than the frame before"""
    n = [sum(q["kind"] == kind for q in (f or {}).get("notes", [])) for f in frames]
    return [i for i in range(1, len(n)) if n[i] > n[i - 1]]


def check(sounds, seconds):
    """stop on a name or a second the film cannot have, all of them at once and before the film is read: an 11-minute one takes 6 minutes"""
    names, bad = [*SOUNDS, *soundlib.foley_names()], []
    for s in sounds.get("shots") or []:
        bad += ["no %s %r; there are %s" % (k, s[k], " ".join(table)) for k, table in (("bed", BEDS), ("floor", FLOORS)) if s.get(k) and s[k] not in table]
    for c in sounds.get("cues") or []:
        if c[1] not in names:
            bad.append("no sound %r; there are %s" % (c[1], " ".join(names)))
        if not 0 <= c[0] < seconds:
            bad.append("%s at %.2f s lies outside the film (%.2f s)" % (c[1], c[0], seconds))
    if bad:
        raise SystemExit("toon_foley: " + "\n  ".join(dict.fromkeys(bad)))


def render(frames, fps, seconds, sounds, steps=False):
    """the stereo track (n, 2), what went into it, the recordings used, and the names left out (no library here)"""
    N = int(seconds * SR)
    out = np.zeros((N, 2))
    seen, ids, silent, nth = {}, [], [], {}
    recorded = soundlib.foley_names()
    check(sounds, seconds)
    shots = sounds.get("shots") or [{"start": 0, "end": seconds}]

    def put(t, x, db, pan=0.0, what=""):
        a = int(max(0, t) * SR)
        x = x[:max(0, N - a)] * 10 ** (db / 20)
        x[-288:] *= np.linspace(1, 0, len(x[-288:]))          # 6 ms: no click where a sound stops
        g = np.clip(pan, -1, 1) * .55
        out[a:a + len(x), 0] += x * np.sqrt((1 - g) / 2) * 1.414
        out[a:a + len(x), 1] += x * np.sqrt((1 + g) / 2) * 1.414
        seen[what] = seen.get(what, 0) + 1
    at = lambda t: next((s for s in reversed(shots) if t >= s["start"] - 1e-6), shots[0])                                     # noqa: E731
    i = 0
    while i < len(shots):                                # the same air runs on over a cut
        j = i
        while j + 1 < len(shots) and shots[j + 1].get("bed") == shots[i].get("bed"):
            j += 1
        if shots[i].get("bed"):
            a, b = shots[i]["start"], min(seconds, shots[j]["end"])
            n = int((b - a) * SR)
            e = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (.18 * SR))
            put(a, bed(shots[i]["bed"], n, np.random.default_rng(11 + i)) * e, BED_DB + 9, 0, "bed " + shots[i]["bed"])
        i = j + 1
    for k, (t, w, db, pan) in enumerate(falls(frames, fps) if steps else ()):
        put(t, footstep(np.random.default_rng(1000 + k), at(t).get("floor") or "earth", w), (HOOF_DB if w > .3 else STEP_DB) + db, pan, "hooves" if w > .3 else "steps")
    for kind, name, db in (("bubble", "pop", POP_DB), ("card", "paper", CARD_DB)):
        for k in arrivals(frames, kind):
            put(k / fps, SOUNDS[name][1](np.random.default_rng(k)), db, 0, name)
    for k, c in enumerate(sounds.get("cues") or []):
        t, name, db = c[0], c[1], c[2] if len(c) > 2 and c[2] is not None else -18
        if name in recorded:
            got = soundlib.foley(name, nth.get(name, 0), SR)
            nth[name] = nth.get(name, 0) + 1
            if got is None:
                silent.append(name)
                continue
            x, sid = got
            ids.append(sid)
        else:
            x = SOUNDS[name][1](np.random.default_rng(5000 + k))
        put(t, x, db, c[3] if len(c) > 3 else 0, name)
    peak = np.abs(out).max()
    return (out * min(1, .89 / peak) if peak else out), seen, ids, silent


def read(d, page):
    """(frames, fps, seconds, the page's filmSounds); the sounds first, so that a wrong name is told in seconds"""
    import _filmpage as fp
    import toon_qa
    tl = json.load(open(os.path.join(d, "timeline.json"), encoding="utf-8"))
    fps, seconds = _c.plan_fps(d), tl["duration"]
    port, srv = fp.serve(d)
    try:
        pg = fp.FilmPage(port, page)
        try:
            sounds = pg.ev("window.filmSounds || {}", False) or {}
        finally:
            pg.close()
    finally:
        srv.shutdown()
    check(sounds, seconds)
    frames, _ = toon_qa.read(d, page, [round(i / fps, 5) for i in range(int(seconds * fps))])
    if frames is None:
        raise SystemExit("toon_foley: %s does not use the toon kit" % page)
    return frames, fps, seconds, sounds


def main(argv):
    if "--list" in argv:
        print("sounds:\n" + "\n".join("  %-9s %s" % (k, v[0]) for k, v in SOUNDS.items()) + "\nrecorded (soundlib.py fetch):\n" + "\n".join("  %-9s %s" % q for q in soundlib.foley_names().items()) + "\nbeds:\n" + "\n".join("  %-9s %s" % (k, v[0]) for k, v in BEDS.items()) + "\nfloors: " + " ".join(FLOORS))
        return 0
    args = [a for a in argv if not a.startswith("--")]
    opt = lambda n, dflt: argv[argv.index(n) + 1] if n in argv else dflt                    # noqa: E731
    page, dst = opt("--page", "film.html"), opt("--out", "audio/sfx.wav")
    args = [a for a in args if a not in (page, dst)]
    if len(args) != 1 or not os.path.isfile(os.path.join(args[0], page)):
        print(USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    x, seen, ids, silent = render(*read(d, page), steps="--steps" in argv)
    dst = os.path.join(d, dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    from scipy.io import wavfile
    wavfile.write(dst, SR, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    cred = os.path.splitext(dst)[0] + ".credits.json"
    if ids:
        json.dump(soundlib.sfx_credits(ids), open(cred, "w", encoding="utf-8"), indent=1)
    elif os.path.isfile(cred):
        os.remove(cred)
    secs = len(x) / SR
    for k in sorted(set(soundlib.foley_names()) & set(seen)):
        if seen[k] > 2 and seen[k] > secs / 12:
            print("[toon_foley] NOTE %s %d times in %.0f s: keep the ones a viewer sees happen, the rest is a toy pressed again" % (k, seen[k], secs))
    if silent:
        print("[toon_foley] LEFT OUT, no recording here: %s. Fetch the library once (free): python3 scripts/soundlib.py fetch" % ", ".join(sorted(set(silent))))
    print("[toon_foley] %s: %.1f s, peak %.1f dB; %s" % (os.path.relpath(dst), len(x) / SR, 20 * np.log10(np.abs(x).max() + 1e-9), ", ".join("%s x%d" % q for q in sorted(seen.items(), key=lambda q: -q[1]))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
