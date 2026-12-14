"""Catch-phase features of one release trial, from the log rows after its arm event.

Prints: gyro over the 20 ticks before arm, saturation end (first tick with
u_l > -max_duty + 0.001 for a backward release, mirrored for forward), the first
zero crossing of e = theta - theta_ref (base) with gyro and v_hat there, the
largest overshoot to the opposite side, and the deepest return toward the
release side after 0.30 s (until --until). Same quantities as the 2026-12-15
02:20 awk over trial_trace.py output (B31 2-2). Read-only.

usage: python3 tools/catch_features.py <csv> --trial K [--until 0.5]
"""
import argparse
import csv
import json


def f(x):
    return float(x) if x not in ("", None) else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--trial", type=int, required=True, help="1-based arm event index")
    ap.add_argument("--until", type=float, default=0.5, help="seconds after arm")
    a = ap.parse_args()
    with open(a.csv[:-4] + "-meta.json") as fh:
        c = json.load(fh)["applied"]["controller"]
    ref, lim = c["theta_ref"], c["max_duty"]
    with open(a.csv) as fh:
        rows = list(csv.DictReader(fh))
    arms = [i for i, r in enumerate(rows) if r["event"] == "arm"]
    i0 = arms[a.trial - 1]
    t0 = f(rows[i0]["t"])
    side = -1 if f(rows[i0]["theta_deg"]) - ref < 0 else 1  # release side
    pre = [f(r["gyro_dps"]) for r in rows[max(0, i0 - 20):i0]]
    print(f"trial {a.trial}  arm t={t0:.3f}  e0={f(rows[i0]['theta_deg']) - ref:.2f}"
          f"  max_duty={lim}  pre-arm gyro {min(pre):.1f} .. {max(pre):.1f} dps")
    sat = cross = None
    peak = (0.0, None)
    ret = (0.0, None)
    for r in rows[i0:]:
        t = f(r["t"]) - t0
        if t > a.until or r["theta_deg"] == "":
            break
        e, u = f(r["theta_deg"]) - ref, f(r["u_l"])
        if sat is None and side * u < lim - 0.001:
            sat = t
        if cross is None and side * e < 0:
            cross = (t, f(r["gyro_dps"]), f(r["v_hat"]))
        if cross is not None:
            if -side * e > peak[0]:
                peak = (-side * e, t, u)
            if t > 0.30 and side * e > ret[0]:
                ret = (side * e, t)
    print(f"sat_end {sat:.3f} s")
    if cross:
        print(f"e_cross0 {cross[0]:.3f} s  gyro {cross[1]:.1f} dps  v_hat {cross[2]:.3f}")
    if peak[1] is not None:
        print(f"overshoot {-side * peak[0]:+.2f} deg at {peak[1]:.3f} s  u {peak[2]:.2f}")
    if ret[1] is not None:
        print(f"return {side * ret[0]:+.2f} deg at {ret[1]:.3f} s"
              f"  swing {peak[0] + ret[0]:.2f} deg")


if __name__ == "__main__":
    main()
