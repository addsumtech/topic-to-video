#!/usr/bin/env python3
"""gpu_turn — one heavy render on the GPU at a time, and a short look never waits for a long render.

    python3 scripts/gpu_turn.py [--what "s10 look"] -- <command ...>     # a look: a still, a few small frames

Every Blender job of the skill takes its turn here by itself (blender_clip.py, render_queue.py). Put a film's OWN
Blender script behind the command above when it draws a look; a whole shot of its own goes through render_queue.py,
which gives the GPU to every look between two of its frames and then goes on where it was.

WHY. Two Cycles jobs on one GPU take more than twice as long each (the heartbeat film's first finals ran at 103 and 40 s
a frame beside the builders' looks, against 7-8 alone), and two 13 GB scenes do not fit a 24 GB Mac. The plain lock
used there kept them apart but had no order: a builder waited 29 minutes for ONE still behind a 100-frame clip, four
builders stood in that line for hours, and the finals could only start once all of them had ended (2026-12-22).

The command must BE the renderer (not a shell around it): it is what gets the lock, and what is ended for a look.
Exit: the command's own code; 2 on a usage error.
"""
import contextlib
import os
import signal
import subprocess
import sys
import threading
import time

try:
    import fcntl
except ImportError:          # Windows: no lock, every job runs at once as before
    fcntl = None

HELD = "TTV_GPU_TURN"        # set for whatever runs inside a turn: a turn inside a turn is the same one
LONG_LOOK = 180              # s: a "look" this long keeps the others waiting, and is told so


def folder():
    d = os.environ.get("TTV_GPU_DIR") or os.path.join(os.path.expanduser("~"), ".topic-to-video", "gpu")
    os.makedirs(os.path.join(d, "looks"), exist_ok=True)
    return d


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def looks():
    """How many looks stand in line now (a look whose process died is forgotten)."""
    d, n = os.path.join(folder(), "looks"), 0
    for f in os.listdir(d):
        if f.isdigit() and _alive(int(f)):
            n += 1
        else:
            with contextlib.suppress(OSError):
                os.remove(os.path.join(d, f))
    return n


def _came_first(mine):
    """No other look has stood in line longer than this one. The lock alone has no order: a batch of looks that lets go
    of it for an instant takes it again before the others have looked."""
    def since(f):
        return os.stat(f).st_mtime_ns, f
    looks()                                                      # forgets the dead
    me = since(mine)
    for f in os.listdir(os.path.dirname(mine)):
        with contextlib.suppress(OSError):                       # had its turn just now
            if since(os.path.join(os.path.dirname(mine), f)) < me:
                return False
    return True


def end_with_me():
    """Told to stop (SIGTERM), this process ends the render it started too: left alone it would go on for hours, with
    the GPU's lock already free for the next one."""
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))


def _holder():
    try:
        pid, since, what = open(os.path.join(folder(), "lock"), encoding="utf-8").read().split("\n")[:3]
        return "%s (process %s, for %.0f min)" % (what, pid, (time.time() - float(since)) / 60)
    except (OSError, ValueError):
        return "another render"


@contextlib.contextmanager
def turn(long=False, what="", every=0.5):
    """Hold the GPU. A `long` render lets every look in line go first; looks go in the order they came."""
    if fcntl is None or os.environ.get(HELD):
        yield
        return
    d = folder()
    mine = os.path.join(d, "looks", str(os.getpid()))
    if not long:
        open(mine, "w").close()
    try:
        with open(os.path.join(d, "lock"), "a+", encoding="utf-8") as lk:
            t0 = time.time()
            said = 0.0
            while True:
                try:
                    fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if (not looks()) if long else _came_first(mine):
                        break
                    fcntl.flock(lk, fcntl.LOCK_UN)
                except BlockingIOError:
                    pass
                if time.time() - t0 > 20 and time.time() - said > 300:
                    said = time.time()
                    print("[gpu_turn] %s waits for the GPU: %s" % (what or "this render", _holder()), flush=True)
                time.sleep(every)
            lk.truncate(0)
            lk.write("%d\n%f\n%s\n" % (os.getpid(), time.time(), what or "a render"))
            lk.flush()
            if not long:
                os.remove(mine)
            os.environ[HELD] = str(os.getpid())
            try:
                yield
            finally:
                os.environ.pop(HELD, None)
    finally:
        with contextlib.suppress(OSError):
            os.remove(mine)


def long_render(cmd, count, log, what="", cwd=None, every=1.0):
    """Run a long render to its end, one turn after another: (exit code, seconds it held the GPU).

    cmd() is the command that draws what is still missing (None: nothing is); count() the frames that exist. While a
    look stands in line, the render is ended right after its next frame, and goes on once the looks are through."""
    held = 0.0
    while True:
        with turn(long=True, what=what):
            now = cmd()
            if now is None:
                return 0, held
            t0, n, gave_way = time.monotonic(), count(), False      # monotonic: a sleeping computer draws nothing
            p = subprocess.Popen(now, stdout=log, stderr=subprocess.STDOUT, cwd=cwd)
            try:
                while p.poll() is None:
                    time.sleep(every)
                    m = count()
                    if m > n and looks():
                        gave_way = True
                        break
                    n = m
            finally:
                if p.poll() is None:
                    p.terminate()
                p.wait()
                held += time.monotonic() - t0
        if not gave_way:
            return p.returncode, held


def main(argv):
    if "--" not in argv or argv[-1] == "--":
        print("usage: gpu_turn.py [--what TEXT] -- <command ...>", file=sys.stderr)
        return 2
    own, cmd = argv[:argv.index("--")], argv[argv.index("--") + 1:]
    what = own[own.index("--what") + 1] if "--what" in own[:-1] else " ".join(cmd)[-80:]
    end_with_me()
    with turn(what=what):
        t0 = time.time()
        try:
            code = subprocess.call(cmd)
        except FileNotFoundError:
            print("gpu_turn: no such command: %s" % cmd[0], file=sys.stderr)
            return 2
    if time.time() - t0 > LONG_LOOK:
        print("[gpu_turn] this look held the GPU for %.0f min while others may wait: draw fewer or smaller frames, or give the "
              "shot to render_queue.py, which lets looks in between" % ((time.time() - t0) / 60), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
