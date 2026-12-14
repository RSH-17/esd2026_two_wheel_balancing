#!/usr/bin/env python3
"""Release trials against the start voltage (meta applied.vbat, entered at run start).

For every run under logs/runs/ with release trials (meta summary.trials) on the
LgpioDrive, one row per trial: run, vbat, max_duty, theta_ref, kd, kv, target,
e0, valid_start, fell, settle_s_band2, fix_mean 5-10 s, B19 pass. Then, per
voltage bin (--bins) and per |target| group, trials / falls / B19 passes.

Runs marked invalid in the experiment records are NOT excluded automatically:
pass them with --skip run1,run2 (names without .csv).

Usage: python3 tools/vbat_outcome.py [--root logs/runs] [--max-duty 0.6]
       [--bins 11.5,11.65,11.8,12.5] [--skip b23-f,b26-x,...]
"""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from release_recovery import analyse_trials  # noqa: E402


def rows(root, max_duty, skip):
    out = []
    for meta_p in sorted(glob.glob(os.path.join(root, "*", "*-meta.json"))):
        csv_p = meta_p[:-len("-meta.json")] + ".csv"
        name = os.path.basename(csv_p)[:-4]
        if name in skip or not os.path.exists(csv_p):
            continue
        m = json.load(open(meta_p))
        ap = m.get("applied") or {}
        c = ap.get("controller")
        if not isinstance(c, dict) or ap.get("drive") != "LgpioDrive" or not (m.get("summary") or {}).get("trials"):
            continue
        if max_duty is not None and abs(c.get("max_duty", -1) - max_duty) > 1e-9:
            continue
        for r in analyse_trials(csv_p):
            if "error" in r:
                continue
            fix, st = r.get("fix_mean_deg_5_10s"), r.get("settle_s_band2")
            out.append(dict(run=name, vbat=ap.get("vbat"), max_duty=c.get("max_duty"),
                            theta_ref=c.get("theta_ref"), kd=c.get("kd"), kv=c.get("kv"),
                            target=r["target_deg"], e0=r["e0_deg"], ok=r["valid_start"],
                            fell=r["fell"], settle=st, fix=fix,
                            passed=(not r["fell"] and st is not None and st <= 1.5
                                    and fix is not None and abs(fix) <= 0.5)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="logs/runs")
    ap.add_argument("--max-duty", type=float, default=None)
    ap.add_argument("--bins", default="11.5,11.65,11.8,12.5")
    ap.add_argument("--skip", default="")
    a = ap.parse_args()
    skip = set(x for x in a.skip.split(",") if x)
    tr = rows(a.root, a.max_duty, skip)
    cols = ["run", "vbat", "max_duty", "theta_ref", "kd", "kv", "target", "e0", "ok", "fell",
            "settle", "fix", "passed"]
    print("\t".join(cols))
    for t in tr:
        print("\t".join(str(t[c]) for c in cols))
    edges = [float(x) for x in a.bins.split(",")]
    print("\n# by start voltage bin and |target| (valid starts only)")
    print("bin\t|target|\ttrials\tfell\tpassed\truns")
    for lo, hi in zip(edges, edges[1:]):
        sel = [t for t in tr if t["ok"] and t["vbat"] is not None and lo <= t["vbat"] < hi]
        for g in sorted({abs(t["target"]) for t in sel if t["target"] is not None}):
            s = [t for t in sel if t["target"] is not None and abs(t["target"]) == g]
            runs = sorted({t["run"] for t in s})
            print(f"[{lo},{hi})\t{g:g}\t{len(s)}\t{sum(t['fell'] for t in s)}\t"
                  f"{sum(t['passed'] for t in s)}\t{','.join(runs)}")


if __name__ == "__main__":
    main()
