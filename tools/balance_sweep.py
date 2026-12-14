#!/usr/bin/env python3
"""Balance angle from a hand sweep between the forward and backward tipping points (B28).

Takes the 'sweep' rows of a tools/sweep_log.py CSV (or, with --window A,B, the rows
of any log with t and theta_deg between A and B seconds) and finds the turning points
of theta with a zigzag of --min-swing degrees: a maximum is where theta, after rising,
falls back by at least min-swing; a minimum the other way round. The first and last
extremum are dropped (the sweep starts and ends wherever the hand is).

  theta_F  mean +- sd of the maxima   (forward tipping side)
  theta_B  mean +- sd of the minima   (backward tipping side)
  mid      (theta_F + theta_B) / 2    = the run's balance angle estimate
  width    theta_F - theta_B
  mean     time mean of theta over the rows used
The same is given for the accelerometer angle smoothed over 0.1 s, as a check.

  python3 tools/balance_sweep.py <csv> [...] [--min-swing 0.5] [--window A,B]
  python3 tools/balance_sweep.py --selftest     (positive control on a known signal)
"""
import argparse
import csv
import math
import random
import statistics as st


def zigzag(ts, xs, swing):
    """Turning points (t, x, +1 max / -1 min) with reversal >= swing."""
    out = []
    hi_i = lo_i = 0
    trend = 0
    for i, x in enumerate(xs):
        if trend >= 0:
            if x > xs[hi_i]:
                hi_i = i
            if xs[hi_i] - x >= swing:
                if trend == 1 or trend == 0:
                    out.append((ts[hi_i], xs[hi_i], +1))
                trend, lo_i = -1, i
                continue
        if trend <= 0:
            if x < xs[lo_i]:
                lo_i = i
            if x - xs[lo_i] >= swing:
                out.append((ts[lo_i], xs[lo_i], -1))
                trend, hi_i = 1, i
    return out


def smooth(xs, n):
    out, acc = [], 0.0
    q = []
    for x in xs:
        q.append(x)
        acc += x
        if len(q) > n:
            acc -= q.pop(0)
        out.append(acc / len(q))
    return out


def summary(ts, xs, swing):
    ext = zigzag(ts, xs, swing)[1:-1]
    mx = [x for _, x, k in ext if k > 0]
    mn = [x for _, x, k in ext if k < 0]
    res = dict(n_F=len(mx), n_B=len(mn), mean=st.fmean(xs) if xs else math.nan)
    if mx and mn:
        f, b = st.fmean(mx), st.fmean(mn)
        res.update(F=f, F_sd=st.stdev(mx) if len(mx) > 1 else math.nan,
                   B=b, B_sd=st.stdev(mn) if len(mn) > 1 else math.nan, mid=(f + b) / 2, width=f - b)
    return res, ext


def fmt(res):
    def g(k, d=3):
        v = res.get(k)
        return "—" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:+.{d}f}"
    return (f"theta_F {g('F')} +- {g('F_sd')} (n {res['n_F']})  theta_B {g('B')} +- {g('B_sd')} "
            f"(n {res['n_B']})  mid {g('mid')}  width {g('width')}  mean {g('mean')}")


def load(path, window):
    ts, th, acc = [], [], []
    with open(path) as f:
        for r in csv.DictReader(f):
            if not r.get("theta_deg"):
                continue
            t = float(r["t"])
            if window:
                if not (window[0] <= t <= window[1]):
                    continue
            elif r.get("phase") != "sweep":
                continue
            ts.append(t)
            th.append(float(r["theta_deg"]))
            acc.append(float(r["theta_acc_deg"]))
    return ts, th, acc


def selftest():
    """Known signal: balance -1.40, tipping points -1.40 +- 2.5, 0.2 Hz, noise sd 0.05."""
    rnd = random.Random(1)
    ts = [i / 200 for i in range(200 * 50)]
    th = [-1.40 + 2.5 * math.sin(2 * math.pi * 0.2 * t) + rnd.gauss(0, 0.05) for t in ts]
    res, ext = summary(ts, th, 0.5)
    print("selftest (expect mid -1.40; F +1.10, B -3.90 and width 5.00 read about 0.1 deg wider from the noise peaks):")
    print("  " + fmt(res))
    ok = abs(res["mid"] + 1.40) < 0.05 and abs(res["width"] - 5.0) < 0.2 and res["n_F"] >= 8 and res["n_B"] >= 8
    # asymmetric control: stretch the backward half by 1.4 (continuous), minima -4.90 -> mid must move
    th2 = [x if x >= -1.40 else -1.40 + 1.4 * (x + 1.40) for x in th]
    res2, _ = summary(ts, th2, 0.5)
    print("  control (backward half stretched x1.4, minima -4.90, expect mid about -1.90): " + fmt(res2))
    ok = ok and abs(res2["mid"] + 1.90) < 0.05
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="*")
    ap.add_argument("--min-swing", type=float, default=0.5)
    ap.add_argument("--window", help="A,B seconds (for logs without a sweep phase)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--list", action="store_true", help="print every turning point")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    window = tuple(float(x) for x in a.window.split(",")) if a.window else None
    for p in a.csv:
        ts, th, acc = load(p, window)
        print(f"== {p}  rows {len(th)}  span {ts[-1] - ts[0]:.2f} s" if ts else f"== {p}  no rows")
        if not ts:
            continue
        res, ext = summary(ts, th, a.min_swing)
        print("  filter " + fmt(res))
        res_a, _ = summary(ts, smooth(acc, 20), a.min_swing)
        print("  accel  " + fmt(res_a))
        if a.list:
            for t, x, k in ext:
                print(f"    {t:8.3f}  {'F' if k > 0 else 'B'}  {x:+.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
