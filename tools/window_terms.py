#!/usr/bin/env python3
"""Control terms of one release trial in fixed windows after arm (B31 Kd analysis).

Per window (--win s, from the arm tick of trial K, ARMED rows only): mean e = theta -
theta_ref, mean gyro, max |gyro|, kp*e, mean u_i, mean u_l and kd*gyro for an assumed
--kd (the run itself may have Kd 0: this only sizes what a D term would have added).

Usage: python3 tools/window_terms.py <run>.csv --trial K [--win 0.25] [--kd 0.0025]
"""
import argparse
import csv
import json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--trial", type=int, default=0, help="1-based; 0 = last trial")
    ap.add_argument("--win", type=float, default=0.25)
    ap.add_argument("--kd", type=float, default=0.0025)
    ap.add_argument("--rate", type=float, default=200.0)
    a = ap.parse_args()
    m = json.load(open(a.csv[:-4] + "-meta.json"))
    ctrl = m["applied"]["controller"]
    ref, kp = ctrl["theta_ref"], ctrl["kp"]
    tl = m["summary"]["trials"]
    t = tl[a.trial - 1] if a.trial else tl[-1]
    arm, end = t["arm_tick"], t.get("end_tick")
    rows = [r for r in csv.DictReader(open(a.csv)) if r["theta_deg"] and r["state"] == "ARMED"
            and int(r["tick"]) >= arm and (end is None or int(r["tick"]) < end)]
    n = int(round(a.win * a.rate))
    print(f"{a.csv} trial {a.trial or len(tl)} end {t.get('end')} rows {len(rows)} kp {kp} kd(assumed) {a.kd}")
    print("t_s\te\tgyro\tgyro_absmax\tkp_e\tu_i\tu\tkd_gyro")
    for k in range(0, len(rows), n):
        b = rows[k:k + n]
        e = sum(float(r["theta_deg"]) - ref for r in b) / len(b)
        g = sum(float(r["gyro_dps"]) for r in b) / len(b)
        gm = max(abs(float(r["gyro_dps"])) for r in b)
        ui = sum(float(r["u_i"]) for r in b) / len(b)
        u = sum(float(r["u_l"]) for r in b) / len(b)
        print(f"{k / a.rate:.2f}\t{e:+.2f}\t{g:+.1f}\t{gm:.1f}\t{kp * e:+.3f}\t{ui:+.3f}\t{u:+.3f}\t{a.kd * g:+.4f}")


if __name__ == "__main__":
    main()
