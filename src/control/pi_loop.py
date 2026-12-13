"""Pi-only control loop: IMU -> tilt -> PD -> drive at 200 Hz, ROS off.

--drive null (default): no GPIO. The command is 0 unless --kp/--kd are given
  (a dry run of the PD law on the real IMU), and --arm arms automatically.
--drive lgpio: real MDD3A outputs (AGENTS.md 3, 8-B). Then:
  - the loop always runs under src/control/supervisor.py (re-executes itself
    under it; report <out>-sup.json), after start-condition questions and the
    battery voltage (needed with --switch on);
  - it arms only when Enter is typed, the IMU has settled and |theta| <= ARM_MAX_DEG;
  - any FAULT (fall beyond FALL_ANGLE_DEG, IMU fault, bad command) or q + Enter
    or Ctrl-C -> estop (PWM off, then LOW, latched), POST_STOP_S more seconds
    of logging, then the run ends. Re-arming needs a new run;
  - --probe-pin N reads an input wired to a motor output every tick (stop
    checked on the pin, AGENTS.md 3-8);
  - --tilt-plan "+10:3,0:2,-10:3,0:2" (default) guides the hand tilt after
    arming: a second Enter starts it; then hold each angle (+-TOL) for its
    seconds, with no time limit to reach it, then tilt forward past the fall
    limit. A display thread prints a banner at each step and refreshes
    theta / target / in-band time left every 0.2 s;
    the segment is logged in column `seg`. Not completing the plan, or no fall
    cut-off after it, fails the run;
  - --free-s S (upright start, no release, --tilt-plan none): S seconds after
    arming the output goes to 0, then estop, and the run ends (fixed length);
  - --demo skips the start-condition questions and the battery entry (the
    operator checks them; meta start.confirm = "skipped (demo)", vbat null).
Disk writes happen in the log thread (src/common/runtime.py).

Outputs: <out>.csv (one row per tick) and <out>-meta.json (applied settings).
Without a measured calibration file the loop still logs raw data, but the
tilt columns stay empty and --arm is refused.

Positive controls (AGENTS.md 4-4, 5-4):
  --pause-at S --pause-ms MS  stop the loop once -> check_log must say VOID
  --inject-i2c-at S           one failed read -> i2c_err +1, and FAULT if armed
  Log row deletion is checked afterwards on a copy of the CSV.

Exit status 1 if the run did not do what it claims (no ticks, lost rows, IMU
never ready, arming refused, unexpected or undetected fault, a probe that saw
HIGH after the stop or never saw HIGH while driving). A fall cut-off is an
outcome of the run, not a failure; a q / Ctrl-C stop exits 1.

Example:
  python3 -m src.control.pi_loop --duration 60 --out logs/runs/<experiment>/run1
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import operator
import os
import platform
import queue
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

from hw.limits import (ARM_MAX_DEG, BAL_MAX_DUTY, FALL_ANGLE_DEG, MOTOR_MAX_DUTY, REF_SHIFT_MAX_DEG,
                       RELEASE_ARM_MAX_DEG, RELEASE_GYRO_MAX_DPS, VBAT_MIN)
from src.common.runtime import LogThread, i2c_clock_hz, pct, read_text
from src.control.balance_core import (ARMED, DISARMED, FAULT, BalanceCore, PDController,
                                       zero_controller)
from src.control.drive import (HEARTBEAT_ENV, MOTOR_SIGN, PWM_FREQ_HZ, LgpioDrive, NullDrive,
                               exit_on_sigterm, heartbeat_fd_from_env)
from src.control.tilt_guide import DEFAULT_PLAN, DEFAULT_TOL_DEG, TiltGuide, parse_plan
from src.sensing import imu_monitor as im
from src.sensing.imu_calib import DEFAULT_PATH, CalibError, check_axes, load_calib
from src.sensing.imu_device import DEFAULT_IMU, IMU_KINDS, open_imu

ROW_HEAD = [
    "t", "tick", "dt_ms", "work_us",
    # AGENTS.md 8-B minimum fields; wheel_* and vbat have no sensor yet
    "theta_deg", "gyro_dps", "wheel_l", "wheel_r", "u_l", "u_r", "vbat", "i2c_err",
    "theta_acc_deg",
]
ROW_TAIL = [
    "imu_valid", "imu_fault", "state", "fault", "step_us", "paused", "q_depth",
    "event", "probe", "seg", "u_i", "v_hat", "theta_ref_eff",
]


def row_fields(raw_fields) -> list[str]:
    """CSV header: the sensor's raw fields (device spec) sit between head and tail."""
    return ROW_HEAD + list(raw_fields) + ROW_TAIL


POST_STOP_S = 1.0      # lgpio: keep logging (and probing) this long after a stop

CONFIRM = [
    "the hand switch is within reach",
    "wire insulation and terminals were checked just now",
    "the floor is non-flammable and 2 m around the robot is clear",
    "someone will watch the robot for the whole run",
]


class InjectI2cError:
    """Wraps a device so that one read fails on request."""

    def __init__(self, dev):
        self.dev = dev
        self.fail_next = False
        self.injected = 0

    @property
    def spec(self):
        return self.dev.spec

    def configure(self):
        return self.dev.configure()

    def health_check(self):
        return self.dev.health_check()

    def read_raw(self):
        if self.fail_next:
            self.fail_next = False
            self.injected += 1
            raise OSError("injected I2C failure")
        return self.dev.read_raw()


def cell(value, fmt=".4f"):
    return "" if value is None else format(value, fmt)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", required=True, help="output prefix")
    p.add_argument("--duration", type=float, default=60.0, help="seconds")
    p.add_argument("--rate", type=float, default=200.0, help="Hz")
    p.add_argument("--calib", default=DEFAULT_PATH)
    p.add_argument("--imu", choices=IMU_KINDS, default=DEFAULT_IMU, help="IMU model (src/sensing/imu_device.py)")
    p.add_argument("--arm", action="store_true", help="null drive: arm once the IMU has settled")
    p.add_argument("--drive", choices=("null", "lgpio"), default="null")
    p.add_argument("--switch", choices=("on", "off"), help="lgpio: motor switch state (required)")
    p.add_argument("--setup", help="lgpio: how the robot is held, e.g. stand / tether (required)")
    p.add_argument("--kp", type=float, default=None, help="duty per deg (PD); omit for zero output")
    p.add_argument("--kd", type=float, default=0.0, help="duty per deg/s")
    p.add_argument("--ki", type=float, default=0.0, help="duty per deg s (integral of theta - theta_ref)")
    p.add_argument("--theta-ref", type=float, default=0.0,
                   help="balance angle [deg] the PD law holds (arm and fall still use theta)")
    p.add_argument("--i-max", type=float, default=None,
                   help="anti-windup: |ki * I| <= this (default --max-duty)")
    p.add_argument("--kv", type=float, default=0.0,
                   help="speed loop: deg of theta_ref shift per duty of v_hat (0 = off)")
    p.add_argument("--tau-m", type=float, default=0.15,
                   help="speed loop: motor time constant [s] of the v_hat model (assumption)")
    p.add_argument("--max-duty", type=float, default=BAL_MAX_DUTY, help="per-run output limit")
    p.add_argument("--probe-pin", type=int, default=None, help="lgpio: input GPIO wired to a motor pin")
    p.add_argument("--hold-mark", type=float, default=20.0,
                   help="no drive: print a 'hold still from now' line at this time [s]")
    p.add_argument("--tilt-plan", default=DEFAULT_PLAN, help="lgpio: <deg>:<s>,... or 'none'")
    p.add_argument("--tilt-tol", type=float, default=DEFAULT_TOL_DEG, help="lgpio: band [deg]")
    p.add_argument("--release-deg", type=float, default=None,
                   help="lgpio: arm only with theta - theta_ref within --release-tol of this [deg]")
    p.add_argument("--release-steps", default=None,
                   help="lgpio: release ladder, e.g. 7,8,9,10 [deg]; Enter while armed ends a trial")
    p.add_argument("--release-tol", type=float, default=0.5, help="lgpio: band [deg]")
    p.add_argument("--pause-at", type=float, default=None, help="seconds")
    p.add_argument("--pause-ms", type=float, default=100.0)
    p.add_argument("--inject-i2c-at", type=float, default=None, help="seconds")
    p.add_argument("--free-s", type=float, default=None,
                   help="lgpio upright start: end the run this many seconds after arming")
    p.add_argument("--demo", action="store_true",
                   help="lgpio: skip the start-condition questions and the battery entry (demo only)")
    return p


def check_args(a) -> list[str]:
    p = []
    if a.drive == "lgpio":
        if a.switch is None or not a.setup:
            p.append("--drive lgpio needs --switch on|off and --setup")
        if a.arm:
            p.append("--drive lgpio arms on Enter only; --arm is for the null drive")
        if a.kp is None:
            p.append("--drive lgpio needs --kp")
        if a.inject_i2c_at is not None or a.pause_at is not None:
            p.append("fault injection is for the null drive only")
        if a.tilt_plan != "none":
            try:
                TiltGuide(parse_plan(a.tilt_plan), a.tilt_tol)
            except ValueError as e:
                p.append(str(e))
    elif a.probe_pin is not None or a.switch is not None:
        p.append("--probe-pin and --switch are for --drive lgpio")
    if a.demo and a.drive != "lgpio":
        p.append("--demo is for --drive lgpio")
    if a.free_s is not None:
        if a.drive != "lgpio":
            p.append("--free-s is for --drive lgpio")
        elif not (0 < a.free_s < a.duration):
            p.append("--free-s must be > 0 and below --duration")
        elif a.tilt_plan != "none" or a.release_deg is not None or a.release_steps is not None:
            p.append("--free-s is for an upright start: --tilt-plan none and no release")
    if a.kp is None and a.kd:
        p.append("--kd needs --kp")
    if a.kp is None and a.ki:
        p.append("--ki needs --kp")
    if a.kp is None and a.theta_ref:
        p.append("--theta-ref needs --kp")
    if a.kp is None and a.kv:
        p.append("--kv needs --kp")
    targets = None
    if a.release_deg is not None and a.release_steps is not None:
        p.append("give --release-deg or --release-steps, not both")
    else:
        try:
            targets = release_targets(a)
        except ValueError as e:
            p.append(str(e))
    if targets:
        if a.drive != "lgpio" or a.kp is None:
            p.append("--release-deg is for --drive lgpio with --kp")
        elif a.tilt_plan != "none":
            p.append("--release-deg needs --tilt-plan none")
        elif not (0 < a.release_tol <= 2.0):
            p.append("--release-tol must be in (0, 2] deg")
        elif not all(abs(a.theta_ref + d) + a.release_tol <= RELEASE_ARM_MAX_DEG for d in targets):
            p.append(f"--theta-ref + release target +- tol must stay within {RELEASE_ARM_MAX_DEG} deg")
    return p


def release_targets(a) -> list[float]:
    """Release targets [deg] in trial order (empty = no release start)."""
    if a.release_steps is not None:
        try:
            out = [float(x) for x in a.release_steps.split(",")]
        except ValueError:
            raise ValueError(f"--release-steps must be numbers like 7,8,9,10: {a.release_steps!r}")
        if not out or not all(math.isfinite(x) for x in out):
            raise ValueError(f"--release-steps must be numbers like 7,8,9,10: {a.release_steps!r}")
        return out
    return [] if a.release_deg is None else [a.release_deg]


def make_controller(a):
    if a.kp is None:
        return zero_controller, None
    pd = PDController(a.kp, a.kd, a.max_duty, a.theta_ref, a.ki, a.rate, a.kv, a.tau_m, a.i_max)
    return pd, pd


def run(a, device, applied_extra=None, lg=None, lines=None, start_info=None) -> int:
    """lg / lines / start_info are given for --drive lgpio (lines: queue of typed lines)."""
    out_files = (a.out + ".csv", a.out + "-meta.json")
    if any(os.path.exists(f) for f in out_files):
        print(f"FAIL  {a.out} already exists; runs are never overwritten")
        return 1
    bad = check_args(a)
    if bad:
        for m in bad:
            print(f"FAIL  {m}")
        return 1
    real = a.drive == "lgpio"
    calib, calib_note = None, ""
    try:
        calib = load_calib(a.calib)
        bad_axes = check_axes(calib, device.spec)
        if bad_axes:
            raise CalibError("; ".join(bad_axes))
    except CalibError as e:
        calib = None
        calib_note = str(e)
        print(f"NOTE  no usable calibration, tilt not computed: {calib_note}")
        if a.arm or real:
            print("FAIL  arming needs a measured calibration file")
            return 1

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    started = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    dev = InjectI2cError(device)
    monitor = im.ImuMonitor(dev, sat_fields=(calib.rate_axis,) if calib else None)
    controller, pd = make_controller(a)
    if real:
        drive = LgpioDrive(lg, heartbeat_fd=heartbeat_fd_from_env())
    else:
        drive = NullDrive()
    probe_h = None
    if real and a.probe_pin is not None:
        probe_h = lg.gpiochip_open(0)
        lg.gpio_claim_input(probe_h, a.probe_pin)
    core = BalanceCore(monitor, calib, drive, controller)
    core.prepare(time.monotonic())
    guide = TiltGuide(parse_plan(a.tilt_plan), a.tilt_tol) if real and a.tilt_plan != "none" else None
    shown = {"theta": None, "on": False, "gyro": None}  # read by the display thread only
    targets = release_targets(a) if real else []
    release = bool(targets)
    trials: list[dict] = []  # one per arm in a release run
    cur = {"i": 0}           # index of the next / current release target

    def target():
        return targets[min(cur["i"], len(targets) - 1)]

    def release_check(theta, gyro):
        """Problems with the release start (empty = ready)."""
        if theta is None or gyro is None:
            return ["no tilt / rate yet"]
        why = []
        e = theta - a.theta_ref
        if not abs(e - target()) <= a.release_tol:
            why.append(f"theta - theta_ref {e:+.2f} deg is not within "
                       f"{target():+.2f} +- {a.release_tol:g}")
        if not abs(gyro) <= RELEASE_GYRO_MAX_DPS:
            why.append(f"gyro {gyro:+.1f} dps is not within {RELEASE_GYRO_MAX_DPS:g} (hold still)")
        return why
    stop_display = threading.Event()

    def display():
        last = None
        while not stop_display.wait(0.2):
            if release and shown["on"]:
                th, g = shown["theta"], shown["gyro"]
                ok = "READY: Enter" if not release_check(th, g) else "-"
                e = "  --  " if th is None else f"{th - a.theta_ref:+6.2f}"
                gs = "  --  " if g is None else f"{g:+6.1f}"
                print(f"\r  trial {cur['i'] + 1}/{len(targets)}  theta - theta_ref {e} deg (target {target():+.2f} +- "
                      f"{a.release_tol:g})  gyro {gs} dps  {ok}      ", end="", flush=True)
            if shown["on"] and guide is not None:
                key = (guide.started, guide.i)
                if key != last:
                    print("\n" + guide.banner(), flush=True)
                    last = key
                print("\r" + guide.prompt(shown["theta"]) + "      ", end="", flush=True)

    disp = threading.Thread(target=display, name="display", daemon=True)
    if guide is not None or release:
        disp.start()

    n_ticks = int(round(a.duration * a.rate))
    hold_tick = int(round(a.hold_mark * a.rate)) if a.hold_mark < a.duration else None
    post_ticks = int(round(POST_STOP_S * a.rate))
    period_ns = int(1e9 / a.rate)
    inject_tick = None if a.inject_i2c_at is None else int(a.inject_i2c_at * a.rate)
    pause_tick = None if a.pause_at is None else int(a.pause_at * a.rate)
    dts, works, steps = [], [], []
    ticks = overruns = valid = thetas = pauses = 0
    first_ready = armed_tick = fault_tick = stop_tick = None
    free_ticks = None if a.free_s is None else int(round(a.free_s * a.rate))
    free_end_tick = None
    last_gyro = None  # gyro_dps of the last tick, for the release check at arm
    imu_fault_tick = None  # first tick whose reading latched an IMU fault
    arm_problems: list[str] = []
    events: list[dict] = []
    aborted = None
    probe_hi_armed = probe_hi_after = probe_n_after = 0
    end_tick = n_ticks

    def stop_now(tick, why):
        nonlocal stop_tick, end_tick
        if stop_tick is not None:
            return
        drive.estop()  # PWM off, then LOW; tells the supervisor
        stop_tick = tick
        end_tick = min(n_ticks, tick + 1 + post_ticks) if real else end_tick
        events.append({"tick": tick, "event": f"estop ({why})"})
        print(f"STOPPED  {why} at tick {tick}: estop done, logging {POST_STOP_S:g} s more")

    raw_fields = monitor.spec.raw_fields
    raw_get = operator.attrgetter(*raw_fields)
    log = LogThread(a.out + ".csv", row_fields(raw_fields))
    log.start()
    try:
        t0 = t_next = time.monotonic_ns()
        t_prev = None
        tick = 0
        while tick < end_tick:
            event = ""
            paused = int(tick == pause_tick)
            if paused:
                time.sleep(a.pause_ms / 1e3)
                pauses += 1
                t_next = time.monotonic_ns()  # restart the schedule after the pause
            if tick == inject_tick:
                dev.fail_next = True
            t_start = time.monotonic_ns()
            dt_ms = None if t_prev is None else (t_start - t_prev) / 1e6
            t_prev = t_start

            # operator input (lgpio): q = stop, Enter = arm
            if real and lines is not None:
                while True:
                    try:
                        text = lines.get_nowait()
                    except queue.Empty:
                        break
                    if text.lower() == "q":
                        if stop_tick is None:
                            if trials and trials[-1]["end"] is None:
                                trials[-1].update(end_tick=tick, end="q")
                            aborted = aborted or "q typed"
                            core.disarm("abort")
                            stop_now(tick, "q typed")
                            event = "q"
                    elif text == "" and release and core.state == ARMED and stop_tick is None:
                        core.end_trial()
                        event = "trial_end"
                        trials[-1].update(end_tick=tick, end="enter")
                        events.append({"tick": tick, "event": "trial_end", "target": target()})
                        cur["i"] += 1
                        if cur["i"] >= len(targets):
                            print(f"\nTRIAL END  at tick {tick}: all {len(targets)} trials done.")
                            stop_now(tick, "release steps done")
                        else:
                            print(f"\nTRIAL END  at tick {tick}. Output 0. Next: trial "
                                  f"{cur['i'] + 1}/{len(targets)}, target {target():+.2f} deg. "
                                  "Tilt, hold still, Enter.", flush=True)
                    elif (text == "" and guide is not None and armed_tick is not None
                          and not guide.started and stop_tick is None):
                        guide.start()
                        event = "plan_start"
                        events.append({"tick": tick, "event": "plan_start", "theta": core.theta})
                    elif text == "" and (armed_tick is None or (release and core.state == DISARMED)) \
                            and stop_tick is None:
                        why = []
                        arm_max = RELEASE_ARM_MAX_DEG if release else ARM_MAX_DEG
                        if not monitor.ready:
                            why.append("IMU not settled")
                        if core.theta is None or not abs(core.theta) <= arm_max:
                            why.append(f"tilt {core.theta} deg is not within {arm_max} deg")
                        if release:
                            why += release_check(core.theta, last_gyro)
                        why = why or core.arm()
                        if why:
                            event = "arm_refused"
                            print(f"  not armed: {why}")
                            events.append({"tick": tick, "event": "arm_refused", "why": why})
                        else:
                            armed_tick = tick if armed_tick is None else armed_tick
                            event = "arm"
                            if release:
                                trials.append({"target": target(), "arm_tick": tick,
                                               "e0": core.theta - a.theta_ref, "gyro0_dps": last_gyro,
                                               "end_tick": None, "end": None})
                            if pd:
                                pd.reset()
                            shown["on"] = False
                            print(f"\nARMED  at tick {tick}, theta {core.theta:.2f} deg. q + Enter stops.",
                                  flush=True)
                            events.append({"tick": tick, "event": "arm", "theta": core.theta,
                                           "e": core.theta - a.theta_ref, "gyro_dps": last_gyro})

            s = core.step(t_start / 1e9)
            last_gyro = s.gyro_dps
            if release and core.state == DISARMED and stop_tick is None and monitor.ready:
                shown["theta"], shown["gyro"], shown["on"] = s.theta_deg, s.gyro_dps, True
            if real and s.state == FAULT and stop_tick is None:
                shown["on"] = False
                print()
                stop_now(tick, f"fault {s.fault}")
                if trials and trials[-1]["end"] is None:
                    trials[-1].update(end_tick=tick, end=f"fault {s.fault}")
            seg = ""
            if release and trials and (trials[-1]["end"] is None or trials[-1]["end_tick"] == tick):
                seg = f"r{trials[-1]['target']:g}"
            if guide is not None and s.state == ARMED and s.theta_deg is not None:
                seg = guide.label
                if guide.update(s.theta_deg, s.u[0], (dt_ms or 0.0) / 1e3) == "next":
                    event = event or "next"
                    events.append({"tick": tick, "event": "next", "to": guide.label})
                shown["theta"], shown["on"] = s.theta_deg, True
            if (free_ticks is not None and armed_tick is not None and stop_tick is None
                    and tick - armed_tick >= free_ticks and core.end_trial()):
                free_end_tick = tick
                event = event or "free_end"
                events.append({"tick": tick, "event": "free_end", "after_arm_s": a.free_s})
                print(f"\nFREE END  {a.free_s:g} s after arm: output 0.", flush=True)
                stop_now(tick, "free time done")
            step_us = (time.monotonic_ns() - t_start) / 1e3
            if first_ready is None and monitor.ready:
                first_ready = tick
                if real:
                    print("IMU settled. Hold the robot at the release tilt shown below, still, and "
                          "press Enter to arm; let go once the wheels move." if release else
                          "IMU settled. Hold the robot upright and press Enter to arm.")
                else:
                    print("IMU settled. Move the robot to the mat now.", flush=True)
            if not real and tick == hold_tick:
                print(f"t = {a.hold_mark:g} s: hold still from now until the end.", flush=True)
            if a.arm and armed_tick is None and monitor.ready:
                arm_problems = core.arm()  # tried on ready ticks until it succeeds once, never again
                if not arm_problems:
                    armed_tick = tick
                    if pd:
                        pd.reset()
            if imu_fault_tick is None and s.reading.fault and monitor.faulted:
                imu_fault_tick = tick
            if fault_tick is None and s.state == FAULT:
                fault_tick = tick

            probe = ""
            if probe_h is not None:
                probe = lg.gpio_read(probe_h, a.probe_pin)
                if stop_tick is not None and tick > stop_tick:
                    probe_n_after += 1
                    probe_hi_after += int(probe != 0)
                elif s.state == ARMED:
                    probe_hi_armed += int(probe != 0)

            raw = s.reading.raw
            valid += int(s.reading.valid)
            thetas += int(s.theta_deg is not None)
            raw_cells = [""] * len(raw_fields) if raw is None else raw_get(raw)
            work_us = (time.monotonic_ns() - t_start) / 1e3
            log.q.put([
                f"{(t_start - t0) / 1e9:.6f}", tick, cell(dt_ms), f"{work_us:.1f}",
                cell(s.theta_deg), cell(s.gyro_dps), "", "", s.u[0], s.u[1], "", monitor.counts["i2c"],
                cell(s.theta_acc_deg), *raw_cells,
                int(s.reading.valid), s.reading.fault, s.state, s.fault, f"{step_us:.1f}",
                paused, log.q.qsize(), event, probe, seg, f"{pd.u_i:.6f}" if pd else "",
                f"{pd.v_hat:.6f}" if pd else "", f"{pd.theta_ref_eff:.4f}" if pd else "",
            ])
            if dt_ms is not None:
                dts.append(dt_ms)
            works.append(work_us)
            steps.append(step_us)
            ticks += 1
            tick += 1

            t_next += period_ns
            slack = t_next - time.monotonic_ns()
            if slack > 0:
                time.sleep(slack / 1e9)
            else:
                overruns += 1
    except KeyboardInterrupt:
        aborted = "KeyboardInterrupt"
        print("STOPPED  Ctrl-C: estop now")
    finally:
        stop_display.set()
        if real:
            drive.close()  # estop (again, harmless) + release
            if probe_h is not None:
                try:
                    lg.gpio_free(probe_h, a.probe_pin)
                    lg.gpiochip_close(probe_h)
                except Exception:
                    pass
        else:
            drive.stop()
        log.stop()

    def dist(xs):
        return {"mean": statistics.mean(xs), "sd": statistics.pstdev(xs),
                "p99": pct(xs, 0.99), "max": max(xs)} if xs else None

    # An IMU fault that first latched after the motors were already stopped
    # (e.g. the gyro saturating while the robot hits the floor after the fall
    # cut-off) cannot have affected the drive: it is a note, not a failure.
    imu_after_stop = bool(real and stop_tick is not None and imu_fault_tick is not None
                          and imu_fault_tick > stop_tick)
    if trials and trials[-1]["end"] is None:
        trials[-1]["end"] = "q" if aborted == "q typed" else (aborted or "duration")
    summary = {
        "ticks": ticks, "rows_written": log.rows_written, "overruns": overruns,
        "dt_ms": dist(dts), "work_us": dist(works), "step_us": dist(steps),
        "valid_ticks": valid, "theta_ticks": thetas, "first_ready_tick": first_ready,
        "imu_fault_counts": monitor.counts, "injected_i2c": dev.injected, "pauses": pauses,
        "armed_tick": armed_tick, "fault_tick": fault_tick, "arm_problems": arm_problems,
        "final_state": core.state, "final_fault": core.fault, "stop_tick": stop_tick,
        "aborted": aborted, "events": events,
        "imu_fault_tick": imu_fault_tick,
        "imu_fault_after_stop": imu_after_stop,
        "drive_writes": drive.writes, "drive_clipped": drive.clipped,
        "pd_clipped": pd.clipped if pd else None,
        "tilt_guide": guide.summary() if guide else None,
        "trials": trials if release else None,
        "free_end_tick": free_end_tick,
        "probe": None if probe_h is None else {
            "pin": a.probe_pin, "high_ticks_while_armed": probe_hi_armed,
            "ticks_after_stop": probe_n_after, "high_ticks_after_stop": probe_hi_after},
    }
    meta = {
        "started": started, "args": vars(a), "argv": sys.argv,
        "start": start_info,
        "applied": {
            "rate_hz": a.rate, "drive": "LgpioDrive" if real else "NullDrive",
            "controller": {"law": "pid" if pd.ki else "pd", "kp": pd.kp, "ki": pd.ki, "kd": pd.kd,
                           "max_duty": pd.max_duty, "theta_ref": pd.theta_ref, "i_dt_s": pd.dt,
                           "kv": pd.kv, "tau_m": pd.tau_m, "i_max": pd.i_max, "ref_shift_max_deg": REF_SHIFT_MAX_DEG}
            if pd else "zero",
            "motor_sign": MOTOR_SIGN if real else None, "pwm_freq_hz": PWM_FREQ_HZ if real else None,
            "arm_max_deg": ARM_MAX_DEG if real else None,
            "free_s": a.free_s,
            "release": {"deg": targets[0] if len(targets) == 1 else None,
                        "steps": targets, "tol": a.release_tol,
                        "gyro_max_dps": RELEASE_GYRO_MAX_DPS,
                        "arm_max_deg": RELEASE_ARM_MAX_DEG} if release else None, "post_stop_s": POST_STOP_S if real else None,
            "motor_max_duty": MOTOR_MAX_DUTY, "fall_angle_deg": FALL_ANGLE_DEG,
            "imu_spec": dataclasses.asdict(monitor.spec),
            "imu_registers_readback": monitor.applied, "i2c_clock_hz": i2c_clock_hz(1),
            "calib": vars(calib) if calib else None, "calib_note": calib_note,
            "settle": {"min_s": im.SETTLE_MIN_S, "window": im.SETTLE_WINDOW,
                       "gyro_pp_lsb": monitor.spec.settle_gyro_pp},
            "frozen_run": im.FROZEN_RUN, "reg_check_every": im.REG_CHECK_EVERY,
            "python": platform.python_version(), "kernel": platform.release(),
            "cpu_governor": read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"),
            "vbat": (start_info or {}).get("vbat_before"),
            **(applied_extra or {}),
        },
        "summary": summary,
    }
    with open(a.out + "-meta.json", "w") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in summary.items() if k != "events"}, indent=2))

    # Premise checks (AGENTS.md 5-4)
    problems = []
    if ticks == 0:
        problems.append("no control ticks")
    if log.rows_written != ticks:
        problems.append(f"rows_written {log.rows_written} != ticks {ticks}")
    if valid == 0:
        problems.append("the IMU never produced a valid reading")
    if calib and thetas == 0:
        problems.append("tilt was never computed")
    if (a.arm or real) and armed_tick is None and aborted is None:
        problems.append(f"never armed: {arm_problems or 'IMU not ready or Enter not typed'}")
    if armed_tick is not None and drive.writes == 0:
        problems.append("armed but no command was written")
    if a.pause_at is not None and pauses != 1:
        problems.append("the pause did not happen")
    expected_faults = {"fall"} | ({"abort"} if aborted else set())
    if a.inject_i2c_at is None:
        if (monitor.faulted and not imu_after_stop) or (
                core.state == FAULT and core.fault not in expected_faults):
            problems.append(f"unexpected fault: imu={monitor.counts} core={core.fault!r}")
    else:
        if dev.injected != 1 or monitor.counts["i2c"] != 1:
            problems.append(f"injected={dev.injected}, i2c_err={monitor.counts['i2c']}, expected 1 and 1")
        if not monitor.faulted:
            problems.append("the injected failure did not latch an IMU fault")
        if a.arm and (core.state, core.fault, fault_tick) != (FAULT, "i2c", inject_tick):
            problems.append(f"expected an i2c FAULT at tick {inject_tick}, "
                            f"got {core.state} {core.fault!r} at {fault_tick}")
    if real and core.state == FAULT and stop_tick is None:
        problems.append("FAULT without estop")
    if (free_ticks is not None and armed_tick is not None and aborted is None
            and not core.fault and free_end_tick is None):
        problems.append(f"--free-s {a.free_s:g} did not end the run")
    if guide is not None and aborted is None and armed_tick is not None:
        if not guide.started:
            problems.append("tilt plan never started (no second Enter)")
        elif not guide.done:
            problems.append(f"tilt plan not completed: {guide.summary()['steps_completed']} of "
                            f"{len(guide.plan)} steps held")
        elif core.fault != "fall":
            problems.append("tilt plan completed but no fall cut-off happened")
    if probe_h is not None and stop_tick is not None:
        if probe_hi_armed == 0:
            problems.append(f"probe GPIO{a.probe_pin} never saw HIGH while armed (no positive control)")
        if probe_n_after == 0:
            problems.append("no probe samples after the stop")
        if probe_hi_after:
            problems.append(f"probe GPIO{a.probe_pin} HIGH in {probe_hi_after} tick(s) after the stop")
    if problems:
        for msg in problems:
            print(f"FAIL  {msg}")
        return 1
    if imu_after_stop:
        print(f"note  IMU fault {monitor.counts} first latched at tick {imu_fault_tick}, "
              f"after the stop at tick {stop_tick} (not a failure)")
    if core.fault == "fall":
        print(f"note  fall cut-off at tick {fault_tick} (|theta| > {FALL_ANGLE_DEG} deg)")
    if core.state == ARMED:
        print(f"note  {'LgpioDrive' if real else 'NullDrive'} was armed until the end of the run")
    print(f"done  {a.out}.csv  (now run: python3 tools/check_log.py {a.out}.csv --rate {a.rate:g})")
    if real:
        print("      measure the battery at MDD3A VB+/VB- now and report it with the run")
    return 1 if aborted else 0


# ---------------------------------------------------------------- lgpio start
def git_state():
    def g(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"sha": g("rev-parse", "--short", "HEAD"), "dirty": bool(g("status", "--porcelain"))}


def ensure_supervised(a, argv, execvp=os.execvp) -> None:
    """--drive lgpio: re-execute under the stop supervisor unless already under it."""
    if os.environ.get(HEARTBEAT_ENV) is not None:
        return
    cmd = [sys.executable, "-m", "src.control.supervisor", "--report", a.out + "-sup.json",
           "--", sys.executable, "-m", "src.control.pi_loop", *argv]
    print("not under the supervisor: starting it now")
    os.chdir(ROOT)
    execvp(cmd[0], cmd)


def start_conditions(a, read=input):
    """Asked before any pin is claimed. Returns the start info or None."""
    print("Start conditions (AGENTS.md 4-8). Answer y only if you checked it now.")
    print(f"  setup: {a.setup}")
    print(f"  kp {a.kp}  ki {a.ki}  kd {a.kd}  theta_ref {a.theta_ref:+.2f} deg  max_duty {a.max_duty}")
    print(f"  kv {a.kv}  tau_m {a.tau_m} s  i_max {a.i_max if a.i_max is not None else a.max_duty}")
    if release_targets(a):
        print(f"  release start: hold theta - theta_ref at {release_targets(a)} +- {a.release_tol:g} deg, "
              f"still (|gyro| <= {RELEASE_GYRO_MAX_DPS:g} dps), Enter, then let go")
    stamp = lambda: time.strftime("%Y-%m-%d %H:%M:%S %Z")  # noqa: E731
    answers = []
    qs = list(CONFIRM) + [f"the robot is held as stated: {a.setup}",
                          f"the motor switch is {a.switch.upper()}"]
    for q in qs:
        ans = read(f"  {q}? [y/N] ").strip().lower()
        answers.append({"q": q, "a": ans, "time": stamp()})
        if ans != "y":
            print("Not confirmed: nothing was started.")
            return None
    v = read("  battery voltage now at MDD3A VB+/VB- [V] (- if not measured): ").strip()
    answers.append({"q": "vbat_before", "a": v, "time": stamp()})
    vbat = None
    if v != "-":
        try:
            vbat = float(v)
        except ValueError:
            print(f"Not a number: {v!r}. Nothing was started.")
            return None
    if a.switch == "on" and (vbat is None or vbat < VBAT_MIN):
        print(f"Switch ON needs a battery reading of at least {VBAT_MIN} V. Nothing was started.")
        return None
    return {"confirm": answers, "vbat_before": vbat, "git": git_state()}


def start_info(a, read=input):
    """--demo skips the questions and the battery entry; otherwise start_conditions()."""
    if not a.demo:
        return start_conditions(a, read)
    print("DEMO  start-condition questions and battery entry skipped (--demo): check them yourself.")
    print(f"  kp {a.kp}  ki {a.ki}  kd {a.kd}  theta_ref {a.theta_ref:+.2f} deg  max_duty {a.max_duty}"
          f"  kv {a.kv}  free_s {a.free_s}")
    return {"confirm": "skipped (demo)", "vbat_before": None, "git": git_state()}


class LineReader(threading.Thread):
    """Puts every typed line into a queue. Daemon: never blocks exit."""

    def __init__(self, q, stream=sys.stdin):
        super().__init__(name="stdin", daemon=True)
        self.q = q
        self.stream = stream

    def run(self):
        for line in self.stream:
            self.q.put(line.strip())


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    a = build_parser().parse_args(argv)
    if a.drive == "null":
        with open_imu(a.imu) as (dev, info):
            return run(a, dev, info)
    bad = check_args(a)
    if bad or os.path.exists(a.out + ".csv") or os.path.exists(a.out + "-sup.json"):
        for m in bad or [f"{a.out} already exists; runs are never overwritten"]:
            print(f"FAIL  {m}")
        return 1
    ensure_supervised(a, argv)
    exit_on_sigterm()
    info = start_info(a)
    if info is None:
        return 1
    import lgpio
    lines = queue.Queue()
    LineReader(lines).start()
    with open_imu(a.imu) as (dev, info):
        return run(a, dev, info, lg=lgpio, lines=lines,
                   start_info=info)


if __name__ == "__main__":
    sys.exit(main())
