"""Catch-phase features of one release trial, from the log rows after its arm event.

Prints: gyro over the 20 ticks before arm, saturation end (first tick with
u_l > -max_duty + 0.001 for a backward release, mirrored for forward), the first
zero crossing of e = theta - theta_ref (base) with gyro and v_hat there, the
largest overshoot to the opposite side, and the deepest return toward the
release side after 0.30 s (until --until). Same quantities as the 2026-12-15
02:20 awk over trial_trace.py output (B31 2-2). Read-only.

R1 (B34 primary metric): the first return depth toward the release side. From
the first zero crossing of e, the opposite-side overshoot peak is the first
maximum that e then leaves by --hyst deg; R1 is the release-side maximum of e
after that peak, up to the first point that e leaves by --hyst again (or the
end of the window, flagged "no turn"), clipped at 0 (0 = never came back past
zero). A trial whose e never crosses zero within the window is "no_cross".
e itself is used, not a gyro sign change, because gyro near 0 flips sign on
noise (b31-k4a7 0.42 s -6.6 -> 0.44 s +7.0 dps).

usage: python3 tools/catch_features.py <csv> --trial K [--until 0.5] [--r1-until 1.5] [--hyst 0.3]
"""
import argparse
import csv
import json


def f(x):
    return float(x) if x not in ("", None) else float("nan")


def r1_depth(es, ts, side, hyst):
    """es, ts: e and time from the arm row on. Returns (status, r1, t_peak, t_r1)."""
    x = [-side * e for e in es]  # opposite side positive
    i = next((k for k, v in enumerate(x) if v > 0), None)
    if i is None:
        return "no_cross", None, None, None
    best, kb = x[i], i
    for k in range(i, len(x)):
        if x[k] > best:
            best, kb = x[k], k
        elif x[k] < best - hyst:
            break
    else:
        return "no_peak", None, ts[kb], None
    y = [-v for v in x]  # release side positive
    best2, k2 = y[kb], kb
    for k in range(kb, len(y)):
        if y[k] > best2:
            best2, k2 = y[k], k
        elif y[k] < best2 - hyst:
            return "turn", max(0.0, best2), ts[kb], ts[k2]
    return "no_turn", max(0.0, best2), ts[kb], ts[k2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--trial", type=int, required=True, help="1-based arm event index")
    ap.add_argument("--until", type=float, default=0.5, help="seconds after arm")
    ap.add_argument("--r1-until", type=float, default=1.5, help="R1 window, seconds after arm")
    ap.add_argument("--hyst", type=float, default=0.3, help="deg that e must leave an extremum by")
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
    es, ts = [], []
    for r in rows[i0:]:
        t = f(r["t"]) - t0
        if t > a.r1_until or r["theta_deg"] == "":
            break
        es.append(f(r["theta_deg"]) - ref)
        ts.append(t)
    st, r1, tp, tr = r1_depth(es, ts, side, a.hyst)
    if r1 is None:
        print(f"R1 {st}  (hyst {a.hyst}, window {ts[-1]:.3f} s)")
    else:
        print(f"R1 {r1:.2f} deg  {st}  peak {tp:.3f} s  at {tr:.3f} s  (hyst {a.hyst})")


if __name__ == "__main__":
    main()
