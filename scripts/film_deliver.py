#!/usr/bin/env python3
"""film_deliver — finish and hand over a director-path film: the final encode (with a grain finish), the subtitles,
a cover image, and the copy to the user's Desktop.

    python3 scripts/film_deliver.py <film_dir> [--encode] [--frames work/frames] [--audio audio/mix.wav]
                                    [--grain 3] [--stale-ok REASON] [--no-copy]

--encode   <frames>/f_%05d.jpg + the mix -> the plan's video (final.mp4): H.264 High, preset medium (2.5x faster
           than slow and no worse: SSIM 0.992 vs 0.991 on the QR film, 2026-11-18), CRF 17, `aq-mode=3` (bits where a
           dark flat ground needs them), AAC 192k, faststart, and a fine temporal luma GRAIN (`--grain`, 0 = off).
           Then the DELIVERED true peak is measured: over the mix's ceiling (its .mix.json `tp`, else -2 dBTP; the AAC
           encode overshoots on bright transients), the mix is limited again by the overshoot and the audio alone
           re-encoded, once (`hold_true_peak`); a film already under it is left as encoded.
           Frames older than the page (film_status.PAGE_SRC: film.html, shots/, lib/, media/ ...) are VERIFIED: one
           in ten of them (and each range's last) is drawn again from the current page and compared (verify_stale).
           All alike: the edit reached none of them, they are encoded and logged. Any different: refused, with the
           frames that changed, their ranges and the re-render command; `--stale-ok "<reason>"` encodes them anyway,
           the reason written to NOTES.md and _renders.jsonl.
           WHY THE GRAIN: an 8-bit dark gradient encodes as visible steps; the Grok Bot night sky measured CAMBI 8.0
           (visible past 5) on 9 of 26 shots; with grain 3 the worst was 4.1 and the median 0.13, UI text unchanged.
Always:    `<video stem>.share.mp4`, the film small enough to send or host (CRF 19, under 95 MB; `share()`), delivered
           beside the master as "<name> - share.mp4"; `<video stem>.credits.txt`, the credit every sourced picture the
           page shows, its map data and the assets its 3D shots fetched are owed (imagefetch.credit_lines,
           geo.credit_lines, asset_fetch.credit_lines), delivered beside it.
Always:    `final.srt` beside the video: the captions film.html shows (its `[data-caption]` read through the film,
           `page_cues`), else from timeline.json (each line chunked by the classic renderer's caption rule, every
           chunk starting on its first word); `out.cover.png`, the film's cover — the final film's first hero shot at its
           settled moment, drawn by film.html with its captions hidden (`data-caption`); then
           scripts/deliver.py copies the film, its .srt and the cover to the Desktop (a re-delivery takes the clean
           name and moves the film's own earlier copy into work/superseded; a file the user made is never touched),
           and `remember` keeps a strip of six of its frames in ~/.topic-to-video/films/<film>.jpg (TTV_FILMS
           overrides): the films this skill delivered, which the next designer must not repeat; and
           scripts/user_profile.py `record` adds the film's choices (purpose, language, length, voice, music, aspect, look)
           to the user's profile, so the next intake offers them first.
--encode --from A --to B [--out F]: only frames A..B-1, with the film's sound at that time (audio/mix.wav, else
           audio/voice.wav), encoded as the film is, into work/range_A-B.mp4: a sequence to watch before assembly.
A stand-alone shot (no timeline.json and no mix; _plan.json optional) is delivered the same way, silent and without
subtitles: the video is the plan's, else final.mp4, and --frames may name a Blender clip's frames (blender_clip.py rgba/NNNN.png,
rendered --env so they are opaque) as well as film_frames.py's f_NNNNN.jpg.
Exit 0 done, 1 a step failed (named), 2 usage error / missing inputs.
"""
import functools
import glob
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import user_profile  # noqa: E402

_USAGE = ("usage: film_deliver.py <film_dir> [--encode] [--frames work/frames] [--audio audio/mix.wav] [--grain 3]"
          " [--stale-ok REASON] [--no-copy] | <film_dir> --encode --from A --to B [--out work/range_A-B.mp4]")


def _ts(t):
    h, m, s = int(t // 3600), int((t % 3600) // 60), t % 60
    return ("%02d:%02d:%06.3f" % (h, m, s)).replace(".", ",")


def srt(timeline):
    """SRT text for a director timeline: each line's captions by the classic chunker, timed on the line's words."""
    import render
    cues = []
    for ln in timeline.get("lines") or []:
        a, b = float(ln["start"]), float(ln["end"])
        words = [{"w": w["w"], "t": float(w["t"]) - a} for w in ln.get("words") or []]
        caps = render._captions_for({"narration": ln["text"], "duration": max(0.1, b - a)}, words or None)
        cues += [(a + c["start"], a + c["end"], c["text"]) for c in caps]
    return srt_text(cues)


def srt_text(cues):
    """SRT text of [(t0, t1, text)]."""
    out = []
    for n, (a, b, text) in enumerate(cues, 1):
        out += [str(n), "%s --> %s" % (_ts(a), _ts(b)), text, ""]
    return "\n".join(out)


CUE_STEP = 0.1      # s between readings of the page's caption


def page_cues(p, duration, step=CUE_STEP):
    """[(t0, t1, text)] the captions an open film page (_filmpage.FilmPage) itself shows: its `[data-caption]` element
    read every `step` s through the film, while visible; None when the page marks no caption element.
    WHY: the slide-maker intro's final.srt came from the classic chunker (32 cues) while its page burned 48
    phrase-split ones (2026-12-02); the subtitles and the animatic's captions are the ones the film shows."""
    texts = p.ev("""(async () => { if (!document.querySelector('[data-caption]')) return null; const out = [];
      for (let i = 0; i < %d; i++) { const r = window.seek(i * %r); if (r && r.then) await r;
        const e = document.querySelector('[data-caption]'), cs = e && getComputedStyle(e);
        out.push(e && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0.05 ? e.innerText : ''); }
      return out; })()""" % (int(duration / step) + 1, step), True)
    if texts is None:
        return None
    cues, cur, t0 = [], "", 0.0
    for i, raw in enumerate(texts + [""]):
        text = "\n".join(x.strip() for x in raw.splitlines() if x.strip())
        if text != cur:
            t = min(round(i * step, 3), duration)
            if cur and t > t0:
                cues.append((t0, t, cur))
            cur, t0 = text, t
    return cues


def page_captions(d, page, duration):
    """page_cues of <d>/<page> in a fresh page, or None (no page, or no `[data-caption]` on it)."""
    if not os.path.isfile(os.path.join(d, page)):
        return None
    import _filmpage as _fp
    port, srv = _fp.serve(d)
    try:
        p = _fp.FilmPage(port, page)
        try:
            return page_cues(p, duration)
        finally:
            p.close()
    finally:
        srv.shutdown()


def stale_frames(d, frames):
    """(the newest file the page draws from, [(first, last)] ranges of frame numbers older than it), by film_status's
    rule (PAGE_SRC, 1 s of slack); (None, []) when none is stale. WHY: twice in the slide-maker intro (2026-12-02)
    film.html was edited, only the shots believed changed were re-rendered, and the film was encoded; a full
    re-render then showed a fix (s21's list) missing from final.mp4."""
    import re
    import film_status
    src = [(os.path.getmtime(p), os.path.relpath(p, d)) for r in film_status.PAGE_SRC
           for p in glob.glob(os.path.join(d, r)) if os.path.isfile(p)]
    if not src:
        return None, []
    t, newest = max(src)
    old = sorted(int(m.group(1)) for f in glob.glob(os.path.join(frames, "f_*.jpg"))
                 for m in [re.search(r"f_(\d+)\.jpg$", f)] if m and os.path.getmtime(f) + 1 < t)
    ranges = []
    for n in old:
        if ranges and n == ranges[-1][1] + 1:
            ranges[-1][1] = n
        else:
            ranges.append([n, n])
    return (newest if ranges else None), [tuple(r) for r in ranges]


VERIFY_EVERY = 10   # one stale frame in ten (three a second), plus each range's last, is drawn again and compared
VERIFY_BLOCK = 16   # px; a 16 x 16 block whose mean differs by more than VERIFY_TOL grey levels is a changed picture
VERIFY_TOL = 3.0    # above the 1-px raster noise of two renders of one page, below any moved, recoloured or new word


def verify_stale(d, frames, ranges, page="film.html"):
    """Draw a sample of the stale frames from the CURRENT page and compare each with the frame on disk:
    ([sampled frame numbers], [(frame, worst block difference)] where they differ). WHY: in the Claude intro
    (2026-12-04) the page was edited eight times and the frames each edit touched were re-rendered by hand; every
    encode then needed a human --stale-ok "the rest cannot differ". Measured instead of believed: an edit that reaches
    a stale frame shows in its sample, and one that reaches none lets the old frames through as they are."""
    import tempfile
    import numpy as np
    from PIL import Image
    import _filmpage as _fp
    fps = _c.plan_fps(d)
    picks = sorted({f for a, b in ranges for f in list(range(a, b + 1, VERIFY_EVERY)) + [b]})
    changed = []
    port, srv = _fp.serve(d)
    try:
        p = _fp.FilmPage(port, page)
        try:
            with tempfile.TemporaryDirectory(prefix="verify_") as td:
                for f in picks:
                    tmp = os.path.join(td, "v.jpg")
                    p.seek(f / fps)
                    p.shot(tmp, "jpeg", 95)
                    a = np.asarray(Image.open(tmp).convert("L"), np.float32)
                    b = np.asarray(Image.open(os.path.join(frames, "f_%05d.jpg" % f)).convert("L"), np.float32)
                    if a.shape != b.shape:
                        changed.append((f, 255.0))
                        continue
                    h, w = (a.shape[0] // VERIFY_BLOCK) * VERIFY_BLOCK, (a.shape[1] // VERIFY_BLOCK) * VERIFY_BLOCK
                    dm = np.abs(a[:h, :w] - b[:h, :w]).reshape(h // VERIFY_BLOCK, VERIFY_BLOCK, w // VERIFY_BLOCK, VERIFY_BLOCK).mean((1, 3))
                    if dm.max() > VERIFY_TOL:
                        changed.append((f, float(dm.max())))
        finally:
            p.close()
    finally:
        srv.shutdown()
    return picks, changed


FRAME_PATTERNS = (("f_%05d.jpg", 0), ("%04d.png", 1))   # film_frames.py's (from 0); blender_clip.py's rgba/ (from 1)


def frame_pattern(frames):
    """(the frames' file pattern, its first number), or None when the folder holds neither kind."""
    for pat, first in FRAME_PATTERNS:
        if os.path.isfile(os.path.join(frames, pat % first)):
            return pat, first
    return None


AAC_KBPS = 320      # the most the sound of a delivered film takes


@functools.lru_cache(maxsize=None)
def aac_args():
    """The encoder of a delivered film's sound: Apple's where ffmpeg has it, else ffmpeg's own at a rate it copes with.
    WHY: at 192k ffmpeg's own `aac` broke the waveform for a few ms at 4 places of a 132 s voice (error up to 0.36 of
    full scale; in the delivered film 0.73, a true peak of -0.2 dBTP from a mix at -2.2); at 320k, and with `aac_at`,
    at none (2026-12-24)."""
    has = " aac_at " in subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return ("-c:a", "aac_at", "-b:a", "256k") if has else ("-c:a", "aac", "-b:a", "%dk" % AAC_KBPS)


def encode(d, frames, audio, video, grain, start=0, count=None):
    """`start` / `count`: a stretch of the frames only (film_qc --frames encodes a builder's shots the way the film is)."""
    pat, first = next(((p, f) for p, f in FRAME_PATTERNS if os.path.isfile(os.path.join(frames, p % (f + start)))),
                      frame_pattern(frames) or FRAME_PATTERNS[0])     # a stretch: the pattern its first frame has
    fps = _c.plan_fps(d)
    cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", "%g" % fps, "-start_number", str(first + start), "-i", os.path.join(frames, pat)]
    if audio:   # a stretch's sound is the film's sound at that time
        cmd += (["-ss", "%.4f" % (start / fps)] if start else []) + ["-i", audio]
    if count:   # an output option: before an input it was read as the audio's, and ffmpeg refused (2026-12-18)
        cmd += ["-frames:v", str(count)]
    cmd += ["-vf", _c.BT709_VF + (",noise=c0s=%d:c0f=t+u" % grain if grain > 0 else "")]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-x264-params", "aq-mode=3", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += [*aac_args(), "-shortest"]
    # written beside the video and moved into place when complete: a check reading the video while it was being
    # re-encoded read a truncated file ("the video could not be read", 2026-11-18)
    tmp = os.path.join(os.path.dirname(video), ".encoding." + os.path.basename(video))
    cmd += ["-movflags", "+faststart", tmp]
    try:
        subprocess.run(cmd, check=True)
        os.replace(tmp, video)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


DELIVERY_TP = -2.0    # SKILL.md §7: the DELIVERED film peaks at or under -2 dBTP (mix.py's default --tp)


def mix_tp(audio):
    """The true-peak ceiling the mix was made for: its <name>.mix.json's `tp` (mix.py), else DELIVERY_TP."""
    try:
        return float(json.load(open(os.path.splitext(audio)[0] + ".mix.json", encoding="utf-8"))["tp"])
    except (OSError, ValueError, KeyError, TypeError):
        return DELIVERY_TP


def hold_true_peak(video, audio, target):
    """The AAC encode can put a true peak back over the mix's ceiling: a bright transient overshoots (a recorded
    Kenney click, -2.2 dBTP in the mix, came out at -1.9, 2026-12-02). Measured on the DELIVERED file; when it is over,
    the mix is limited again with the overshoot as extra headroom and only the audio is re-encoded, once. A film
    already under its ceiling is not touched. Returns (delivered TP before, after) — after is None when untouched."""
    import check_av
    tp = check_av.delivery_audio(video)[2]
    if tp is None:
        raise OSError("the delivered true peak of %s could not be measured" % video)
    if tp <= target:
        return tp, None
    lim = os.path.join(os.path.dirname(video), ".tp_limited.wav")
    tmp = os.path.join(os.path.dirname(video), ".encoding." + os.path.basename(video))
    try:
        ceil = 10 ** ((target - (tp - target) - 0.2) / 20.0)      # the mix's own limiter sits 0.2 dB under its tp
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", audio, "-af",
                        "aresample=192000,alimiter=limit=%.5f:level=false:attack=1:release=50,aresample=48000" % ceil,
                        "-ar", "48000", lim], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", lim, "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", *aac_args(), "-shortest", "-movflags", "+faststart", tmp],
                       check=True)
        os.replace(tmp, video)
    finally:
        for f in (lim, tmp):
            if os.path.exists(f):
                os.remove(f)
    return tp, check_av.delivery_audio(video)[2]


CAPTION_SELECTORS = "[data-caption], #cap, #caption, #captions, .caption, .captions, #subtitle, .subtitle"


def _hero_time(d, plan):
    """Seconds into the film of the first hero shot's settled moment (85 % of it), from shot_plan.json's own start/end
    seconds. The old lookup matched the hero against `_plan.json` segment ids, which the documented segment format
    does not carry, so every cover fell back to the first shot (the earth-interior cover was the opening photo, its
    lower third empty ground, 2026-12-10)."""
    fps = float((plan or {}).get("fps", 30))
    sp = os.path.join(d, "shot_plan.json")
    if os.path.isfile(sp):
        shots = json.load(open(sp, encoding="utf-8"))
        shots = shots.get("shots") if isinstance(shots, dict) else shots
        h = next((s for s in shots or [] if s.get("hero") and "start" in s and "end" in s), None)
        if h:
            return float(h["start"]) + 0.85 * (float(h["end"]) - float(h["start"]))
    segs = (plan or {}).get("segments") or []
    seg = segs[0] if segs else None
    return (seg["start"] + 0.85 * (seg["end"] - seg["start"])) / fps if seg else 1.0


def cover(d, video, plan, out, page="film.html"):
    """The cover: the FINAL film's first hero shot at its settled moment, drawn by the page with its captions hidden
    (a design keyframe can be out of date by delivery: the Grok Bot cover showed a cast the film had replaced).
    The caption element is found by `data-caption` (or a common id/class) and its hiding confirmed; with no page, or
    no caption element found, it is the video's frame and the return says the cover carries a caption."""
    t = _hero_time(d, plan)
    if os.path.isfile(os.path.join(d, page)):
        import _filmpage as _fp
        port, srv = _fp.serve(d)
        try:
            p = _fp.FilmPage(port, page)
            try:
                p.seek(t)
                hid = p.ev("(() => { const els = [...document.querySelectorAll(%s)]; els.forEach(e => e.style.setProperty('visibility', 'hidden', 'important'));"
                           " return els.length; })()" % json.dumps(CAPTION_SELECTORS))
                p.ev("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))", True)
                if hid:
                    p.shot(out, "png")
                    return "the film's hero shot at %.2fs, captions hidden" % t
            finally:
                p.close()
        finally:
            srv.shutdown()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % t, "-i", video, "-frames:v", "1", out], check=True)
    return "the video's frame at %.2fs — WITH its caption (mark the page's caption element data-caption)" % t


SHARE_CRF = 19         # at 23 the copy people watch had lost 8-17 % of the master's fine detail (heartbeat film, 2026-12-23)
SHARE_CAP_MB = 95      # under GitHub's 100 MB file limit and most chat apps' video limits


def share(video, cap_mb=SHARE_CAP_MB):
    """`<video stem>.share.mp4`: the same film small enough to send or host (CRF 19, the master's own sound, faststart), re-encoded
    to a bitrate under `cap_mb` when that is still larger. Kept while it is newer than the film. Returns its path.
    WHY: the MRI film's master (CRF 17 + grain) was 145 MB, over GitHub's 100 MB limit, and was re-encoded by hand for
    the showcase site (23 MB at CRF 23); every delivered film needs that copy."""
    out = os.path.splitext(video)[0] + ".share.mp4"
    if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(video):
        return out
    tmp = os.path.join(os.path.dirname(out), ".encoding." + os.path.basename(out))
    base = ["ffmpeg", "-v", "error", "-y", "-i", video, "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-vf", _c.BT709_VF, "-c:a", "copy",      # a second lossy pass gains nothing
            "-movflags", "+faststart"]
    try:
        subprocess.run(base[:8] + ["-crf", str(SHARE_CRF)] + base[8:] + [tmp], check=True)
        if os.path.getsize(tmp) > cap_mb * 1e6:
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                                       capture_output=True, text=True).stdout.strip())
            kbps = max(300, int(cap_mb * 8e3 * 0.95 / dur) - AAC_KBPS)
            subprocess.run(base[:8] + ["-b:v", "%dk" % kbps, "-maxrate", "%dk" % kbps, "-bufsize", "%dk" % (2 * kbps)] + base[8:] + [tmp],
                           check=True)
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return out


def films_dir():
    """Where the strips of delivered films live: ~/.topic-to-video/films (TTV_FILMS overrides)."""
    return os.environ.get("TTV_FILMS") or os.path.join(os.path.expanduser("~"), ".topic-to-video", "films")


def remember(d, video):
    """A strip of six frames from the delivered film (evenly spaced, 3x2 at 480x270) in films_dir()/<film>.jpg, so the
    next film's designer can see every film this skill delivered and design away from them (no anchor bias:
    agents/film-designer.md, 2026-11-26). Returns its path."""
    from PIL import Image
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                               capture_output=True, text=True, check=True).stdout.strip())
    sheet = Image.new("RGB", (3 * 480, 2 * 270))
    for k in range(6):
        png = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % (dur * (2 * k + 1) / 12), "-i", video,
                              "-frames:v", "1", "-vf", "scale=480:270", "-f", "image2pipe", "-vcodec", "png", "-"],
                             capture_output=True, check=True).stdout
        import io
        sheet.paste(Image.open(io.BytesIO(png)).convert("RGB"), ((k % 3) * 480, (k // 3) * 270))
    os.makedirs(films_dir(), exist_ok=True)
    out = os.path.join(films_dir(), os.path.basename(os.path.normpath(d)) + ".jpg")
    sheet.save(out, quality=82)
    return out


def encode_range(d, vals):
    """--encode --from A --to B: frames A..B-1 with the film's sound at that time (audio/mix.wav, else the voice
    audio/voice.wav, else --audio) into --out (default work/range_A-B.mp4), encoded as the film is. Nothing else is
    delivered: a sequence or a shot to watch and send for review before the film is assembled."""
    if vals["from"] is None or vals["to"] is None:
        print("film_deliver: a range needs both --from A and --to B (frames A..B-1)", file=sys.stderr)
        return 2
    a, b = int(vals["from"]), int(vals["to"])
    frames = os.path.join(d, vals["frames"] or os.path.join("work", "frames"))
    pat = next(((p, f) for p, f in FRAME_PATTERNS if os.path.isfile(os.path.join(frames, p % (f + a)))), None)
    if b <= a or not pat:
        print("film_deliver: --from %d --to %d: %s" % (a, b, "an empty range" if b <= a else
                                                       "frame %d is not rendered in %s" % (a, frames)), file=sys.stderr)
        return 2
    missing = [n for n in range(a, b) if not os.path.isfile(os.path.join(frames, pat[0] % (pat[1] + n)))]
    if missing:
        print("film_deliver: %d frame(s) of %d-%d not rendered in %s (first %d): film_frames.py --from %d --to %d"
              % (len(missing), a, b, frames, missing[0], a, b), file=sys.stderr)
        return 2
    audio = (os.path.join(d, vals["audio"]) if vals["audio"] else
             next((p for p in (os.path.join(d, "audio", n) for n in ("mix.wav", "voice.wav")) if os.path.isfile(p)), None))
    out = os.path.join(d, vals["out"] or os.path.join("work", "range_%d-%d.mp4" % (a, b)))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    encode(d, frames, audio, out, int(vals["grain"] or 3), start=a, count=b - a)
    print("[film_deliver] frames %d-%d (%.2f s)%s -> %s" % (a, b - 1, (b - a) / _c.plan_fps(d),
          " with %s" % os.path.relpath(audio, d) if audio else ", silent (no audio/mix.wav or audio/voice.wav)", out))
    return 0


def main(argv):
    _c.refuse_unknown(argv, valued=("frames", "audio", "grain", "stale-ok", "from", "to", "out"),
                      switches=("encode", "no-copy"), usage=_USAGE)
    vals = {k: _c.argflag(argv, k, None) for k in ("frames", "audio", "grain", "stale-ok", "from", "to", "out")}
    args = [a for a in argv if not a.startswith("--") and a not in vals.values()]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    if vals["from"] is not None or vals["to"] is not None:
        return encode_range(d, vals)
    pp, tp = os.path.join(d, "_plan.json"), os.path.join(d, "timeline.json")
    audio = os.path.join(d, vals["audio"] or os.path.join("audio", "mix.wav"))
    if os.path.isfile(audio) and not os.path.isfile(tp):
        print("film_deliver: a film with a mix needs its timeline.json in %s (its subtitles)" % d, file=sys.stderr)
        return 2
    plan = json.load(open(pp, encoding="utf-8")) if os.path.isfile(pp) else {}
    video = os.path.join(d, plan.get("video", "final.mp4"))
    try:
        if "--encode" in argv:
            frames = os.path.join(d, vals["frames"] or os.path.join("work", "frames"))
            if not frame_pattern(frames):
                print("film_deliver: no frames in %s (render them with scripts/film_frames.py)" % frames, file=sys.stderr)
                return 2
            newest, old = stale_frames(d, frames)
            changed = []
            if old and os.path.isfile(os.path.join(d, "film.html")):
                picks, changed = verify_stale(d, frames, old)
                if not changed:
                    # the edit reached none of them: they are the current picture, and say so on disk
                    import render_ledger
                    for a, b in old:
                        for f in range(a, b + 1):
                            os.utime(os.path.join(frames, "f_%05d.jpg" % f))
                    why = ("verified %d stale frame range(s) (older than %s): %d sampled frames drawn again from the "
                           "page match the frames on disk" % (len(old), newest, len(picks)))
                    render_ledger.log(d, "film_deliver.py", len(picks), "-", why, stale=old)
                    print("[film_deliver] %s" % why)
                    old = []
            if old and not vals["stale-ok"]:
                n = len(glob.glob(os.path.join(frames, "f_*.jpg")))
                fps = _c.plan_fps(d)
                where = (" The page now draws these differently: %s." % ", ".join(
                    "f_%05d (%.2f s)" % (f, f / fps) for f, _ in changed[:10]) + (" …" if len(changed) > 10 else "")) if changed else ""
                print("film_deliver: %d of %d frames are older than %s (edited after they were rendered): %s.%s Encoding "
                      "them would ship the old picture. Re-render the whole film (about %d s), or the shots around the "
                      "frames named, then encode again:\n"
                      "  python3 %s %s --workers 4\nEncode them anyway only with --stale-ok \"<why they cannot "
                      "differ>\" (written to NOTES.md and _renders.jsonl)." % (
                          sum(b - a + 1 for a, b in old), n, newest,
                          ", ".join("f_%05d-%05d" % r if r[0] != r[1] else "f_%05d" % r[0] for r in old[:8])
                          + (", …" if len(old) > 8 else ""), where, max(10, round(n * 0.024)),
                          os.path.join(os.path.dirname(os.path.abspath(__file__)), "film_frames.py"), d), file=sys.stderr)
                return 1
            if old:
                import datetime
                import render_ledger
                why = "encoded %d stale frame range(s) (older than %s): %s" % (len(old), newest, vals["stale-ok"])
                render_ledger.log(d, "film_deliver.py", 0, "-", why, stale=old)
                with open(os.path.join(d, "NOTES.md"), "a", encoding="utf-8") as fh:
                    fh.write("\n- %s film_deliver: %s\n" % (datetime.date.today().isoformat(), why))
                print("[film_deliver] WARN %s (NOTES.md, _renders.jsonl)" % why)
            encode(d, frames, audio if os.path.isfile(audio) else None, video, int(vals["grain"] or 3))
            print("[film_deliver] encoded %s (grain %s)%s" % (os.path.relpath(video, d), vals["grain"] or 3,
                                                               "" if os.path.isfile(audio) else "  — NO AUDIO found"))
            if os.path.isfile(audio):
                target = mix_tp(audio)
                tp0, tp1 = hold_true_peak(video, audio, target)
                if tp1 is None:
                    print("[film_deliver] delivered true peak %.1f dBTP (ceiling %.1f)" % (tp0, target))
                else:
                    print("[film_deliver] delivered true peak %.1f dBTP after the AAC encode, over %.1f: the mix limited "
                          "%.1f dB lower and the audio re-encoded -> %.1f dBTP%s" % (
                              tp0, target, tp0 - target, tp1,
                              "" if tp1 <= target else "  STILL OVER: re-mix with a lower mix.py --tp"))
        if not os.path.isfile(video):
            print("film_deliver: no video at %s (pass --encode)" % video, file=sys.stderr)
            return 2
        sh = share(video)
        print("[film_deliver] %s  %.1f MB (to send or host; the master is %.1f MB)"
              % (os.path.relpath(sh, d), os.path.getsize(sh) / 1e6, os.path.getsize(video) / 1e6))
        import asset_fetch
        import geo
        import imagefetch
        pics, maps = imagefetch.credit_lines(d), geo.credit_lines(d)
        assets = [ln for ln in asset_fetch.credit_lines(d) if ln not in pics]     # a fetched asset the page shows: once
        if pics or maps or assets:
            cp = os.path.splitext(video)[0] + ".credits.txt"
            open(cp, "w", encoding="utf-8").write("".join("%s\n%s\n" % (h, "\n".join(x)) for h, x in (
                ("Pictures", pics), ("Maps", maps), ("Assets", assets)) if x))
            print("[film_deliver] %s  %d picture, %d map-data and %d asset credit(s)" % (
                os.path.relpath(cp, d), len(pics), len(maps), len(assets)))
        if os.path.isfile(tp):
            tl = json.load(open(tp, encoding="utf-8"))
            cues = page_captions(d, "film.html", float(tl.get("duration") or max(
                [float(ln["end"]) for ln in tl.get("lines") or []] or [0])))
            s = srt_text(cues) if cues else srt(tl)
            sp = os.path.splitext(video)[0] + ".srt"
            open(sp, "w", encoding="utf-8").write(s)
            print("[film_deliver] %s  %d caption(s), %s" % (os.path.relpath(sp, d), s.count(" --> "), "the page's own"
                  if cues else "the classic chunker (no [data-caption] text on film.html)"))
        else:
            print("[film_deliver] no subtitles: a stand-alone shot (no timeline.json)")
        how = cover(d, video, plan, os.path.join(d, "out.cover.png"))
        print("[film_deliver] out.cover.png  (%s)" % how)
        if "--no-copy" not in argv:
            import deliver
            for p in deliver.deliver(d):
                print("[film_deliver] delivered %s" % p)
            print("[film_deliver] remembered %s (the next designer designs away from it)" % remember(d, video))
            print("[film_deliver] profile: recorded %s" % user_profile.record(d, video)["film"])
    except user_profile.ProfileError as e:
        print("film_deliver: the film is delivered, the profile was NOT updated: %s" % e, file=sys.stderr)
        return 1
    except (subprocess.CalledProcessError, OSError) as e:
        print("film_deliver: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
