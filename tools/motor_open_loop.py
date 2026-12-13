#!/usr/bin/env python3
"""Open-loop motor test with the wheels off the ground (stage 3, AGENTS.md 8-B).

  python3 tools/motor_open_loop.py ramp  <name> --switch on|off
  python3 tools/motor_open_loop.py speed <name> --switch on|off

ramp:  for u_l+, u_l-, u_r+, u_r- in turn (one command at a time, the other 0):
       duty 0 -> 0.06 in 0.005 steps held 2.0 s each, then 0.06 -> 0.005 and 2 s at 0
       (changed after the M1 scout: the wheels already turned at 0.02).
       Press Enter when the wheel starts turning (going up) and when it stops
       (going down). Afterwards say which wheel turned and which way.
speed: both commands the same, +0.1 .. +0.4 then -0.1 .. -0.4, 5 s each and
       3 s at 0 after each, for counting wheel revolutions on video.

Safety:
- Always runs under src/control/supervisor.py: started without it, the script
  re-executes itself under it (report <out>-sup.json).
- A command is written every tick (200 Hz), zeros included, so the supervisor
  heartbeat never stops while the run is alive.
- q + Enter or Ctrl-C at any time: estop (PWM off, then LOW) and exit 1.
- Duty never exceeds TEST_MAX_DUTY (0.40, speed) or RAMP_MAX (0.06, ramp),
  both below hw/limits.py MOTOR_MAX_DUTY.

Outputs in logs/runs/2026-12-12-motor-open-loop/: <name>.csv (one row per tick),
<name>-meta.json (answers, applied values, marks, results), <name>-sup.json.
Exit 1 if the run did not do what it claims (AGENTS.md 5-4).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import platform
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hw.limits import MOTOR_MAX_DUTY, RAMP_MAX, TEST_MAX_DUTY, VBAT_MIN  # noqa: E402
from src.sensing.imu_device import DEFAULT_IMU, IMU_KINDS, open_imu  # noqa: E402
from src.control.drive import (HEARTBEAT_ENV, PWM_FREQ_HZ, LgpioDrive,  # noqa: E402
                               exit_on_sigterm, heartbeat_fd_from_env)

OUT_DIR = ROOT / "logs/runs/2026-12-12-motor-open-loop"
RATE_HZ = 200
RAMP_STEP = 0.005
RAMP_HOLD_S = 2.0    # long enough to absorb the reaction delay seen in the scout
RAMP_TAIL_S = 2.0
SPEED_DUTIES = (0.1, 0.2, 0.3, 0.4)
SPEED_HOLD_S = 5.0
SPEED_TAIL_S = 3.0

ROW_FIELDS = ["t", "tick", "dt_ms", "theta_deg", "gyro_dps", "wheel_l", "wheel_r",
              "u_l", "u_r", "vbat", "i2c_err", "seg", "phase", "mark", "imu_valid", "imu_fault"]

CONFIRM_COMMON = [
    "the robot sits on the stand and neither wheel touches anything",
    "the hand switch is within reach",
    "wire insulation and terminals were checked just now",
    "the floor under the robot is non-flammable and 2 m around is clear",
    "someone will watch the robot for the whole run",
]


# ---------------------------------------------------------------- schedule
def ramp_levels():
    n = int(round(RAMP_MAX / RAMP_STEP))
    return [round(k * RAMP_STEP, 4) for k in range(1, n + 1)]


def build_schedule(mode):
    """List of segments. Each segment is a dict with label, ask and phases;
    a phase is (name, u_l, u_r, seconds)."""
    segs = []
    if mode == "ramp":
        up = ramp_levels()
        for cmd in ("u_l", "u_r"):
            for sign in (1, -1):
                def u(d, cmd=cmd, sign=sign):
                    return (sign * d, 0.0) if cmd == "u_l" else (0.0, sign * d)
                phases = [("up", *u(d), RAMP_HOLD_S) for d in up]
                phases += [("down", *u(d), RAMP_HOLD_S) for d in reversed(up)]
                phases.append(("tail", 0.0, 0.0, RAMP_TAIL_S))
                segs.append({"label": f"{cmd}{'+' if sign > 0 else '-'}", "cmd": cmd,
                             "sign": sign, "phases": phases, "ask": True})
    elif mode == "speed":
        for sign in (1, -1):
            for d in SPEED_DUTIES:
                segs.append({"label": f"both {sign * d:+.1f}", "cmd": "both", "sign": sign,
                             "phases": [("hold", sign * d, sign * d, SPEED_HOLD_S),
                                        ("tail", 0.0, 0.0, SPEED_TAIL_S)],
                             "ask": False})
    else:
        raise ValueError(mode)
    return segs


# ---------------------------------------------------------------- helpers
def now_str():
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def git_state():
    def g(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"sha": g("rev-parse", "--short", "HEAD"), "dirty": bool(g("status", "--porcelain"))}


def out_paths(name):
    base = OUT_DIR / name
    return {k: Path(f"{base}{s}") for k, s in
            (("csv", ".csv"), ("meta", "-meta.json"), ("sup", "-sup.json"))}


def supervisor_cmd(argv, paths):
    return [sys.executable, "-m", "src.control.supervisor", "--report", str(paths["sup"]),
            "--", sys.executable, str(Path(__file__).resolve()), *argv]


def ensure_supervised(argv, paths, execvp=os.execvp):
    """Re-execute under the supervisor unless already under it."""
    if os.environ.get(HEARTBEAT_ENV) is not None:
        return
    cmd = supervisor_cmd(argv, paths)
    print("not under the supervisor: starting it now")
    os.chdir(ROOT)
    execvp(cmd[0], cmd)


def ask(prompt, read=input):
    return read(prompt).strip()


def start_conditions(switch, read=input):
    """Questions asked before any pin is claimed (no heartbeat yet)."""
    print("Start conditions (AGENTS.md 4-8). Answer y only if you checked it now.")
    answers = []
    qs = list(CONFIRM_COMMON)
    qs.append("the motor switch is ON" if switch == "on" else "the motor switch is OFF")
    for q in qs:
        a = ask(f"  {q}? [y/N] ", read).lower()
        answers.append({"q": q, "a": a, "time": now_str()})
        if a != "y":
            print("Not confirmed: nothing was started.")
            return None, None
    v = ask("  battery voltage now, multimeter at the pack [V] (- if not measured): ", read)
    answers.append({"q": "vbat_before", "a": v, "time": now_str()})
    vbat = None
    if v != "-":
        try:
            vbat = float(v)
        except ValueError:
            print(f"Not a number: {v!r}. Nothing was started.")
            return None, None
    if switch == "on":
        if vbat is None:
            print("The motor switch is ON: the battery voltage is needed. Nothing was started.")
            return None, None
        if vbat < VBAT_MIN:
            print(f"{vbat} V is below {VBAT_MIN} V. Nothing was started.")
            return None, None
    return answers, vbat


class LineReader(threading.Thread):
    """Puts (monotonic_ns, line) for every line typed. Daemon: never blocks exit."""

    def __init__(self, q, stream=sys.stdin):
        super().__init__(name="stdin", daemon=True)
        self.q = q
        self.stream = stream

    def run(self):
        for line in self.stream:
            self.q.put((time.monotonic_ns(), line.strip()))


PHASE_BANNER = {
    "up": "== UP: press Enter once when the wheel starts turning ==",
    "down": "== DOWN: press Enter once when the wheel stops ==",
    "tail": "== ZERO: command 0 ==",
    "hold": "== HOLD ==",
}


class Aborted(Exception):
    pass


# ---------------------------------------------------------------- runner
class Runner:
    """Writes the schedule at RATE_HZ. Everything external is injected for tests."""

    def __init__(self, drive, schedule, lines, log_put, imu=None,
                 clock_ns=time.monotonic_ns, sleep=time.sleep, say=print, on_tick=None):
        self.drive = drive
        self.schedule = schedule
        self.lines = lines          # queue of (t_ns, text)
        self.log_put = log_put
        self.imu = imu              # object with step(now_s) -> (theta, rate, i2c_err, valid, fault)
        self.clock_ns = clock_ns
        self.sleep = sleep
        self.say = say
        self.on_tick = on_tick
        self.period_ns = int(1e9 / RATE_HZ)
        self.tick = 0
        self.overruns = 0
        self.max_abs_u = 0.0
        self.marks = []             # dicts
        self.ignored = []           # non-empty lines typed while driving
        self.answers = {}           # label -> {"wheel": .., "dir": ..}
        self.vbat_after = None
        self.seg_i = -1
        self.phase = "start"
        self.u = (0.0, 0.0)
        self.dts = []
        self._t0 = None
        self._t_prev = None
        self._t_next = None
        self._step_t0 = None

    # one control tick: write, log, keep time
    def _tick(self, mark=""):
        t = self.clock_ns()
        if self._t0 is None:
            self._t0 = self._t_next = t
        dt_ms = None if self._t_prev is None else (t - self._t_prev) / 1e6
        if dt_ms is not None:
            self.dts.append(dt_ms)
        self._t_prev = t
        theta = rate = None
        i2c_err, valid, fault = "", "", ""
        if self.imu is not None:
            theta, rate, i2c_err, valid, fault = self.imu.step(t / 1e9)
        l, r = self.drive.write(*self.u)
        self.max_abs_u = max(self.max_abs_u, abs(l), abs(r))
        self.log_put([
            f"{(t - self._t0) / 1e9:.6f}", self.tick, "" if dt_ms is None else f"{dt_ms:.4f}",
            "" if theta is None else f"{theta:.4f}", "" if rate is None else f"{rate:.4f}",
            "", "", l, r, "", i2c_err, self.seg_i, self.phase, mark, valid, fault,
        ])
        self.tick += 1
        if self.on_tick:
            self.on_tick(self)
        self._t_next += self.period_ns
        slack = self._t_next - self.clock_ns()
        if slack > 0:
            self.sleep(slack / 1e9)
        else:
            self.overruns += 1

    def _lines(self):
        out = []
        while True:
            try:
                out.append(self.lines.get_nowait())
            except queue.Empty:
                return out

    def _check_abort(self, text):
        if text.lower() == "q":
            raise Aborted("q typed")

    def _wait_line(self, prompt, valid=None):
        """Hold zero until a line arrives (heartbeat continues). Returns the text."""
        self.u = (0.0, 0.0)
        self.say(prompt)
        while True:
            for _, text in self._lines():
                self._check_abort(text)
                if valid is None or text.lower() in valid:
                    return text
                self.say(f"  not one of {sorted(valid)}: {text!r}")
            self._tick()

    def _run_phase(self, name, ul, ur, seconds):
        if name != self.phase:
            self.say(PHASE_BANNER.get(name, f"== {name.upper()} =="))
        self.phase = name
        self.u = (ul, ur)
        self.say(f"    {name} u_l {ul:+.3f} u_r {ur:+.3f}")
        self._step_t0 = self.clock_ns()
        end = self._step_t0 + int(seconds * 1e9)
        while self.clock_ns() < end:
            mark = ""
            for t, text in self._lines():
                self._check_abort(text)
                if text != "":
                    # only a bare Enter is a mark; anything else is logged and ignored
                    self.ignored.append({"seg": self.seg_i, "phase": name, "tick": self.tick,
                                         "duty": max(abs(ul), abs(ur)), "text": text})
                    self.say(f"  ignored {text!r}: only Enter marks, q stops")
                    continue
                mark = "1"
                self.marks.append({
                    "seg": self.seg_i, "label": self.schedule[self.seg_i]["label"],
                    "phase": name, "u_l": ul, "u_r": ur, "duty": max(abs(ul), abs(ur)),
                    "s_into_step": (t - self._step_t0) / 1e9, "tick": self.tick, "text": text,
                })
                self.say(f"  mark: {name} at duty {max(abs(ul), abs(ur)):.3f}")
            self._tick(mark)

    def run(self):
        for i, seg in enumerate(self.schedule):
            self.seg_i = i
            self.phase = "ready"
            self._wait_line(f"[{i + 1}/{len(self.schedule)}] next: {seg['label']}. "
                            "Enter = start, q = stop")
            self.say(f"  running {seg['label']}")
            for name, ul, ur, s in seg["phases"]:
                self._run_phase(name, ul, ur, s)
            self.u = (0.0, 0.0)
            if seg["ask"]:
                self.phase = "ask"
                wheel = self._wait_line("  which wheel turned? L / R / both / none",
                                        {"l", "r", "both", "none"})
                d = self._wait_line("  which way, robot front = +X? F / B / none",
                                    {"f", "b", "none"})
                self.answers[seg["label"]] = {"wheel": wheel.lower(), "dir": d.lower()}
        self.phase = "end"
        v = self._wait_line("battery voltage now [V] (- if not measured)")
        self.vbat_after = None if v == "-" else _float_or_text(v)
        self.u = (0.0, 0.0)
        self._tick()


def _float_or_text(v):
    try:
        return float(v)
    except ValueError:
        return v


def ramp_results(schedule, marks, answers):
    """First start mark going up and first stop mark going down, per segment."""
    out = []
    for i, seg in enumerate(schedule):
        if not seg["ask"]:
            continue
        mine = [m for m in marks if m["seg"] == i]
        start = [m for m in mine if m["phase"] == "up"]
        stop = [m for m in mine if m["phase"] in ("down", "tail")]
        out.append({
            "label": seg["label"],
            "start_duty": start[0]["duty"] if start else None,
            "start_s_into_step": start[0]["s_into_step"] if start else None,
            "stop_duty": stop[0]["duty"] if stop else None,
            "stop_phase": stop[0]["phase"] if stop else None,
            "stop_s_into_step": stop[0]["s_into_step"] if stop else None,
            "marks_up": len(start), "marks_down": len(stop),
            **answers.get(seg["label"], {}),
        })
    return out


def premise_problems(runner, rows_written, mode, aborted):
    """AGENTS.md 5-4: the run must have done what it claims."""
    p = []
    if runner.tick == 0:
        p.append("no control ticks")
    if rows_written != runner.tick:
        p.append(f"rows_written {rows_written} != ticks {runner.tick}")
    if runner.drive.writes != runner.tick:
        p.append(f"drive writes {runner.drive.writes} != ticks {runner.tick}")
    if runner.drive.clipped:
        p.append(f"{runner.drive.clipped} command(s) were clipped")
    if not aborted:
        want = RAMP_MAX if mode == "ramp" else max(SPEED_DUTIES)
        if abs(runner.max_abs_u - want) > 1e-9:
            p.append(f"largest command {runner.max_abs_u} != {want}")
        missing = [s["label"] for s in runner.schedule if s["ask"] and s["label"] not in runner.answers]
        if missing:
            p.append(f"no wheel/direction answer for {missing}")
    return p


# ---------------------------------------------------------------- hardware
class ImuStep:
    """IMU read + tilt for the log only; the test never depends on it."""

    def __init__(self, monitor, calib):
        from src.control.complementary import ComplementaryFilter
        from src.sensing.imu_calib import tilt_inputs
        self.m = monitor
        self.c = calib
        self.f = ComplementaryFilter(calib.tau_s)
        self.tilt = tilt_inputs
        self.t_prev = None

    def step(self, now):
        r = self.m.update(now)
        theta = rate = None
        if r.valid:
            theta_acc, rate = self.tilt(r.raw, self.c)
            dt = 0.0 if self.t_prev is None else now - self.t_prev
            theta = self.f.update(theta_acc, rate, dt)
            self.t_prev = now
        else:
            self.f.reset()
            self.t_prev = None
        return theta, rate, self.m.counts["i2c"], int(r.valid), r.fault


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=("ramp", "speed"))
    ap.add_argument("name")
    ap.add_argument("--switch", choices=("on", "off"), required=True)
    ap.add_argument("--imu", choices=IMU_KINDS, default=DEFAULT_IMU, help="IMU model (log only)")
    a = ap.parse_args(argv)

    paths = out_paths(a.name)
    existing = [str(p) for p in paths.values() if p.exists()]  # sup.json is written at the end
    if existing:
        print(f"FAIL  already exists, runs are never overwritten: {existing}")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ensure_supervised(argv, paths)

    exit_on_sigterm()
    answers, vbat_before = start_conditions(a.switch)
    if answers is None:
        return 1

    import lgpio
    from src.common.runtime import LogThread
    from src.sensing import imu_monitor as im
    from src.sensing.imu_calib import CalibError, check_axes, load_calib

    schedule = build_schedule(a.mode)
    meta = {"name": a.name, "mode": a.mode, "switch": a.switch, "start": now_str(),
            "confirm": answers, "git": git_state(), "argv": sys.argv,
            "applied": {"rate_hz": RATE_HZ, "pwm_freq_hz": PWM_FREQ_HZ,
                        "test_max_duty": TEST_MAX_DUTY, "motor_max_duty": MOTOR_MAX_DUTY,
                        "ramp_max": RAMP_MAX, "ramp_step": RAMP_STEP, "ramp_hold_s": RAMP_HOLD_S,
                        "ramp_tail_s": RAMP_TAIL_S, "speed_duties": SPEED_DUTIES,
                        "speed_hold_s": SPEED_HOLD_S, "speed_tail_s": SPEED_TAIL_S,
                        "vbat_min": VBAT_MIN, "vbat_before": vbat_before,
                        "python": platform.python_version(), "kernel": platform.release()},
            "schedule": [{k: v for k, v in s.items() if k != "phases"} | {"n_phases": len(s["phases"])}
                         for s in schedule]}

    lines = queue.Queue()
    LineReader(lines).start()
    log = LogThread(str(paths["csv"]), ROW_FIELDS)
    aborted = None
    runner = None
    with open_imu(a.imu) as (dev, imu_info):
        meta["applied"].update(imu_info, imu_spec=dataclasses.asdict(dev.spec))
        calib = load_calib()
        bad_axes = check_axes(calib, dev.spec)
        if bad_axes:
            raise CalibError("; ".join(bad_axes))
        monitor = im.ImuMonitor(dev, sat_fields=(calib.rate_axis,))
        monitor.start(time.monotonic())
        imu = ImuStep(monitor, calib)
        log.start()
        try:
            with LgpioDrive(lgpio, heartbeat_fd=heartbeat_fd_from_env()) as drive:
                runner = Runner(drive, schedule, lines, log.q.put, imu=imu)
                try:
                    runner.run()
                except (Aborted, KeyboardInterrupt) as e:
                    aborted = repr(e) or "KeyboardInterrupt"
                    print(f"STOPPED  {aborted}: estop now")
        finally:
            log.stop()
    meta["end"] = now_str()
    meta["aborted"] = aborted
    dts = sorted(runner.dts) if runner else []
    meta["summary"] = {
        "ticks": runner.tick if runner else 0, "rows_written": log.rows_written,
        "overruns": runner.overruns if runner else None,
        "dt_ms_mean": sum(dts) / len(dts) if dts else None, "dt_ms_max": dts[-1] if dts else None,
        "drive_writes": runner.drive.writes if runner else 0,
        "drive_clipped": runner.drive.clipped if runner else 0,
        "max_abs_u": runner.max_abs_u if runner else None,
        "imu_fault_counts": monitor.counts, "vbat_after": runner.vbat_after if runner else None,
    }
    meta["marks"] = runner.marks if runner else []
    meta["answers"] = runner.answers if runner else {}
    meta["ignored_lines"] = runner.ignored if runner else []
    if a.mode == "ramp" and runner:
        meta["results"] = ramp_results(schedule, runner.marks, runner.answers)
    problems = premise_problems(runner, log.rows_written, a.mode, aborted) if runner else ["never ran"]
    meta["premise_problems"] = problems
    with open(paths["meta"], "w") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)

    print(json.dumps(meta["summary"], indent=2))
    for r in meta.get("results", []):
        print(f"  {r['label']:5s} start {r['start_duty']}  stop {r['stop_duty']} ({r['stop_phase']})"
              f"  marks {r['marks_up']}/{r['marks_down']}  wheel {r.get('wheel')} dir {r.get('dir')}")
    if isinstance(meta["summary"]["vbat_after"], float) and meta["summary"]["vbat_after"] < VBAT_MIN:
        print(f"WARN  battery {meta['summary']['vbat_after']} V is below {VBAT_MIN} V")
    for msg in problems:
        print(f"FAIL  {msg}")
    print(f"done  {paths['csv']}  (now: python3 tools/check_log.py {paths['csv']} --rate {RATE_HZ})")
    return 1 if (problems or aborted) else 0


if __name__ == "__main__":
    sys.exit(main())
