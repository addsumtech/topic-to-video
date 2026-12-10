"""An unattended app_record take (--unattended N): refused unless the Mac has been untouched N minutes; stopped at once,
recorder and all, when someone comes back; never stopped by its own synthetic input — with ioreg, the driver and the
recorder replaced by fakes on a fake clock (nothing here moves the pointer or presses a key)."""
import os
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import app_record as ar  # noqa: E402


class Mac:
    """A fake Mac on a fake clock: HID input times (the user's and, when `synthetic_resets`, the driver's), the
    pointer, and the app_drive / screencapture processes."""

    def __init__(self, monkeypatch, tmp_path, away=1200.0, synthetic_resets=True, touch_at=None, nudge_at=None):
        self.now, self.inputs, self.pointer = 10000.0, [10000.0 - away], [500.0, 400.0]
        self.synthetic_resets, self.touch_at, self.nudge_at = synthetic_resets, touch_at, nudge_at
        self.actions, self.cap, self.window_calls = [], None, 0
        self.t0 = self.now
        m = monkeypatch
        m.setattr(ar.time, "monotonic", lambda: self.now)
        m.setattr(ar.time, "sleep", self.advance)
        m.setattr(ar, "hid_idle", lambda: self.now - max(t for t in self.inputs if t <= self.now))
        m.setattr(ar, "screen_locked", lambda: False)
        m.setattr(ar, "preflight", lambda: None)
        m.setattr(ar, "_driver", lambda: "/fake/app_drive")
        m.setattr(ar, "_window", self.window)
        m.setattr(ar, "_front", lambda: ("Numbers", [[0, 0, 3000, 3000]]))
        m.setattr(ar, "_finish", lambda *a, **k: {"done": True})
        m.setattr(ar.subprocess, "run", self.run)
        m.setattr(ar.subprocess, "Popen", self.popen)

    def advance(self, s):
        for t, what in ((self.touch_at, "touch"), (self.nudge_at, "nudge")):
            if t is not None and self.now < self.t0 + t <= self.now + s:
                if what == "touch":
                    self.inputs.append(self.t0 + t)          # a key press: the idle time resets
                else:
                    self.pointer = [self.pointer[0] + 40, self.pointer[1]]   # a hand on a mouse the idle time missed
        self.now += s

    def window(self, app, size, top_left=False):
        self.window_calls += 1
        return [80, 60, 1240, 900]

    def run(self, cmd, **kw):
        class R:
            returncode, stderr = 0, ""
        r = R()
        if cmd[0] == "/fake/app_drive":
            if cmd[1] != "pos":
                self.actions.append(cmd[1:])
                self.advance(float(cmd[4]) / 1000.0 + 0.15 if cmd[1] in ("click", "move") else 0.3)
                if cmd[1] in ("click", "move"):
                    self.pointer = [float(cmd[2]), float(cmd[3])]
                if self.synthetic_resets:
                    self.inputs.append(self.now)
            r.stdout = "ok %d %d\n" % tuple(round(v) for v in self.pointer)
        else:
            r.stdout = ""
        return r

    def popen(self, cmd, **kw):
        mac = self

        class Cap:
            stderr = None
            stopped = None

            def __init__(self):
                self.mov = cmd[-1]
                open(self.mov, "wb").write(b"partial")

            def poll(self):
                return 0 if self.stopped else None

            def terminate(self):
                self.stopped = "terminate"

            def communicate(self, data=None, timeout=None):
                self.stopped = "q"

            def wait(self, timeout=None):
                return 0

            def kill(self):
                self.stopped = "kill"
        self.cap = Cap()
        mac.cap_cmd = cmd
        return self.cap


STEPS = {"app": "Numbers", "window": [1240, 900], "lead": 1.0, "tail": 1.0,
         "steps": [{"click": [100, 100]}, {"wait": 3.0}, {"click": [300, 200]}, {"wait": 2.0}, {"click": [500, 300]}]}


def test_refused_unless_the_mac_has_been_untouched_long_enough(monkeypatch, tmp_path):
    mac = Mac(monkeypatch, tmp_path, away=30)
    monkeypatch.setattr(ar, "preflight", lambda: pytest.fail("nothing may run before the idle check"))
    with pytest.raises(ar.RecordError, match="last used 30 s ago, not 10 min; nothing was done"):
        ar.run(str(tmp_path), STEPS, unattended=10)
    assert mac.actions == [] and mac.cap is None and mac.window_calls == 0


def test_a_locked_screen_is_refused(monkeypatch, tmp_path):
    Mac(monkeypatch, tmp_path)
    monkeypatch.setattr(ar, "screen_locked", lambda: True)
    with pytest.raises(ar.RecordError, match="locked"):
        ar.run(str(tmp_path), STEPS, unattended=10)


@pytest.mark.parametrize("resets", [True, False])
def test_its_own_input_is_never_taken_for_a_person(monkeypatch, tmp_path, resets):
    """Whether or not macOS counts app_drive's events as input, the take runs to the end."""
    mac = Mac(monkeypatch, tmp_path, synthetic_resets=resets)
    assert ar.run(str(tmp_path), STEPS, unattended=10) == {"done": True}
    assert [a[0] for a in mac.actions] == ["click", "click", "click"]


def test_someone_back_mid_take_stops_it_at_once_with_the_recorder(monkeypatch, tmp_path):
    mac = Mac(monkeypatch, tmp_path, touch_at=10 + 1.0 + 0.8 + 1.0)      # countdown, lead, first click, into the wait
    with pytest.raises(ar.Intruder, match="someone used the Mac"):
        ar.run(str(tmp_path), STEPS, unattended=10)
    assert [a[0] for a in mac.actions] == ["click"]                       # nothing sent after the touch
    assert mac.cap.stopped == "terminate"
    assert not os.path.exists(mac.cap.mov)                                # the partial take may show them: deleted
    assert mac.now - (mac.t0 + 10 + 1.0 + 0.8 + 1.0) <= 0.3               # within one watch step


def test_a_moved_pointer_stops_it_even_when_the_idle_time_cannot_tell(monkeypatch, tmp_path):
    mac = Mac(monkeypatch, tmp_path, synthetic_resets=False, nudge_at=10 + 1.0 + 0.8 + 0.5)
    with pytest.raises(ar.Intruder, match="pointer moved"):
        ar.run(str(tmp_path), STEPS, unattended=10)
    assert len(mac.actions) == 1 and mac.cap.stopped == "terminate"


def test_someone_back_during_the_countdown_stops_it_before_anything_moves(monkeypatch, tmp_path):
    mac = Mac(monkeypatch, tmp_path, touch_at=4.0)
    with pytest.raises(ar.Intruder):
        ar.run(str(tmp_path), STEPS, unattended=10)
    assert mac.window_calls == 0 and mac.actions == [] and mac.cap is None


def test_the_watch_rule(monkeypatch):
    t = [100.0]
    idle = [600.0]
    w = ar.Watch(idle=lambda: idle[0], clock=lambda: t[0], pointer=lambda: (10, 10))
    t[0], idle[0] = 101.0, 601.0
    w.check()                                     # untouched
    w.own((10, 10))                               # the take's own action ended at 101
    t[0], idle[0] = 102.0, 1.0
    w.check()                                     # its own input: the idle time reset when it acted
    t[0], idle[0] = 102.5, 0.2
    with pytest.raises(ar.Intruder):
        w.check()                                 # input 0.2 s ago, after the take's last (1.5 s ago)


def test_main_exits_3_when_stopped(monkeypatch, tmp_path):
    steps = tmp_path / "steps.json"
    steps.write_text('{"app": "Numbers", "steps": [{"click": [1, 1]}]}')

    def stopped(*a, **k):
        raise ar.Intruder("someone used the Mac 0.1 s ago")
    monkeypatch.setattr(ar, "run", stopped)
    assert ar.main([str(tmp_path), str(steps), "--unattended", "10"]) == 3
    assert ar.main([str(tmp_path), str(steps), "--unattended", "0"]) == 2
