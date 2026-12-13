#!/usr/bin/env python3
"""Recovery after one hand push in a balance run (pi_loop --drive lgpio).

e = theta - theta_ref (theta_ref from the -meta.json, 0 if absent).
Search window: from `--skip` s after the arm tick to the stop (or the end).
  peak        largest |e| in the window, its time and sign (+ = forward)
  pushed      peak >= --min-push deg (else the run had no usable push)
  fell        the run ended in a fault (fall / gyro_sat) after the peak
  settle_s    time from the peak until |e| <= --band deg and stays there for
              --hold s (None if it never does before the stop / end)
  ss_mean/ss_sd  e over the last --tail s before the stop / end (steady state)
  onset       last tick before the peak with |e| < 1 deg (the push start)
  push_deg    largest e (signed as the peak) within 0.5 s after the onset:
              the push size even when the run then fell
  first_*     the FIRST excursion instead of the largest one (b9-3: a +1.18
              deg push was followed by a -1.40 deg overshoot, which the peak
              rule took for the push): first_onset = first tick with
              |e| >= 1 deg, first_push_deg = e of largest |e| within 0.3 s
              after it, first_settle_s_bandX = time from first_onset until
              |e| <= X and stays for --hold s (X = --band and 0.5)

Usage: python3 tools/push_recovery.py <run>.csv [--band 2] [--hold 1] [--skip 3]
"""
import argparse
import csv
import json
import statistics as st


def analyse(path, band=2.0, hold=1.0, skip=3.0, min_push=3.0, tail=5.0, rate=200.0):
    meta = json.load(open(path[:-4] + "-meta.json"))
    s = meta["summary"]
    ref = meta["applied"]["controller"].get("theta_ref", 0.0) if isinstance(
        meta["applied"]["controller"], dict) else 0.0
    armed = s.get("armed_tick")
    if armed is None:
        return {"run": path, "error": "never armed"}
    stop = s.get("stop_tick")
    rows = [r for r in csv.DictReader(open(path)) if r["theta_deg"]]
    end = stop if stop is not None else int(rows[-1]["tick"]) + 1
    win = [(int(r["tick"]), float(r["theta_deg"]) - ref) for r in rows
           if armed + skip * rate <= int(r["tick"]) < end]
    if not win:
        return {"run": path, "error": "empty window"}
    pk_tick, pk = max(win, key=lambda x: abs(x[1]))
    settle = None
    need = int(round(hold * rate))
    after = [x for x in win if x[0] >= pk_tick]
    for i, (tk, e) in enumerate(after):
        if abs(e) <= band and len(after) - i >= need and all(abs(v) <= band for _, v in after[i:i + need]):
            settle = round((tk - pk_tick) / rate, 3)
            break
    tail_e = [e for tk, e in win if tk >= end - tail * rate]
    before = [tk for tk, e in win if tk <= pk_tick and abs(e) < 1.0]
    onset = before[-1] if before else None
    sgn = 1 if pk > 0 else -1
    push = max((sgn * e for tk, e in win if onset is not None and onset <= tk < onset + 0.5 * rate),
               default=None)
    first = next((i for i, (tk, e) in enumerate(win) if abs(e) >= 1.0), None)
    first_out = {}
    if first is not None:
        f_tick = win[first][0]
        near = [x for x in win[first:] if x[0] < f_tick + 0.3 * rate]
        f_push = max(near, key=lambda x: abs(x[1]))[1]
        first_out = {"first_onset_s_after_arm": round((f_tick - armed) / rate, 2),
                     "first_push_deg": round(f_push, 2)}
        rest = win[first:]
        for b in (band, 0.5):
            st_s = None
            for i, (tk, e) in enumerate(rest):
                if abs(e) <= b and len(rest) - i >= need and all(abs(v) <= b for _, v in rest[i:i + need]):
                    st_s = round((tk - f_tick) / rate, 3)
                    break
            first_out[f"first_settle_s_band{b:g}"] = st_s
    return {
        "run": path, "theta_ref": ref, "armed_s": round(armed / rate, 2),
        "peak_deg": round(pk, 2), "peak_s_after_arm": round((pk_tick - armed) / rate, 2),
        "pushed": abs(pk) >= min_push,
        "fell": s.get("final_fault") in ("fall", "gyro_sat"),
        "final_fault": s.get("final_fault"),
        f"settle_s_band{band:g}_hold{hold:g}": settle,
        "ss_mean_deg": round(st.mean(tail_e), 3) if tail_e else None,
        "ss_sd_deg": round(st.pstdev(tail_e), 3) if tail_e else None,
        "onset_s_after_arm": None if onset is None else round((onset - armed) / rate, 2),
        "push_deg": None if push is None else round(sgn * push, 2),
        "onset_to_stop_s": None if onset is None or stop is None else round((stop - onset) / rate, 2),
        **first_out,
        "vbat": meta["applied"].get("vbat"),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("csv", nargs="+")
    p.add_argument("--band", type=float, default=2.0)
    p.add_argument("--hold", type=float, default=1.0)
    p.add_argument("--skip", type=float, default=3.0)
    p.add_argument("--min-push", type=float, default=3.0)
    a = p.parse_args()
    for path in a.csv:
        for k, v in analyse(path, a.band, a.hold, a.skip, a.min_push).items():
            print(f"{k:24s} {v}")
        print()
