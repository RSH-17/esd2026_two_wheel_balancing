#!/usr/bin/env python3
"""Recovery from a release start (pi_loop --release-deg): held tilted, armed, let go.

e = theta - theta_ref (theta_ref from the -meta.json). Time 0 = the arm tick.
  e0_deg, gyro0_dps   e and gyro at arm (the arm event in the meta)
  valid_start         |e0 - release deg| <= tol and |gyro0| <= gyro_max, from
                      the meta's applied.release (None when the run had none)
  fell                the run ended in a fault (fall / gyro_sat)
  peak_same_deg       largest e on the side of e0 after arm (how far it went on)
  overshoot_deg       largest e on the other side (signed)
  settle_s_bandX      time from arm until |e| <= X and stays there for --hold s
                      (X = --band and 0.5; None if never before the stop / end)
  ss_mean/ss_sd       e over the last --tail s before the stop / end
  fix_mean/fix_sd     e over a fixed window --fix A,B s after arm (B13: 5,10, so
                      the catching hand at the trial end is outside it); None if
                      the window is not fully inside the trial
  sat_frac            share of armed ticks with |u| at max_duty

Release ladder (--release-steps): one block per trial, window = its arm tick
to its end tick (Enter, fault, q or the run end); `trial`, `target_deg` and
`end` are added, and `fell` is true only for the trial that ended in a fall.

Usage: python3 tools/release_recovery.py <run>.csv [...] [--band 2] [--hold 1] [--tail 5]
"""
import argparse
import csv
import json
import statistics as st


def settle_time(win, start_tick, band, need, rate):
    for i, (tk, e) in enumerate(win):
        if abs(e) <= band and len(win) - i >= need and all(abs(v) <= band for _, v in win[i:i + need]):
            return round((tk - start_tick) / rate, 3)
    return None


def load(path):
    with open(path[:-4] + "-meta.json") as f:
        meta = json.load(f)
    with open(path) as f:
        rows = [r for r in csv.DictReader(f) if r["theta_deg"]]
    return meta, rows


def analyse(path, band=2.0, hold=1.0, tail=5.0, rate=200.0, fix=(5.0, 10.0)):
    """Single release start (the first arm to the stop / end)."""
    meta, rows = load(path)
    s = meta["summary"]
    armed = s.get("armed_tick")
    if armed is None:
        return {"run": path, "error": "never armed"}
    arm = next((e for e in s.get("events", []) if e.get("event") == "arm"), {})
    stop = s.get("stop_tick")
    end = stop if stop is not None else int(rows[-1]["tick"]) + 1
    rel = meta["applied"].get("release")
    deg = rel.get("deg") if rel else None
    return window(path, meta, rows, armed, end, arm.get("e"), arm.get("gyro_dps"), deg,
                  s.get("final_fault") in ("fall", "gyro_sat"), band, hold, tail, rate, fix)


def analyse_trials(path, band=2.0, hold=1.0, tail=5.0, rate=200.0, fix=(5.0, 10.0)):
    """One result per trial of a release ladder ([] if the run has no trials)."""
    meta, rows = load(path)
    s = meta["summary"]
    out = []
    last = int(rows[-1]["tick"]) + 1 if rows else 0
    for i, t in enumerate(s.get("trials") or []):
        end = t["end_tick"] if t.get("end_tick") is not None else (s.get("stop_tick") or last)
        fell = str(t.get("end", "")).startswith("fault") and s.get("final_fault") in ("fall", "gyro_sat")
        r = window(path, meta, rows, t["arm_tick"], end, t.get("e0"), t.get("gyro0_dps"),
                   t.get("target"), fell, band, hold, tail, rate, fix)
        out.append({"trial": i + 1, "target_deg": t.get("target"), "end": t.get("end"), **r})
    return out


def window(path, meta, rows, armed, end, e0, g0, deg, fell, band, hold, tail, rate, fix=(5.0, 10.0)):
    s = meta["summary"]
    ctrl = meta["applied"]["controller"]
    ref = ctrl.get("theta_ref", 0.0) if isinstance(ctrl, dict) else 0.0
    max_duty = ctrl.get("max_duty") if isinstance(ctrl, dict) else None
    win = [(int(r["tick"]), float(r["theta_deg"]) - ref) for r in rows if armed <= int(r["tick"]) < end]
    if not win:
        return {"run": path, "error": "empty window"}
    us = [abs(float(r["u_l"])) for r in rows if armed <= int(r["tick"]) < end and r["u_l"]]
    e0 = win[0][1] if e0 is None else e0
    rel = meta["applied"].get("release")
    valid = None
    if rel and deg is not None:
        valid = (abs(e0 - deg) <= rel["tol"] and g0 is not None
                 and abs(g0) <= rel["gyro_max_dps"])
    sgn = 1 if e0 >= 0 else -1
    need = int(round(hold * rate))
    tail_e = [e for tk, e in win if tk >= end - tail * rate]
    fa, fb = armed + int(round(fix[0] * rate)), armed + int(round(fix[1] * rate))
    fix_e = [e for tk, e in win if fa <= tk < fb] if fb <= end else []
    return {
        "run": path, "theta_ref": ref,
        "e0_deg": round(e0, 2), "gyro0_dps": None if g0 is None else round(g0, 1),
        "release": rel, "valid_start": valid,
        "fell": fell,
        "final_fault": s.get("final_fault"),
        "armed_to_end_s": round((end - armed) / rate, 2),
        "peak_same_deg": round(sgn * max(sgn * e for _, e in win), 2),
        "overshoot_deg": round(sgn * min(sgn * e for _, e in win), 2),
        f"settle_s_band{band:g}": settle_time(win, armed, band, need, rate),
        "settle_s_band0.5": settle_time(win, armed, 0.5, need, rate),
        "ss_mean_deg": round(st.mean(tail_e), 3) if tail_e else None,
        "ss_sd_deg": round(st.pstdev(tail_e), 3) if tail_e else None,
        f"fix_mean_deg_{fix[0]:g}_{fix[1]:g}s": round(st.mean(fix_e), 3) if fix_e else None,
        f"fix_sd_deg_{fix[0]:g}_{fix[1]:g}s": round(st.pstdev(fix_e), 3) if fix_e else None,
        "sat_frac": round(sum(u >= max_duty - 1e-9 for u in us) / len(us), 3) if us and max_duty else None,
        "vbat": meta["applied"].get("vbat"),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("csv", nargs="+")
    p.add_argument("--band", type=float, default=2.0)
    p.add_argument("--hold", type=float, default=1.0)
    p.add_argument("--tail", type=float, default=5.0)
    p.add_argument("--fix", default="5,10", help="fixed window A,B [s after arm]")
    a = p.parse_args()
    fix = tuple(float(x) for x in a.fix.split(","))
    for path in a.csv:
        results = (analyse_trials(path, a.band, a.hold, a.tail, fix=fix)
                   or [analyse(path, a.band, a.hold, a.tail, fix=fix)])
        for res in results:
            for k, v in res.items():
                print(f"{k:18s} {v}")
            print()
