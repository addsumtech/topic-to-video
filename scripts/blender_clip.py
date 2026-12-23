#!/usr/bin/env python3
"""blender_clip — a 3D clip rendered by Blender for a director-path film (SKILL.md step 6, the kit).

    python3 scripts/blender_clip.py <film_dir> <scene.py> --seconds S [--name N] [--fps 30] [--size 1920x1080]
                                    [--engine eevee|cycles] [--samples 64] [--env] [--params '{...}'] [--still F]
                                    [--probe 4]
    python3 scripts/blender_clip.py <film_dir> <scene.py> --glb [--ao 2048 [--no-ao-ground]] [--name N]   # Stage3D.glb

The scene script uses the plate scene API (references/blender-plates.md "The scene-script API"): `build(k)` returns
{"objects": {...}, "anchors": {...}} and `pose(k, t)` sets the scene at t seconds; it may import the kit
(blender/kit: materials, studio lights, the HDRI, stage placement). This renders it with blender/runner.py, every
frame whole, into <film_dir>/clips/<name>/rgba/NNNN.png (with alpha unless --env), and writes a viewable
<film_dir>/clips/<name>.mp4. A page places the clip by drawing frame N at its time, so the film stays a pure
function of time. --still F (1-based) renders one frame to <film_dir>/clips/<name>/still_NNNN.png to look at first.
--glb exports the built objects (posed at t=0) to <film_dir>/models/<name>.glb for the page's three.js stage instead
of rendering (blender/kit/glb.py: sheen kept right; --ao R bakes Cycles ambient occlusion into a second UV set,
<name>_ao.png, which Stage3D.glb applies). Use it when the camera or the story must move in the page around an object
Blender models best (references/3d-engines.md).

THE PROBE. After the clip, `--probe` K of its frames (the ones right after its largest jumps of light, its middle, its
last) are rendered once more in a SECOND Blender process and compared, block by block. Frames that differ are thrown
away with the stretch around them and rendered again, up to PROBE_ROUNDS times; still different is exit 1: the scene
is not a pure function of t. WHY (2026-12-23): in the heartbeat film one long Cycles process drew an atrium black for 57 of 129 frames and
then went on as if nothing had happened, without a word in its log; objects were lost three times more that day, and
each time a new process drew the same frames right. The cause is not known (the scene had light linking and persistent
data, which kit/studio.tune_cycles also sets), so the clip is checked, not trusted. `--probe 0` skips it (a draft).

A render that was stopped goes on where it was: frames that exist are kept as long as the scene folder's code, the
kit, the params and the settings are the ones they were drawn with (clips/<name>/clip.json); any change draws the clip
anew. A changed ASSET (a model, a picture) is not seen by that key: delete the clip's folder.
MEMORY. Two heavy scenes at once do not fit (13 GB for one, on a 24 GB Mac, and the system killed the queue): while
another Blender renders in the background and under ROOM of the memory is free, this waits, and says so.

Every still or clip rendered is counted in <film_dir>/_renders.jsonl (scripts/render_ledger.py).

WHY. blender_plate.py builds plates from a classic storyboard's slide.blender; a film the director builds as one
page has no storyboard. This is the same runner and kit through a door that needs none.
Exit 0 on success, 1 when Blender fails (its log tail is printed), 2 on a usage error.
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
RUNNER = os.path.join(os.path.dirname(HERE), "blender", "runner.py")


PROBE_ROUNDS = 3
STEP = 8.0         # a 1/16 x 1/9 block whose light changes this much more in one frame than in its neighbours: a jump
DIFFERS = 14.0     # a block this far (0-255) from the second process's render is another picture (a lost object: 132-189)
ROOM = 0.4         # share of the memory that must be free to start beside another Blender render
WAIT_MAX = 3600    # s


def blocks(path):
    """A frame's mean luma (0-255, over black) in 9 x 16 blocks."""
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    im = Image.alpha_composite(Image.new("RGBA", im.size, (0, 0, 0, 255)), im).convert("L")
    return np.asarray(im.resize((16, 9), Image.BOX), dtype=float)


def jumps(B):
    """[(size, frame number)] of the clip's jumps of light, largest first: frame f (from 1) differs from f-1 in some
    block by STEP more than the frames around it differ from each other."""
    import numpy as np
    d = np.abs(np.diff(B, axis=0))
    out = []
    for i in range(len(d)):
        near = [d[j] for j in (i - 2, i - 1, i + 1, i + 2) if 0 <= j < len(d)]
        x = float((d[i] - (np.max(near, axis=0) if near else 0)).max())
        if x > STEP:
            out.append((round(x, 1), i + 2))
    return sorted(out, reverse=True)


def probe_frames(js, n, k):
    """The k frames to draw again: the frame after each of the largest jumps (half of them), the middle, the last, then
    evenly spread ones."""
    want = [f for _x, f in js[:max(1, k // 2)]] + [n // 2 + 1, n] + [1 + (n - 1) * i // (k + 1) for i in range(1, k + 1)]
    return sorted(list(dict.fromkeys(want))[:k])


def stretch(f, off, js, good, n):
    """The frames to throw away around a frame f that is `off` levels wrong: between the good frames on both sides, or
    from a jump of about that size to the next (an object lost and found again jumps by what it is missing; the
    picture's own smaller jumps in between are no border)."""
    cuts = [x for size, x in js if size >= off / 2]
    lo = max([c for c in cuts if c <= f] + [g + 1 for g in good if g < f] + [1])
    hi = min([c - 1 for c in cuts if c > f] + [g - 1 for g in good if g > f] + [n])
    return range(lo, hi + 1)


def clip_key(scene, screen, *settings):
    """What the clip's frames were drawn with: the scene folder's code, the kit's, the settings."""
    import hashlib
    import blender_plate as bp
    code = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(scene)), "*.py")))
    parts = [[os.path.basename(p), bp._code_sha(p)] for p in code]
    parts += [[r, bp._code_sha(os.path.join(HERE, "..", r))] for r in bp.kit_files() if r.endswith(".py")]
    parts += [[os.path.basename(p), os.path.getsize(p), os.path.getmtime(p)]
              for p in sorted(glob.glob(os.path.join(screen, "*")))] if screen else []
    return hashlib.sha256(json.dumps([os.path.basename(scene), parts, settings]).encode()).hexdigest()


def room():
    """(share of the memory free, other background Blender renders), or (None, n) where the system does not say."""
    ps = subprocess.run(["ps", "axo", "command"], capture_output=True, text=True).stdout.splitlines()
    others = sum(1 for c in ps if "lender" in c.split(" -")[0] and " -b" in c)
    if os.path.isfile("/proc/meminfo"):
        m = dict(ln.split(":", 1) for ln in open("/proc/meminfo"))
        return int(m["MemAvailable"].split()[0]) / int(m["MemTotal"].split()[0]), others
    try:
        out = subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True).stdout
        return int(out.split("free percentage:")[1].split("%")[0]) / 100.0, others
    except (OSError, IndexError, ValueError):
        return None, others


def wait_for_room(limit=WAIT_MAX, every=15):
    """Wait while another Blender renders in the background and too little memory is free for a second."""
    t0 = said = time.time()
    while True:
        free, others = room()
        if not others or free is None or free >= ROOM:
            return
        if time.time() - t0 > limit:
            print("[blender_clip] still only %d %% of the memory free after %d min: starting anyway" % (free * 100, limit // 60), flush=True)
            return
        if said == t0 or time.time() - said > 300:
            print("[blender_clip] waiting: %d other Blender render(s) and only %d %% of the memory free" % (others, free * 100), flush=True)
            said = time.time()
        time.sleep(every)


def run(cmd):
    """Blender's run, or None when it failed (its log's tail printed)."""
    wait_for_room()
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or "RUNNER-DONE" not in r.stdout:
        print("blender_clip: Blender failed (exit %d)\n%s" % (r.returncode, "\n".join((r.stdout + r.stderr).splitlines()[-30:])),
              file=sys.stderr)
        return None
    return r


def probe(cmd, out, n, k):
    """Compare k frames of the clip with a second process's: the frame numbers to throw away ([] = all alike), None
    when Blender failed."""
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor
    F = lambda f: os.path.join(out, "rgba", "%04d.png" % f)     # noqa: E731
    P = lambda f: os.path.join(out, "probe", "%04d.png" % f)    # noqa: E731
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) // 2)) as ex:
        B = np.array(list(ex.map(lambda f: blocks(F(f)), range(1, n + 1))))
    js = jumps(B)
    ask = probe_frames(js, n, k)
    if run(cmd + ["--probe", ",".join(map(str, ask))]) is None:
        return None
    far = {f: float(np.abs(B[f - 1] - blocks(P(f))).max()) for f in ask}
    good = [f for f in ask if far[f] <= DIFFERS]
    wrong = sorted({g for f in ask if f not in good for g in stretch(f, far[f], js, good, n)})
    if not wrong:
        print("[blender_clip] probe OK: frames %s are the same from a second process" % ", ".join(map(str, ask)))
        for x, f in js[:3]:
            print("[blender_clip] LOOK the light jumps by %.0f of 255 at frame %d, and the scene draws it so: a lamp that "
                  "reaches 0 (keep it at a tiny power), or meant" % (x, f))
    return wrong


def command(blender, scene, out, frames, fps, w, h, engine, samples, env, params, still=None, screen=None, glb=None, ao=0,
            ao_ground=True):
    cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", RUNNER, "--",
           "--scene", os.path.abspath(scene), "--out", out, "--frames", str(frames), "--fps", str(fps),
           "--w", str(w), "--h", str(h), "--engine", engine, "--samples", str(samples),
           "--mode", "env" if env else "rgba", "--no-reuse", "--params", params]
    if still:
        cmd += ["--still", str(still)]
    if screen:
        cmd += ["--screen", os.path.abspath(screen)]   # a device scene's screen: one picture per frame
    if glb:
        cmd += ["--glb", glb, "--ao", str(int(ao))] + ([] if ao_ground else ["--no-ao-ground"])
    return cmd


def main(argv):
    ap = argparse.ArgumentParser(description="render a Blender scene as a clip for a director-path film")
    ap.add_argument("film_dir")
    ap.add_argument("scene")
    ap.add_argument("--seconds", type=float)
    ap.add_argument("--glb", action="store_true", help="export a .glb for Stage3D.glb instead of rendering")
    ap.add_argument("--ao", type=int, default=0, help="with --glb: bake AO at this size (2048 or 4096)")
    ap.add_argument("--no-ao-ground", action="store_true",
                    help="with --ao: no floor under the model in the bake (its floor is in the page's Stage3D.probe room)")
    ap.add_argument("--name")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--engine", choices=("eevee", "cycles"), default="eevee")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--env", action="store_true", help="opaque: the scene draws its own ground")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--still", type=int)
    ap.add_argument("--probe", type=int, default=4, help="frames checked against a second Blender process; 0 = none (a draft)")
    ap.add_argument("--screen", help="a folder of pictures a device's screen plays (blender/kit/scenes/laptop_screen.py)")
    a = ap.parse_args(argv)
    if a.seconds is None and not a.glb:
        ap.print_usage(sys.stderr)
        print("blender_clip: --seconds is required (or --glb)", file=sys.stderr)
        return 2
    if a.ao and not a.glb:
        print("blender_clip: --ao goes with --glb", file=sys.stderr)
        return 2
    if a.no_ao_ground and not a.ao:
        print("blender_clip: --no-ao-ground goes with --ao", file=sys.stderr)
        return 2
    import blender_plate
    blender = blender_plate.blender_bin()
    if not blender:
        print("blender_clip: no Blender found (install Blender 5, or set TTV_BLENDER)", file=sys.stderr)
        return 2
    if not os.path.isfile(a.scene):
        print("blender_clip: no scene script at %s" % a.scene, file=sys.stderr)
        return 2
    try:
        w, h = (int(v) for v in a.size.lower().split("x"))
        json.loads(a.params)
    except ValueError as e:
        print("blender_clip: bad --size or --params: %s" % e, file=sys.stderr)
        return 2
    name = a.name or os.path.splitext(os.path.basename(a.scene))[0]
    if a.glb:
        glb = os.path.join(os.path.abspath(a.film_dir), "models", name + ".glb")
        os.makedirs(os.path.dirname(glb), exist_ok=True)
        cmd = command(blender, a.scene, os.path.dirname(glb), 1, a.fps, 64, 64, "eevee", 1, False, a.params,
                      glb=glb, ao=a.ao, ao_ground=not a.no_ao_ground)
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 or "RUNNER-DONE" not in r.stdout or not os.path.isfile(glb):
            print("blender_clip: Blender failed (exit %d)\n%s" % (r.returncode, "\n".join((r.stdout + r.stderr).splitlines()[-30:])),
                  file=sys.stderr)
            return 1
        print("[blender_clip] model -> %s%s" % (glb, " (+ %s_ao.png)" % glb[:-4] if a.ao else ""))
        return 0
    frames = max(1, int(round(a.seconds * a.fps)))
    if a.still is not None and not 1 <= a.still <= frames:
        print("blender_clip: --still %d is outside the clip (frames are numbered 1-%d)" % (a.still, frames), file=sys.stderr)
        return 2
    out = os.path.join(os.path.abspath(a.film_dir), "clips", name)
    os.makedirs(out, exist_ok=True)
    cmd = command(blender, a.scene, out, frames, a.fps, w, h, a.engine, a.samples, a.env, a.params, a.still, a.screen)
    png = lambda f: os.path.join(out, "rgba", "%04d.png" % f)    # noqa: E731
    if not a.still:
        rec = os.path.join(out, "clip.json")
        key = clip_key(a.scene, a.screen, frames, a.fps, w, h, a.engine, a.samples, a.env, json.loads(a.params))
        try:
            same = json.load(open(rec, encoding="utf-8")).get("key") == key
        except (OSError, ValueError):
            same = False
        old = glob.glob(os.path.join(out, "rgba", "[0-9]*.png"))
        if not same:
            for p in old:
                os.remove(p)
            json.dump({"key": key}, open(rec, "w", encoding="utf-8"))
        elif old:
            print("[blender_clip] going on: %d of %d frames were drawn with this very scene" % (len(old), frames))
    t0 = time.time()
    if run(cmd) is None:
        return 1
    drawn = 1 if a.still else frames
    for go in range(0 if a.still or a.probe < 1 or frames < 2 else PROBE_ROUNDS):
        wrong = probe(cmd, out, frames, a.probe)
        if wrong is None:
            return 1
        drawn += min(a.probe, frames)
        if not wrong:
            break
        print("[blender_clip] frames %d-%d are not what a second Blender process draws (an object lost, or a scene that is "
              "not a pure function of t): %s" % (wrong[0], wrong[-1], "drawing %d again" % len(wrong) if go < PROBE_ROUNDS - 1
                                                 else "after %d rounds; both pictures are in %s" % (PROBE_ROUNDS, out)), flush=True)
        if go == PROBE_ROUNDS - 1:
            return 1
        for f in wrong:
            os.remove(png(f))
        if run(cmd) is None:
            return 1
        drawn += len(wrong)
    import render_ledger
    render_ledger.log(os.path.abspath(a.film_dir), "blender_clip.py", drawn, (w, h),
                      "%s %s (%s, %d samples)" % ("still %d of" % a.still if a.still else "clip", name, a.engine, a.samples),
                      seconds=round(time.time() - t0, 1))
    if a.still:
        print("[blender_clip] still -> %s" % os.path.join(out, "still_%04d.png" % a.still))
        return 0
    pngs = sorted(glob.glob(os.path.join(out, "rgba", "*.png")))
    if len(pngs) != frames:
        print("blender_clip: expected %d frames, found %d in %s" % (frames, len(pngs), os.path.join(out, "rgba")),
              file=sys.stderr)
        return 1
    mp4 = os.path.join(os.path.abspath(a.film_dir), "clips", name + ".mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(a.fps), "-i", os.path.join(out, "rgba", "%04d.png"),
                    "-filter_complex", "color=black:s=%dx%d[b];[b][0:v]overlay=shortest=1,format=yuv420p" % (w, h),
                    "-c:v", "libx264", "-crf", "16", mp4], check=True)
    print("[blender_clip] %d frames -> %s (alpha PNGs) and %s (preview over black)" % (frames, os.path.join(out, "rgba"), mp4))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
