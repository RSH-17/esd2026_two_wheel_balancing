#!/usr/bin/env python3
"""Summarise one balance run (pi_loop --drive lgpio) from its CSV and -meta.json.

Window = from the arm tick up to (not including) the estop tick, or to the end
of the log if there was no estop.  Prints:
  stand_s       window length [s] (arm to stop; includes the time the robot was
                still held by hand after arming)
  theta range, RMS and mean [deg] inside the window
  sat_frac      fraction of window ticks with |u| >= max_duty - 1e-6
  sign_flips    times theta - theta_ref went from >= +1 deg to <= -1 deg or back
                (1 deg hysteresis so sensor noise near 0 is not counted)
  fall          final fault, theta at the estop tick, and whether u had the
                same sign as theta - theta_ref in the last 0.2 s before the
                estop (u pushing the wheels toward the lean = correct direction)
  vbat          applied.vbat from the meta file

Usage: python3 tools/balance_summary.py logs/runs/<exp>/<run>.csv
"""
import csv
import json
import math
import sys


def summarise(csv_path: str) -> dict:
    meta = json.load(open(csv_path[:-4] + "-meta.json"))
    s = meta["summary"]
    max_duty = meta["applied"]["controller"]["max_duty"]
    ref = meta["applied"]["controller"].get("theta_ref", 0.0)  # absent in runs before 5ff3f4f
    armed, stop = s.get("armed_tick"), None
    for e in s.get("events", []):
        if e["event"].startswith("estop"):
            stop = e["tick"]
            break
    rows = list(csv.DictReader(open(csv_path)))
    if armed is None:
        return {"run": csv_path, "error": "never armed"}
    end = stop if stop is not None else int(rows[-1]["tick"]) + 1
    win = [r for r in rows if armed <= int(r["tick"]) < end and r["theta_deg"]]
    th = [float(r["theta_deg"]) for r in win]
    u = [float(r["u_l"]) for r in win]
    flips, side = 0, 0
    for x in th:
        x -= ref  # crossings of the balance angle the law holds
        now = 1 if x >= 1.0 else -1 if x <= -1.0 else 0
        if now and side and now != side:
            flips += 1
        side = now or side
    out = {
        "run": csv_path,
        "kp": meta["applied"]["controller"]["kp"],
        "kd": meta["applied"]["controller"]["kd"],
        "theta_ref": ref,
        "max_duty": max_duty,
        "setup": meta.get("args", {}).get("setup"),
        "vbat": meta["applied"].get("vbat"),
        "stand_s": round((end - armed) / 200.0, 3),
        "n_window": len(th),
        "theta_min": round(min(th), 2),
        "theta_max": round(max(th), 2),
        "theta_mean": round(sum(th) / len(th), 2),
        "theta_rms": round(math.sqrt(sum(x * x for x in th) / len(th)), 2),
        "sat_frac": round(sum(1 for x in u if abs(x) >= max_duty - 1e-6) / len(u), 3),
        "sign_flips": flips,
        "final_fault": s.get("final_fault"),
    }
    if stop is not None:
        stop_row = next(r for r in rows if int(r["tick"]) == stop)
        # empty when the stop came from an invalid IMU reading (e.g. gyro_sat)
        out["theta_at_stop"] = round(float(stop_row["theta_deg"]), 2) if stop_row["theta_deg"] else None
        out["theta_last_valid"] = round(th[-1], 2)
        out["stop_fault"] = stop_row["fault"]
        last = [(t, x) for t, x in zip(th[-40:], u[-40:])]
        out["u_with_lean_last_0.2s"] = f"{sum(1 for t, x in last if (t - ref) * x > 0)}/{len(last)}"
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for path in sys.argv[1:]:
        for k, v in summarise(path).items():
            print(f"{k:22s} {v}")
        print()
