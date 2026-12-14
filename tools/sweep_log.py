"""Log the tilt for a hand sweep between the forward and backward tipping points (B28).

IMU only, no motor pins are touched. Same path as the balance loop and tilt_watch:
ImuMonitor health checks, imu_calib conversion (AGENTS.md 5-5) and the complementary
filter with the calibrated tau; an invalid reading resets the filter and is logged
with empty angles (imu_valid 0), never an old value.

Phases: 'stand' from the start until Enter (robot stood on the floor), then 'sweep'
for exactly --sweep-s seconds (fixed trial length, AGENTS.md 4-9), then it stops.
All rows are kept in memory and written after the run (no disk I/O in the loop).

  python3 -m tools.sweep_log --out logs/runs/<dir>/<name> [--sweep-s 50]
writes <name>.csv and <name>-meta.json. Ctrl-C aborts (the run is marked aborted).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime

from smbus2 import SMBus

from src.control.complementary import ComplementaryFilter
from src.sensing import imu_monitor as im
from src.sensing.imu_calib import DEFAULT_PATH, accel_theta_deg, gyro_theta_rate_dps, load_calib
from src.sensing.mpu6050_raw import I2C_BUS

FIELDS = ["t", "tick", "dt_ms", "phase", "imu_valid", "theta_deg", "theta_acc_deg", "gyro_dps",
          "ax", "az", "gy", "event"]


def now_str() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def git_state() -> dict:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                             text=True, check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], capture_output=True,
                                    text=True, check=True).stdout.strip())
        return {"sha": sha, "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        return {"sha": None, "dirty": None}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", required=True, help="path without extension")
    p.add_argument("--sweep-s", type=float, default=50.0, help="sweep length after Enter [s]")
    p.add_argument("--rate", type=float, default=200.0, help="IMU read rate [Hz]")
    p.add_argument("--show", type=float, default=10.0, help="screen updates per second")
    p.add_argument("--calib", default=DEFAULT_PATH)
    a = p.parse_args()
    if os.path.exists(a.out + ".csv"):
        print(f"refusing to overwrite {a.out}.csv", file=sys.stderr)
        return 2
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)

    calib = load_calib(a.calib)
    filt = ComplementaryFilter(calib.tau_s)
    period, show_every = 1.0 / a.rate, max(1, round(a.rate / a.show))
    meta = {"started": now_str(), "argv": sys.argv, "git": git_state(), "calib_path": a.calib,
            "calib": vars(calib) if hasattr(calib, "__dict__") else str(calib),
            "rate_hz": a.rate, "sweep_s": a.sweep_s, "motor_pins": "not touched"}
    enter = threading.Event()

    def wait_enter():
        try:
            sys.stdin.readline()
        finally:
            enter.set()

    print(f"calib {a.calib}  theta0 {calib.theta0_deg:+.2f} deg  tau {calib.tau_s:g} s  (+ = forward)")
    print(f"stand the robot on the floor, then press Enter: the sweep runs {a.sweep_s:g} s and stops")
    threading.Thread(target=wait_enter, daemon=True).start()

    rows, phase, sweep_t0, aborted = [], "stand", None, False
    with SMBus(I2C_BUS) as bus:
        mon = im.ImuMonitor(im.Mpu6050Device(bus))
        t_start = time.monotonic()
        mon.start(t_start)
        t_prev, t_last, tick, t_next = None, None, 0, t_start
        try:
            while True:
                now = time.monotonic()
                event = ""
                if phase == "stand" and enter.is_set():
                    phase, sweep_t0, event = "sweep", now, "sweep_start"
                    meta["sweep_start"] = now_str()
                    print("\nsweep started")
                if phase == "sweep" and now - sweep_t0 >= a.sweep_s:
                    break
                r = mon.update(now)
                row = {"t": f"{now - t_start:.6f}", "tick": tick,
                       "dt_ms": "" if t_last is None else f"{(now - t_last) * 1e3:.3f}",
                       "phase": phase, "imu_valid": int(r.valid), "theta_deg": "",
                       "theta_acc_deg": "", "gyro_dps": "", "ax": "", "az": "", "gy": "",
                       "event": event}
                t_last = now
                if r.valid:
                    theta_acc = accel_theta_deg(r.raw.ax, r.raw.az, calib)
                    rate = gyro_theta_rate_dps(r.raw.gy, calib)
                    theta = filt.update(theta_acc, rate, 0.0 if t_prev is None else now - t_prev)
                    t_prev = now
                    row.update(theta_deg=f"{theta:.4f}", theta_acc_deg=f"{theta_acc:.4f}",
                               gyro_dps=f"{rate:.3f}", ax=r.raw.ax, az=r.raw.az, gy=r.raw.gy)
                    line = f"[{phase}] theta {theta:+7.2f}  acc {theta_acc:+7.2f}  gyro {rate:+8.1f} dps"
                else:
                    filt.reset()
                    t_prev = None
                    state = "settling" if not mon.faulted else f"FAULT {r.fault or 'latched'}"
                    line = f"[{phase}] no valid reading ({state})  faults {mon.counts}"
                    if mon.faulted:
                        mon.start(time.monotonic())
                rows.append(row)
                if tick % show_every == 0:
                    left = "" if sweep_t0 is None else f"  {a.sweep_s - (now - sweep_t0):4.1f} s left"
                    print("\r" + line + left + "    ", end="", flush=True)
                tick += 1
                t_next += period
                time.sleep(max(0.0, t_next - time.monotonic()))
        except KeyboardInterrupt:
            aborted = True
        meta["imu_fault_counts"] = dict(mon.counts) if hasattr(mon.counts, "items") else str(mon.counts)
    meta.update(ended=now_str(), aborted=aborted, rows=len(rows),
                sweep_rows=sum(1 for r in rows if r["phase"] == "sweep"),
                invalid_rows=sum(1 for r in rows if not r["imu_valid"]),
                sweep_invalid_rows=sum(1 for r in rows if r["phase"] == "sweep" and not r["imu_valid"]))
    with open(a.out + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    with open(a.out + "-meta.json", "w") as f:
        json.dump(meta, f, indent=1, default=str)
    print(f"\n{'ABORTED' if aborted else 'done'}  rows {len(rows)}  sweep rows {meta['sweep_rows']}"
          f"  invalid {meta['invalid_rows']} (in sweep {meta['sweep_invalid_rows']})  faults {meta['imu_fault_counts']}  -> {a.out}.csv")
    return 1 if aborted else 0


if __name__ == "__main__":
    raise SystemExit(main())
