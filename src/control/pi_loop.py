"""Stage-1 Pi-only control loop: IMU -> tilt -> NullDrive at 200 Hz, ROS off.

No GPIO is used and the command is always 0 (there is no control law yet).
Disk writes happen in the log thread reused from loop_bench.

Outputs: <out>.csv (one row per tick) and <out>-meta.json (applied settings).
Without a measured calibration file the loop still logs raw data, but the
tilt columns stay empty and --arm is refused.

Positive controls (AGENTS.md 4-4, 5-4):
  --pause-at S --pause-ms MS  stop the loop once -> check_log must say VOID
  --inject-i2c-at S           one failed read -> i2c_err +1, and FAULT if armed
  Log row deletion is checked afterwards on a copy of the CSV.

Exit status 1 if the run did not do what it claims (no ticks, lost rows, IMU
never ready, arming refused, unexpected or undetected fault).

Example:
  python3 -m src.control.pi_loop --duration 60 --out logs/runs/<experiment>/run1
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time

from hw.limits import FALL_ANGLE_DEG, MOTOR_MAX_DUTY
from src.control.balance_core import ARMED, FAULT, BalanceCore
from src.control.drive import NullDrive
from src.control.loop_bench import LogThread, i2c_clock_hz, pct, read_text
from src.sensing import imu_monitor as im
from src.sensing.imu_calib import DEFAULT_PATH, CalibError, load_calib

ROW_FIELDS = [
    "t", "tick", "dt_ms", "work_us",
    # AGENTS.md 8-B minimum fields; wheel_* and vbat have no sensor yet
    "theta_deg", "gyro_dps", "wheel_l", "wheel_r", "u_l", "u_r", "vbat", "i2c_err",
    "theta_acc_deg", "ax", "ay", "az", "temp", "gx", "gy", "gz",
    "imu_valid", "imu_fault", "state", "fault", "step_us", "paused", "q_depth",
]


class InjectI2cError:
    """Wraps a device so that one read fails on request."""

    def __init__(self, dev):
        self.dev = dev
        self.fail_next = False
        self.injected = 0

    def configure(self):
        return self.dev.configure()

    def read_power(self):
        return self.dev.read_power()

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
    p.add_argument("--arm", action="store_true", help="arm NullDrive once the IMU has settled")
    p.add_argument("--pause-at", type=float, default=None, help="seconds")
    p.add_argument("--pause-ms", type=float, default=100.0)
    p.add_argument("--inject-i2c-at", type=float, default=None, help="seconds")
    return p


def run(a, device, applied_extra=None) -> int:
    if os.path.exists(a.out + ".csv") or os.path.exists(a.out + "-meta.json"):
        print(f"FAIL  {a.out} already exists; runs are never overwritten")
        return 1
    calib, calib_note = None, ""
    try:
        calib = load_calib(a.calib)
    except CalibError as e:
        calib_note = str(e)
        print(f"NOTE  no usable calibration, tilt not computed: {calib_note}")
        if a.arm:
            print("FAIL  --arm needs a measured calibration file")
            return 1

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    started = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    dev = InjectI2cError(device)
    monitor = im.ImuMonitor(dev)
    drive = NullDrive()
    core = BalanceCore(monitor, calib, drive)
    core.prepare(time.monotonic())

    n_ticks = int(round(a.duration * a.rate))
    period_ns = int(1e9 / a.rate)
    inject_tick = None if a.inject_i2c_at is None else int(a.inject_i2c_at * a.rate)
    pause_tick = None if a.pause_at is None else int(a.pause_at * a.rate)
    dts, works, steps = [], [], []
    ticks = overruns = valid = thetas = pauses = 0
    first_ready = armed_tick = fault_tick = None
    arm_problems: list[str] = []

    log = LogThread(a.out + ".csv", ROW_FIELDS)
    log.start()
    try:
        t0 = t_next = time.monotonic_ns()
        t_prev = None
        for tick in range(n_ticks):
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

            s = core.step(t_start / 1e9)
            step_us = (time.monotonic_ns() - t_start) / 1e3
            if first_ready is None and monitor.ready:
                first_ready = tick
            if a.arm and armed_tick is None and monitor.ready:
                arm_problems = core.arm()  # tried on ready ticks until it succeeds once, never again
                if not arm_problems:
                    armed_tick = tick
            if fault_tick is None and s.state == FAULT:
                fault_tick = tick

            raw = s.reading.raw
            valid += int(s.reading.valid)
            thetas += int(s.theta_deg is not None)
            raw_cells = [""] * 7 if raw is None else [raw.ax, raw.ay, raw.az, raw.temp, raw.gx, raw.gy, raw.gz]
            work_us = (time.monotonic_ns() - t_start) / 1e3
            log.q.put([
                f"{(t_start - t0) / 1e9:.6f}", tick, cell(dt_ms), f"{work_us:.1f}",
                cell(s.theta_deg), cell(s.gyro_dps), "", "", s.u[0], s.u[1], "", monitor.counts["i2c"],
                cell(s.theta_acc_deg), *raw_cells,
                int(s.reading.valid), s.reading.fault, s.state, s.fault, f"{step_us:.1f}",
                paused, log.q.qsize(),
            ])
            if dt_ms is not None:
                dts.append(dt_ms)
            works.append(work_us)
            steps.append(step_us)
            ticks += 1

            t_next += period_ns
            slack = t_next - time.monotonic_ns()
            if slack > 0:
                time.sleep(slack / 1e9)
            else:
                overruns += 1
    finally:
        drive.stop()
        log.stop()

    def dist(xs):
        return {"mean": statistics.mean(xs), "sd": statistics.pstdev(xs),
                "p99": pct(xs, 0.99), "max": max(xs)} if xs else None

    summary = {
        "ticks": ticks, "rows_written": log.rows_written, "overruns": overruns,
        "dt_ms": dist(dts), "work_us": dist(works), "step_us": dist(steps),
        "valid_ticks": valid, "theta_ticks": thetas, "first_ready_tick": first_ready,
        "imu_fault_counts": monitor.counts, "injected_i2c": dev.injected, "pauses": pauses,
        "armed_tick": armed_tick, "fault_tick": fault_tick, "arm_problems": arm_problems,
        "final_state": core.state, "final_fault": core.fault,
        "drive_writes": drive.writes, "drive_clipped": drive.clipped,
    }
    meta = {
        "started": started, "args": vars(a), "argv": sys.argv,
        "applied": {
            "rate_hz": a.rate, "drive": "NullDrive", "controller": "zero",
            "motor_max_duty": MOTOR_MAX_DUTY, "fall_angle_deg": FALL_ANGLE_DEG,
            "imu_registers_readback": monitor.applied, "i2c_clock_hz": i2c_clock_hz(1),
            "calib": vars(calib) if calib else None, "calib_note": calib_note,
            "settle": {"min_s": im.SETTLE_MIN_S, "window": im.SETTLE_WINDOW,
                       "gyro_pp_lsb": im.SETTLE_GYRO_PP},
            "frozen_run": im.FROZEN_RUN, "reg_check_every": im.REG_CHECK_EVERY,
            "python": platform.python_version(), "kernel": platform.release(),
            "cpu_governor": read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"),
            "vbat": None,  # no motor battery connected in stage 1
            **(applied_extra or {}),
        },
        "summary": summary,
    }
    with open(a.out + "-meta.json", "w") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(json.dumps(summary, indent=2))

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
    if a.arm and armed_tick is None:
        problems.append(f"never armed: {arm_problems or 'IMU not ready'}")
    if armed_tick is not None and drive.writes == 0:
        problems.append("armed but no command was written")
    if a.pause_at is not None and pauses != 1:
        problems.append("the pause did not happen")
    if a.inject_i2c_at is None:
        if monitor.faulted or core.state == FAULT:
            problems.append(f"unexpected fault: imu={monitor.counts} core={core.fault!r}")
    else:
        if dev.injected != 1 or monitor.counts["i2c"] != 1:
            problems.append(f"injected={dev.injected}, i2c_err={monitor.counts['i2c']}, expected 1 and 1")
        if not monitor.faulted:
            problems.append("the injected failure did not latch an IMU fault")
        if a.arm and (core.state, core.fault, fault_tick) != (FAULT, "i2c", inject_tick):
            problems.append(f"expected an i2c FAULT at tick {inject_tick}, "
                            f"got {core.state} {core.fault!r} at {fault_tick}")
    if problems:
        for msg in problems:
            print(f"FAIL  {msg}")
        return 1
    if core.state == ARMED:
        print("note  NullDrive was armed until the end of the run")
    print(f"done  {a.out}.csv  (now run: python3 tools/check_log.py {a.out}.csv --rate {a.rate:g})")
    return 0


def main() -> int:
    a = build_parser().parse_args()
    from smbus2 import SMBus
    from src.sensing.mpu6050_raw import I2C_BUS
    with SMBus(I2C_BUS) as bus:
        return run(a, im.Mpu6050Device(bus), {"i2c_bus": I2C_BUS})


if __name__ == "__main__":
    sys.exit(main())
