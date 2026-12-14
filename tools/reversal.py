#!/usr/bin/env python3
"""Direction reversals of the commanded drive after each release (B21 F / B start question).

No encoders, so the actual motion is not in the log; this reads the command.
v_hat (logged, first-order lag of u, tau_m) is the commanded wheel speed. A
segment is a stretch where v_hat keeps one sign: the sign flips only when
v_hat crosses beyond -thr / +thr (hysteresis, so the 6 Hz jitter in u does
not split segments). F = v_hat > 0 (u > 0 drives the robot forward,
balance_core.PDController), B = v_hat < 0.

Per segment: start / end [s after arm], sign, peak |v_hat|, peak u in that
direction, mean u, theta - theta_ref range, reference shift (theta_ref_eff -
theta_ref) at the end, mean u_i, share of ticks with |u| at max_duty.

Per trial: the segment sequence (e.g. F>B>F) and whether an F segment came
after the first B segment (the student's question: after backing up, did the
command turn forward again?).

Usage: python3 tools/reversal.py <run>.csv [...] [--thr 0.02] [--max-s 10]
"""
import argparse
import csv
import json


def load(path):
    with open(path[:-4] + "-meta.json") as f:
        meta = json.load(f)
    with open(path) as f:
        rows = [r for r in csv.DictReader(f) if r["theta_deg"] and r["v_hat"]]
    return meta, rows


def segments(win, thr, rate, ref, max_duty):
    segs, cur, sign = [], [], 0
    for r in win:
        v = float(r["v_hat"])
        new = 1 if v > thr else -1 if v < -thr else 0
        if sign == 0 and new != 0:
            sign, cur = new, [r]
        elif sign != 0 and new == -sign:
            segs.append((sign, cur))
            sign, cur = new, [r]
        elif sign != 0:
            cur.append(r)
    if sign != 0 and cur:
        segs.append((sign, cur))
    t0 = int(win[0]["tick"])
    out = []
    for sign, rs in segs:
        u = [float(r["u_l"]) for r in rs]
        e = [float(r["theta_deg"]) - ref for r in rs]
        vh = [float(r["v_hat"]) for r in rs]
        ui = [float(r["u_i"]) for r in rs if r["u_i"]]
        shift = float(rs[-1]["theta_ref_eff"]) - ref
        out.append({
            "dir": "F" if sign > 0 else "B",
            "t0": round((int(rs[0]["tick"]) - t0) / rate, 3),
            "t1": round((int(rs[-1]["tick"]) - t0 + 1) / rate, 3),
            "vhat_peak": round(max(sign * v for v in vh), 3),
            "u_peak_dir": round(max(sign * x for x in u), 3),
            "u_mean": round(sum(u) / len(u), 3),
            "e_min": round(min(e), 2), "e_max": round(max(e), 2),
            "shift_end": round(shift, 2),
            "ui_mean": round(sum(ui) / len(ui), 3) if ui else None,
            "sat": round(sum(abs(x) >= max_duty - 1e-9 for x in u) / len(u), 2),
        })
    return out


def run(path, thr, max_s, rate=200.0):
    meta, rows = load(path)
    ctrl = meta["applied"]["controller"]
    ref, max_duty = ctrl["theta_ref"], ctrl["max_duty"]
    s = meta["summary"]
    last = int(rows[-1]["tick"]) + 1
    trials = s.get("trials") or []
    print(f"== {path}  ki={ctrl['ki']} kv={ctrl['kv']} max_duty={max_duty} "
          f"vbat={meta['applied'].get('vbat')} final_fault={s.get('final_fault')} thr={thr}")
    for i, t in enumerate(trials):
        end = t["end_tick"] if t.get("end_tick") is not None else (s.get("stop_tick") or last)
        end = min(end, t["arm_tick"] + int(max_s * rate))
        win = [r for r in rows if t["arm_tick"] <= int(r["tick"]) < end]
        segs = segments(win, thr, rate, ref, max_duty)
        seq = ">".join(g["dir"] for g in segs)
        first_b = next((k for k, g in enumerate(segs) if g["dir"] == "B"), None)
        f_after_b = first_b is not None and any(g["dir"] == "F" for g in segs[first_b + 1:])
        print(f"-- trial {i + 1} target={t.get('target')} e0={t.get('e0')} end={t.get('end')} "
              f"window={len(win) / rate:.2f}s  seq={seq or '-'}  F_after_first_B={f_after_b}")
        for g in segs:
            print("   " + "  ".join(f"{k}={v}" for k, v in g.items()))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("csv", nargs="+")
    p.add_argument("--thr", type=float, default=0.02, help="v_hat hysteresis [duty]")
    p.add_argument("--max-s", type=float, default=10.0, help="window after arm [s]")
    a = p.parse_args()
    for path in a.csv:
        run(path, a.thr, a.max_s)
