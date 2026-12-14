#!/usr/bin/env python3
"""Balance jitter per release trial (B22, logs/experiments/2026-12-14-kd-jitter-b22.md).

For each trial in <run>-meta.json, takes the window 5-10 s after arm (ticks
arm+1000 .. arm+2000 at 200 Hz) and reports, if the whole window is ARMED and
the trial lasted past it:
  th_sd    sd of theta [deg]
  band     RMS of theta in 4-9 Hz [deg] (one-sided FFT, Parseval)
  u_zc     sign changes of u_l per second
  peak     strongest theta frequency above 0.2 Hz [Hz]
  d_corr   corr(u_l - kp * (theta - theta_ref_eff) - u_i, gyro) over the
           unclipped ticks of the window: the D term's sign check. Near +1
           with kd > 0; with kd = 0 the residual is ~0 (d_sd shows it)
The applied kp / kd / ki / kv / theta_ref / max_duty / vbat come from the meta.

--pool       also print mean +- sd over all trials of all runs given
--rule K     with --pool: draw two groups of 3 trials at random (seed 22,
             20000 draws) and print how often the B22 rule "mean(A) <= K *
             mean(B) and all A < mean(B)" is true for th_sd and band, on the
             raw values (same condition, should be rare) and with A scaled
             by 0.9 / 0.8 / 0.7 / 0.6 (positive controls)
--static F.. gyro noise of raw IMU logs with a gy column (LSB, 131 LSB/dps)
--trend      also per trial: 2.5 s windows from 4.5 s after arm to 1 s before the
             trial end (the hand catch left out), theta sd / below-4 Hz RMS
             (0.2-4 Hz) / 4-9 Hz RMS per window and their least-squares slopes
             [deg per 10 s] (B22 amendment 2-1, exploratory only)

Usage: python3 tools/jitter.py <csv>... [--trend] [--pool] [--rule 0.8] [--static <csv>...]
"""

import argparse
import csv
import json
import math
import sys

import numpy as np

RATE = 200.0
W0, W1 = 1000, 2000  # ticks after arm: 5-10 s


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v


def trial_metrics(th, u, g, ui, ref, kp, max_duty):
    x = th - th.mean()
    f = np.fft.rfftfreq(len(x), 1.0 / RATE)
    p = np.abs(np.fft.rfft(x)) ** 2 / len(x) ** 2 * 2
    band = math.sqrt(p[(f >= 4) & (f <= 9)].sum())
    zc = np.sum(np.diff(np.sign(u)) != 0) / (len(u) / RATE)
    m = f > 0.2
    peak = f[m][np.argmax(p[m])]
    free = np.abs(u) < max_duty - 1e-9
    d = (u - kp * (th - ref) - ui)[free]
    gg = g[free]
    d_sd = d.std()
    d_corr = np.corrcoef(d, gg)[0, 1] if d_sd > 1e-9 and gg.std() > 0 else math.nan
    return x.std(), band, zc, peak, d_corr, d_sd


TW, T0, TEND = 500, 900, 200  # trend: 2.5 s windows from 4.5 s, stop 1 s before the end


def band_rms(x, lo, hi):
    f = np.fft.rfftfreq(len(x), 1.0 / RATE)
    p = np.abs(np.fft.rfft(x - x.mean())) ** 2 / len(x) ** 2 * 2
    return math.sqrt(p[(f >= lo) & (f <= hi)].sum())


def trend(tk, th, st, t):
    rows = []
    for s0 in range(t["arm_tick"] + T0, t["end_tick"] - TEND - TW + 1, TW):
        s = (tk >= s0) & (tk < s0 + TW)
        x = th[s]
        if s.sum() != TW or np.isnan(x).any() or not np.all(st[s] == "ARMED"):
            continue
        rows.append(((s0 - t["arm_tick"]) / RATE, x.std(), band_rms(x, 0.2, 4.0), band_rms(x, 4.0, 9.0)))
    if len(rows) < 3:
        print("    trend: fewer than 3 windows")
        return
    r = np.array(rows)
    print("    trend t[s]: " + "  ".join(f"{v[0]:.1f}:{v[1]:.3f}/{v[2]:.3f}/{v[3]:.3f}" for v in r)
          + "   (sd / <4 Hz / 4-9 Hz)")
    sl = [np.polyfit(r[:, 0], r[:, j], 1)[0] * 10 for j in (1, 2, 3)]
    print(f"    trend slope per 10 s: sd {sl[0]:+.3f}  <4 Hz {sl[1]:+.3f}  4-9 Hz {sl[2]:+.3f}  "
          f"(n windows {len(r)})")


def run(csv_path, do_trend=False):
    base = csv_path[:-4] if csv_path.endswith(".csv") else csv_path
    meta = json.load(open(base + "-meta.json"))
    c = meta["applied"]["controller"]
    rows = list(csv.DictReader(open(base + ".csv")))
    tk = np.array([int(r["tick"]) for r in rows])
    col = {k: np.array([num(r.get(k)) for r in rows]) for k in ("theta_deg", "u_l", "gyro_dps", "u_i", "theta_ref_eff")}
    if np.isnan(col["theta_ref_eff"]).all():
        col["theta_ref_eff"][:] = c["theta_ref"]
    st = np.array([r["state"] for r in rows])
    head = (f"{base}  kp {c['kp']} kd {c['kd']} ki {c['ki']} kv {c.get('kv')} ref {c['theta_ref']} "
            f"md {c['max_duty']} vbat {meta['start']['vbat_before']}")
    print(head)
    out = []
    for i, t in enumerate(meta["summary"]["trials"], 1):
        s = (tk >= t["arm_tick"] + W0) & (tk < t["arm_tick"] + W1)
        vals = {k: v[s] for k, v in col.items()}
        ok = (t["end_tick"] >= t["arm_tick"] + W1 and s.sum() == W1 - W0 and np.all(st[s] == "ARMED")
              and not any(np.isnan(vals[k]).any() for k in ("theta_deg", "u_l", "gyro_dps", "u_i")))
        if not ok:
            print(f"  trial {i}: excluded (end {t['end']}, 5-10 s window not complete)")
            continue
        sd, band, zc, peak, dc, dsd = trial_metrics(vals["theta_deg"], vals["u_l"], vals["gyro_dps"],
                                                    vals["u_i"], vals["theta_ref_eff"], c["kp"], c["max_duty"])
        print(f"  trial {i}: th_sd {sd:.3f}  band {band:.3f}  u_zc {zc:5.1f}/s  peak {peak:.2f} Hz  "
              f"d_corr {dc:+.2f}  d_sd {dsd:.4f}")
        out.append((sd, band, zc))
        if do_trend:
            trend(tk, col["theta_deg"], st, t)
    return out


def rule_check(v, k, name):
    rng = np.random.default_rng(22)
    n = 20000
    rule = lambda a, b: a.mean() <= k * b.mean() and np.all(a < b.mean())
    hits = {s: 0 for s in (1.0, 0.9, 0.8, 0.7, 0.6)}
    for _ in range(n):
        p = rng.permutation(len(v))
        a, b = v[p[:3]], v[p[3:6]]
        for s in hits:
            hits[s] += rule(s * a, b)
    print(f"rule K {k} {name}: " + "  ".join(
        f"{'same' if s == 1.0 else f'x{s}'} {100 * h / n:.1f}%" for s, h in hits.items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="*")
    ap.add_argument("--pool", action="store_true")
    ap.add_argument("--rule", type=float)
    ap.add_argument("--static", nargs="*", default=[])
    ap.add_argument("--trend", action="store_true")
    a = ap.parse_args()
    allv = []
    for p in a.csv:
        allv += run(p, a.trend)
    if a.pool and allv:
        v = np.array(allv)
        names = ("th_sd", "band", "u_zc")
        print(f"pool n={len(v)}  " + "  ".join(
            f"{n} {v[:, j].mean():.3f}+-{v[:, j].std(ddof=1):.3f} ({v[:, j].min():.3f}-{v[:, j].max():.3f})"
            for j, n in enumerate(names)))
        if a.rule:
            if len(v) < 6:
                sys.exit("--rule needs at least 6 trials")
            rule_check(v[:, 0], a.rule, "th_sd")
            rule_check(v[:, 1], a.rule, "band")
    for p in a.static:
        g = np.array([num(r["gy"]) for r in csv.DictReader(open(p))]) / 131.0
        print(f"static {p}: gy sd {g.std():.3f} dps (n={len(g)})")


if __name__ == "__main__":
    main()
