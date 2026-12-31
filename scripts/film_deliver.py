#!/usr/bin/env python3
"""film_deliver — finish and hand over a director-path film: the final encode (with a grain finish), the subtitles,
a cover image, and the copy to the user's Desktop.

    python3 scripts/film_deliver.py <film_dir> [--encode] [--frames work/frames] [--audio audio/mix.wav]
                                    [--grain 3] [--stale-ok REASON] [--no-copy | --copy-to FOLDER]

--encode   <frames>/f_%05d.jpg + the mix -> the plan's video (final.mp4): H.264 High, preset medium (2.5x faster
           than slow and no worse: SSIM 0.992 vs 0.991 on the QR film, 2026-11-18), CRF 17, `aq-mode=3` (bits where a
           dark flat ground needs them), AAC 192k, faststart, and a fine temporal luma GRAIN (`--grain`, 0 = off).
           Then the DELIVERED true peak is measured: over the mix's ceiling (its .mix.json `tp`, else -2 dBTP; the AAC
           encode overshoots on bright transients), the mix is limited again by the overshoot and the audio alone
           re-encoded, once (`hold_true_peak`); a film already under it is left as encoded.
           What is encoded is what is on disk NOW (scripts/made_from.py, by content). Every frame of the film must be
           there. Frames whose page, or any file the page loaded for them, changed since are drawn again first, all of
           them, and the ones that changed are named; on a page so slow that it would take over REDRAW_MAX_S, and for
           frames nobody recorded, one in ten is drawn and compared instead (verify_stale): any different is refused, with
           the frames and the command; `--stale-ok "<reason>"` encodes them anyway, the reason written to NOTES.md and
           _renders.jsonl. A mix made of an earlier voice, music or effects is refused.
           WHY THE GRAIN: an 8-bit dark gradient encodes as visible steps; the Grok Bot night sky measured CAMBI 8.0
           (visible past 5) on 9 of 26 shots; with grain 3 the worst was 4.1 and the median 0.13, UI text unchanged.
--encode --out F: only that file is written (a second aspect of the film), nothing is delivered.
Always:    the film is handed over only when it IS the film on disk: a voiced film with no sound, or a page, frames, mix or
           script changed after the encode, is refused (`--no-copy` says it and goes on).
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
import json
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import user_profile  # noqa: E402

_USAGE = ("usage: film_deliver.py <film_dir> [--encode] [--frames work/frames] [--audio audio/mix.wav] [--grain 3]"
          " [--stale-ok REASON] [--no-copy | --copy-to FOLDER] [--out F] | <film_dir> --encode --from A --to B [--out work/range_A-B.mp4]")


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
CUE_BATCH = 40      # moments read from the page in one call


def page_cues(p, duration, step=CUE_STEP):
    """[(t0, t1, text)] the captions an open film page (_filmpage.FilmPage) itself shows: its `[data-caption]` element
    read every `step` s through the film, while visible; None when the page marks no caption element.
    WHY: the slide-maker intro's final.srt came from the classic chunker (32 cues) while its page burned 48
    phrase-split ones (2026-12-02); the subtitles and the animatic's captions are the ones the film shows.
    The page is asked for CUE_BATCH moments at a time, and a page of drawn figures (Toon.dry) works them out without
    drawing: a 47 s film of armies on a busy machine took longer than one call may, after it was encoded (2026-12-31)."""
    if not p.ev("!!document.querySelector('[data-caption]')"):
        return None
    n, texts = int(duration / step) + 1, []
    for a in range(0, n, CUE_BATCH):
        texts += p.ev("""(async () => { const out = [], K = window.Toon, was = K && K.dry; if (K) K.dry = true;
      try { for (let i = %d; i < %d; i++) { const r = window.seek(i * %r); if (r && r.then) await r;
        const e = document.querySelector('[data-caption]'), cs = e && getComputedStyle(e);
        out.push(e && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0.05 ? e.innerText : ''); }
      } finally { if (K) K.dry = was; } return out; })()""" % (a, min(a + CUE_BATCH, n), step), True)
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


REDRAW_MAX_S = 900  # stale frames are all drawn again when that takes under this; past it one in VERIFY_EVERY is
VERIFY_EVERY = 10   # one frame in ten (three a second), plus each range's last, is drawn again and compared
VERIFY_BLOCK = 16   # px; a 16 x 16 block whose mean differs by more than VERIFY_TOL grey levels is a changed picture
VERIFY_TOL = 3.0    # above the 1-px raster noise of two renders of one page, below any moved, recoloured or new word


def picture_moved(old, new):
    """The worst block difference (grey levels) between two pictures when it passes VERIFY_TOL, else 0.0."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(new).convert("L"), np.float32)
    b = np.asarray(Image.open(old).convert("L"), np.float32)
    if a.shape != b.shape:
        return 255.0
    h, w = (a.shape[0] // VERIFY_BLOCK) * VERIFY_BLOCK, (a.shape[1] // VERIFY_BLOCK) * VERIFY_BLOCK
    dm = np.abs(a[:h, :w] - b[:h, :w]).reshape(h // VERIFY_BLOCK, VERIFY_BLOCK, w // VERIFY_BLOCK, VERIFY_BLOCK).mean((1, 3))
    return float(dm.max()) if dm.max() > VERIFY_TOL else 0.0


def verify_stale(d, frames, ranges, page="film.html", loaded=None):
    """Draw a sample of these frames from the CURRENT page and compare each with the frame on disk:
    ([sampled frame numbers], [(frame, worst block difference)] where they differ). A sample: an edit shorter than
    VERIFY_EVERY frames can hide between two of them, so what it passes is said, and recorded, as sampled. `loaded`: a dict
    filled with the files the page loaded for it."""
    import tempfile
    import _filmpage as _fp
    import film_frames
    picks = sorted({f for a, b in ranges for f in list(range(a, b + 1, VERIFY_EVERY)) + [b]})
    port, srv = _fp.serve(d)
    try:
        with tempfile.TemporaryDirectory(prefix="verify_") as td:
            film_frames.draw(d, port, page, picks, _c.plan_fps(d), td)
            worst = [(f, picture_moved(os.path.join(frames, "f_%05d.jpg" % f), os.path.join(td, "f_%05d.jpg" % f)))
                     for f in picks]
        if loaded is not None:
            loaded.update(srv.sources())
    finally:
        srv.shutdown()
    return picks, [(f, w) for f, w in worst if w]


def _count(ranges):
    return sum(b - a + 1 for a, b in ranges)


def _say(ranges, n=8):
    return ", ".join("f_%05d-%05d" % r if r[0] != r[1] else "f_%05d" % r[0] for r in ranges[:n]) + (", …" if len(ranges) > n else "")


def _pace(d):
    """Wall seconds a page frame took in this film's last render of 60 frames or more (0.05 when none is on record)."""
    import render_ledger
    t = [e["seconds"] / e["frames"] for e in render_ledger.read(d)
         if e.get("tool") == render_ledger.PAGE_TOOL and e.get("seconds") and e["frames"] >= 60]
    return t[-1] if t else 0.05


def bring_up_to_date(d, folder, total, stale_ok=None):
    """Make work/frames the picture the page draws NOW, before it is encoded. Frames whose sources changed after they were
    drawn (made_from.frames_state) are all drawn again, and what that changed is said; a page so slow that it would take
    over REDRAW_MAX_S, and frames nobody recorded, are sampled against the page instead and refused when a sample differs.
    Returns None, or the reason the encode must not go on.
    WHY: the encode trusted a list of folders and a sample of one frame in ten, then marked the rest current: an edit of
    under ten frames, or in film/film.js, shipped the old picture (audit, 2026-12-29)."""
    import datetime
    import made_from
    import render_ledger
    st = made_from.frames_state(d, folder, total, _c.plan_fps(d))
    page = st["page"] or "film.html"
    if not os.path.isfile(os.path.join(d, page)):
        return None                                  # a Blender shot, or frames of a film with no page
    old, n, pace = st["stale"], _count(st["stale"]), _pace(d)
    if old and not stale_ok and n * pace <= REDRAW_MAX_S:
        import film_frames
        nums = [f for a, b in old for f in range(a, b + 1)]
        print("[film_deliver] %d frame(s) were drawn before %s last changed: drawing them again (about %d s)"
              % (n, made_from._some(st["why"]), max(5, round(n * pace))), flush=True)
        moved = film_frames.redraw(d, page, nums, _c.plan_fps(d), folder)
        print("[film_deliver] %d of them changed%s" % (len(moved), ": " + _say(made_from._runs(moved)) if moved else ""))
        old = []
    doubt = sorted(old + st["unknown"])
    if not doubt:
        return None
    nums = [f for a, b in doubt for f in range(a, b + 1)]
    what = "%d frame(s) %s" % (_count(doubt), "drawn before %s last changed" % made_from._some(st["why"]) if old else
                               "with no record of what they were drawn from")
    if stale_ok:
        why = "encoded %s (%s): %s" % (what, _say(doubt), stale_ok)
        with open(os.path.join(d, "NOTES.md"), "a", encoding="utf-8") as fh:
            fh.write("\n- %s film_deliver: %s\n" % (datetime.date.today().isoformat(), why))
        render_ledger.log(d, "film_deliver.py", 0, "-", why, stale=doubt)
        print("[film_deliver] WARN %s (NOTES.md, _renders.jsonl)" % why)
        verify_stale(d, os.path.join(d, folder), doubt[-1:], page, loaded := {})      # what the page loads now
        made_from.frames_done(d, folder, nums, page, _c.plan_fps(d), loaded, how="taken as they were: %s" % stale_ok)
        return None
    picks, changed = verify_stale(d, os.path.join(d, folder), doubt, page, loaded := {})
    if not changed:
        made_from.frames_done(d, folder, nums, page, _c.plan_fps(d), loaded, how="sampled, one in %d" % VERIFY_EVERY)
        why = "%s: %d of them sampled against the page, all alike" % (what, len(picks))
        render_ledger.log(d, "film_deliver.py", len(picks), "-", why, stale=doubt)
        print("[film_deliver] %s. A sample of one frame in %d: an edit shorter than that could hide between two (all of them "
              "drawn again: film_frames.py, about %d min)" % (why, VERIFY_EVERY, max(1, round(_count(doubt) * pace / 60))))
        return None
    fps = _c.plan_fps(d)
    return ("%s (%s), and the page now draws these differently: %s%s. Encoding them would ship the old picture. Draw the "
            "whole film again, or the shots around the frames named, then encode:\n  python3 %s %s\nEncode them anyway only "
            "with --stale-ok \"<why they cannot differ>\" (written to NOTES.md and _renders.jsonl)" % (
                what, _say(doubt), ", ".join("f_%05d (%.2f s)" % (f, f / fps) for f, _w in changed[:10]),
                " …" if len(changed) > 10 else "",
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "film_frames.py"), d))


FRAME_PATTERNS = (("f_%05d.jpg", 0), ("%04d.png", 1))   # film_frames.py's (from 0); blender_clip.py's rgba/ (from 1)


def frame_pattern(frames):
    """(the frames' file pattern, its first number), or None when the folder holds neither kind."""
    for pat, first in FRAME_PATTERNS:
        if os.path.isfile(os.path.join(frames, pat % first)):
            return pat, first
    return None


def frame_numbers(frames, pattern):
    """The film's frame numbers (from 0) a folder holds in one pattern of FRAME_PATTERNS."""
    import re
    pat, first = pattern
    rx = re.compile(re.escape(pat).replace("%05d", r"(\d{5,})").replace("%04d", r"(\d{4,})") + "$")
    return {int(m.group(1)) - first for n in os.listdir(frames) for m in [rx.match(n)] if m}


AAC_KBPS = 320      # the most the sound of a delivered film takes


@functools.lru_cache(maxsize=None)
def aac_args():
    """The encoder of a delivered film's sound: Apple's where ffmpeg has it, else ffmpeg's own at a rate it copes with.
    WHY: at 192k ffmpeg's own `aac` broke the waveform for a few ms at 4 places of a 132 s voice (error up to 0.36 of
    full scale; in the delivered film 0.73, a true peak of -0.2 dBTP from a mix at -2.2); at 320k, and with `aac_at`,
    at none (2026-12-24)."""
    has = " aac_at " in subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return ("-c:a", "aac_at", "-b:a", "256k") if has else ("-c:a", "aac", "-b:a", "%dk" % AAC_KBPS)


def crf_at(crf, fps):
    """The x264 quality that gives every frame of a film faster than 30 fps what a frame has at 30. x264 spends by the second:
    it scales a frame's quantiser by (0.04 s / its duration) ** 0.4, so at 60 fps each frame lost 2.4 steps, the grain that keeps
    a dark sky from banding went with them, and a flat night sky banded (CAMBI 12.9). 30 fps and under: as given."""
    return "%g" % (crf if fps <= 30 else round(crf - 2.4 * math.log2(fps / 30.0), 1))


def encode(d, frames, audio, video, grain, start=0, count=None):
    """`start` / `count`: a stretch of the frames only (film_qc --frames encodes a builder's shots the way the film is)."""
    pat, first = next(((p, f) for p, f in FRAME_PATTERNS if os.path.isfile(os.path.join(frames, p % (f + start)))),
                      frame_pattern(frames) or FRAME_PATTERNS[0])     # a stretch: the pattern its first frame has
    fps = _c.plan_fps(d)
    cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", "%g" % fps, "-start_number", str(first + start), "-i", os.path.join(frames, pat)]
    if audio:   # a stretch's sound is the film's sound at that time
        cmd += (["-ss", "%.4f" % (start / fps)] if start else []) + ["-i", audio]
    if count:   # output options: before an input they were read as the audio's, and ffmpeg refused (2026-12-18)
        cmd += ["-frames:v", str(count)]
        if audio:   # the picture sets the length: with -shortest a mix that ended early cut the film with it
            cmd += ["-af", "apad=whole_dur=%.4f" % (count / fps), "-t", "%.4f" % (count / fps)]
    cmd += ["-vf", _c.BT709_VF + (",noise=c0s=%d:c0f=t+u" % grain if grain > 0 else "")]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", crf_at(17, fps), "-x264-params", "aq-mode=3", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += [*aac_args(), *([] if count else ["-shortest"])]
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


def seconds(path, stream=None):
    """The length of a file (or of one of its streams, "v:0") in seconds."""
    r = subprocess.run(["ffprobe", "-v", "error", *(["-select_streams", stream] if stream else []), "-show_entries",
                        "stream=duration" if stream else "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True)
    return float(r.stdout.strip().splitlines()[0].strip(","))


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
        dur = seconds(video, "v:0")                               # the picture's length stays the film's
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", audio, "-af",
                        "aresample=192000,alimiter=limit=%.5f:level=false:attack=1:release=50,aresample=48000,"
                        "apad=whole_dur=%.4f" % (ceil, dur), "-t", "%.4f" % dur, "-ar", "48000", lim], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", lim, "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", *aac_args(), "-movflags", "+faststart", tmp], check=True)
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


def video_fps(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", video],
                       capture_output=True, text=True).stdout.strip().split("/")
    return float(r[0]) / float(r[1])


def video_seconds(video):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                                capture_output=True, text=True).stdout.strip())


def share(video, cap_mb=SHARE_CAP_MB):
    """`<video stem>.share.mp4`: the same film small enough to send or host (CRF 19, the master's own sound, faststart), re-encoded
    to a bitrate under `cap_mb` when that is still larger. Kept while it was made of this very film. Returns its path.
    WHY: the MRI film's master (CRF 17 + grain) was 145 MB, over GitHub's 100 MB limit, and was re-encoded by hand for
    the showcase site (23 MB at CRF 23); every delivered film needs that copy."""
    import made_from
    out = os.path.splitext(video)[0] + ".share.mp4"
    d, vname = os.path.split(video)
    e = made_from.entry(d, os.path.basename(out))
    if e and e.get("cap_mb") == cap_mb and not made_from.changed(d, e["files"]):
        return out
    tmp = os.path.join(os.path.dirname(out), ".encoding." + os.path.basename(out))
    base = ["ffmpeg", "-v", "error", "-y", "-i", video, "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-vf", _c.BT709_VF, "-c:a", "copy",      # a second lossy pass gains nothing
            "-movflags", "+faststart"]
    try:
        subprocess.run(base[:8] + ["-crf", crf_at(SHARE_CRF, video_fps(video))] + base[8:] +
                       ["-fs", str(int(cap_mb * 1e6)), tmp], check=True)      # over the cap it stops there: an eleven-minute film was encoded whole, ten minutes, to learn that
        if os.path.getsize(tmp) > cap_mb * .97e6:
            dur = video_seconds(video)
            kbps = max(300, int(cap_mb * 8e3 * 0.95 / dur) - AAC_KBPS)
            subprocess.run(base[:8] + ["-b:v", "%dk" % kbps, "-maxrate", "%dk" % kbps, "-bufsize", "%dk" % (2 * kbps)] + base[8:] + [tmp],
                           check=True)
        assert abs(video_seconds(tmp) - video_seconds(video)) < .5, "the share copy is not the whole film"
        os.replace(tmp, out)
        made_from.note(d, os.path.basename(out), {vname: made_from.stamp(video)}, cap_mb=cap_mb)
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


def make_film(d, vals, video, timeline):
    """--encode: the frames brought up to date and complete, the mix made of the sound on disk, then `video`. Returns an
    exit code, 0 encoded."""
    import made_from
    folder = os.path.normpath(vals["frames"] or os.path.join("work", "frames"))
    frames = os.path.join(d, folder)
    audio = os.path.join(d, vals["audio"] or os.path.join("audio", "mix.wav"))
    pat = frame_pattern(frames)
    if not pat:
        print("film_deliver: no frames in %s (render them with scripts/film_frames.py)" % frames, file=sys.stderr)
        return 2
    have = frame_numbers(frames, pat)
    fps = _c.plan_fps(d)
    import _filmpage
    total = _filmpage.film_frames_count(d, fps) or max(have) + 1
    missing = made_from._runs(set(range(total)) - have)
    if missing:              # ffmpeg stops at the first gap and says nothing: a 4 s film came out 1.3 s, exit 0
        print("film_deliver: %d of the film's %d frames are not in %s (%s): render them (film_frames.py %s --from %d --to %d)"
              % (_count(missing), total, frames, _say(missing), d, missing[0][0], missing[0][1] + 1), file=sys.stderr)
        return 2
    if len(have) > total:
        print("[film_deliver] %d frame(s) past the film's %d are left out (an earlier, longer cut)" % (len(have) - total, total))
    if pat[0] == FRAME_PATTERNS[0][0]:
        no = bring_up_to_date(d, folder, total, vals["stale-ok"])
        if no:
            print("film_deliver: " + no, file=sys.stderr)
            return 1
    sound = os.path.isfile(audio)
    late = made_from.mix_stale(d, os.path.relpath(audio, d)) if sound else None
    if late:
        print("film_deliver: %s. Encoding would ship the old sound." % late, file=sys.stderr)
        return 1
    if sound and seconds(audio) < total / fps - 0.5:
        said = max([float(ln["end"]) for ln in (timeline or {}).get("lines") or []] or [0]) if made_from.voiced(timeline) else 0
        print("film_deliver: %s%s ends at %.1f s and the film at %.1f s" % ("" if seconds(audio) < said else "WARN ",
              os.path.relpath(audio, d), seconds(audio), total / fps)
              + (", before the last line: mix the whole voice" if seconds(audio) < said else ": silent after it"), file=sys.stderr)
        if seconds(audio) < said:
            return 1
    grain = int(vals["grain"] or 3)
    encode(d, frames, audio if sound else None, video, grain, count=total)
    print("[film_deliver] encoded %s (%d frames, grain %s)%s" % (os.path.relpath(video, d), total, grain,
                                                                  "" if sound else "  — NO SOUND: there is no %s"
                                                                  % os.path.relpath(audio, d)))
    if sound:
        target = mix_tp(audio)
        tp0, tp1 = hold_true_peak(video, audio, target)
        if tp1 is None:
            print("[film_deliver] delivered true peak %.1f dBTP (ceiling %.1f)" % (tp0, target))
        else:
            print("[film_deliver] delivered true peak %.1f dBTP after the AAC encode, over %.1f: the mix limited "
                  "%.1f dB lower and the audio re-encoded -> %.1f dBTP%s" % (
                      tp0, target, tp0 - target, tp1,
                      "" if tp1 <= target else "  STILL OVER: re-mix with a lower mix.py --tp"))
    made_from.note(d, os.path.relpath(video, d), {os.path.relpath(audio, d): made_from.stamp(audio)} if sound else {},
                   sound=sound, folder=folder, pattern=pat[0], first=pat[1], frames=total,
                   frames_key=made_from.frames_key(d, folder, total, *pat))
    return 0


def not_ready(d, video, timeline):
    """Why the film on disk is not the one to hand over: a voiced film with no sound, or a link of its chain that has
    changed since (made_from.chain). None when it is."""
    import made_from
    rel = os.path.relpath(video, d)
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", video],
                             capture_output=True, text=True).stdout.split()
    if made_from.voiced(timeline) and not any(x.startswith("audio") for x in streams):
        return "%s is SILENT and this film has a voice (timeline.json): mix it (scripts/mix.py), then encode" % rel
    import _filmpage
    fps = _c.plan_fps(d)
    n = _filmpage.film_frames_count(d, fps)          # the film's length: frames left over from a longer cut are not in it
    late = [w for w in made_from.chain(d, rel, n and int(n), fps).values() if w]
    return "%s is not the film on disk: %s" % (rel, "; ".join(late)) if late else None


def main(argv):
    _c.refuse_unknown(argv, valued=("frames", "audio", "grain", "stale-ok", "from", "to", "out", "copy-to"),
                      switches=("encode", "no-copy"), usage=_USAGE)
    vals = {k: _c.argflag(argv, k, None) for k in ("frames", "audio", "grain", "stale-ok", "from", "to", "out", "copy-to")}
    args = [a for a in argv if not a.startswith("--") and a not in vals.values()]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    if vals["from"] is not None or vals["to"] is not None:
        return encode_range(d, vals)
    tp = os.path.join(d, "timeline.json")
    audio = os.path.join(d, vals["audio"] or os.path.join("audio", "mix.wav"))
    if os.path.isfile(audio) and not os.path.isfile(tp):
        print("film_deliver: a film with a mix needs its timeline.json in %s (its subtitles)" % d, file=sys.stderr)
        return 2
    import film_plan
    try:
        plan = film_plan.load(d) or {}
    except film_plan.PlanError as e:
        print("film_deliver: %s" % e, file=sys.stderr)
        return 2
    timeline = json.load(open(tp, encoding="utf-8")) if os.path.isfile(tp) else None
    video = os.path.join(d, plan.get("video", "final.mp4"))
    try:
        if vals["out"]:                             # another cut of the film (a second aspect): that file, nothing else
            if "--encode" not in argv:
                print("film_deliver: --out names the file an --encode writes", file=sys.stderr)
                return 2
            code = make_film(d, vals, os.path.join(d, vals["out"]), timeline)
            if not code:
                print("[film_deliver] %s is encoded, not delivered: no share copy, subtitles, cover or Desktop copy" % vals["out"])
            return code
        if "--encode" in argv:
            code = make_film(d, vals, video, timeline)
            if code:
                return code
        if not os.path.isfile(video):
            print("film_deliver: no video at %s (pass --encode)" % video, file=sys.stderr)
            return 2
        no = not_ready(d, video, timeline)
        if no and "--no-copy" not in argv:
            print("film_deliver: NOT delivered: %s" % no, file=sys.stderr)
            return 1
        if no:
            print("[film_deliver] WARN %s" % no)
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
            tl = timeline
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
            for p in deliver.deliver(d, vals["copy-to"], flag="--copy-to"):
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
