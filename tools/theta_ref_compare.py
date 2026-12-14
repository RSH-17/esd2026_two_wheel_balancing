#!/usr/bin/env python3
"""Compare release trials between conditions (B30: theta_ref), per release side.

Groups are given as LABEL=run.csv[,run.csv...]; the first group is the baseline.
Only trials with |target| == --target are used. Per trial (time 0 = arm tick):
  ok      valid start (release_recovery valid_start)
  pass    B19 rule: not fell AND settle_s_band2 <= 1.5 s AND |fix_mean 5-10 s| <= 0.5 deg
  settle  settle_s_band2 (+-2 deg held 1 s), overshoot, ui_lim_s, shift_lim_s, ui_5_10

Rules (preregistered in B30):
  R1  a group is confirmed on a side when it has >= 3 valid trials there and all pass
  R2  metric M differs between groups X and Y on a side when every valid value of X
      is strictly below every valid value of Y (non-overlap) AND the means differ by
      >= --min-diff (default 0.1 s): "X<Y" / "X>Y", else "no diff" (with the reason)

Usage: python3 tools/theta_ref_compare.py A=a.csv Z=z.csv,z1.csv N=n.csv [--target 20]
"""
import argparse
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from release_phase import trials  # noqa: E402
from release_recovery import analyse_trials  # noqa: E402
from release_windup import windup  # noqa: E402

METRICS = ("settle", "overshoot", "ui_lim_s", "shift_lim_s", "ui_5_10")
R2_METRICS = ("settle", "shift_lim_s")


def collect(paths, target):
    out = []
    for p in paths:
        rec = analyse_trials(p)
        meta, rows, tl = trials(p)
        for r, t in zip(rec, tl):
            if r.get("target_deg") is None or abs(abs(r["target_deg"]) - target) > 1e-6:
                continue
            w = windup(meta, rows, t)
            fix = r.get("fix_mean_deg_5_10s")
            settle = r.get("settle_s_band2")
            out.append(dict(
                run=os.path.basename(p)[:-4], trial=r["trial"], side="F" if r["e0_deg"] > 0 else "B",
                e0=r["e0_deg"], ok=bool(r["valid_start"]), fell=r["fell"], settle=settle,
                fix=fix, overshoot=r["overshoot_deg"], ui_lim_s=w["ui_lim_s"],
                shift_lim_s=w["shift_lim_s"], ui_5_10=w["ui_5_10"] if w["ui_5_10"] != "" else None,
                vbat=r["vbat"], theta_ref=r["theta_ref"],
                passed=(not r["fell"] and settle is not None and settle <= 1.5
                        and fix is not None and abs(fix) <= 0.5)))
    return out


def ms(v):
    v = [x for x in v if x is not None]
    if not v:
        return "-"
    return f"{st.mean(v):+.3f} +- {st.stdev(v):.3f} (n={len(v)})" if len(v) > 1 else f"{v[0]:+.3f} (n=1)"


def r2(xs, ys, min_diff):
    xs, ys = [x for x in xs if x is not None], [y for y in ys if y is not None]
    if not xs or not ys:
        return "n/a"
    d = st.mean(xs) - st.mean(ys)
    if max(xs) < min(ys):
        return "X<Y" if -d >= min_diff else f"no diff (non-overlap, mean diff {d:+.3f})"
    if max(ys) < min(xs):
        return "X>Y" if d >= min_diff else f"no diff (non-overlap, mean diff {d:+.3f})"
    return "no diff (overlap)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("groups", nargs="+", help="LABEL=run.csv[,run.csv]")
    ap.add_argument("--target", type=float, default=20.0)
    ap.add_argument("--min-diff", type=float, default=0.1)
    a = ap.parse_args()
    groups = []
    for g in a.groups:
        label, paths = g.split("=", 1)
        groups.append((label, collect(paths.split(","), a.target)))

    cols = ["run", "trial", "side", "e0", "ok", "fell", "settle", "fix", "overshoot",
            "ui_lim_s", "shift_lim_s", "ui_5_10", "vbat", "theta_ref", "passed"]
    print("group\t" + "\t".join(cols))
    for label, tr in groups:
        for t in tr:
            print(label + "\t" + "\t".join(str(t[c]) for c in cols))

    print("\n# summary (valid starts only, mean +- sample sd)")
    for side in ("F", "B"):
        for label, tr in groups:
            v = [t for t in tr if t["side"] == side and t["ok"]]
            npass = sum(t["passed"] for t in v)
            r1 = "confirmed" if len(v) >= 3 and npass == len(v) else "not confirmed"
            print(f"{side} {label}: pass {npass}/{len(v)} R1={r1} | "
                  + " | ".join(f"{m} {ms([t[m] for t in v])}" for m in METRICS))

    print("\n# R2 non-overlap vs baseline " + groups[0][0])
    base_label, base = groups[0]
    for side in ("F", "B"):
        for label, tr in groups[1:]:
            x = [t for t in tr if t["side"] == side and t["ok"]]
            y = [t for t in base if t["side"] == side and t["ok"]]
            print(f"{side} X={label} Y={base_label}: "
                  + " | ".join(f"{m} {r2([t[m] for t in x], [t[m] for t in y], a.min_diff)}" for m in R2_METRICS))


if __name__ == "__main__":
    main()
