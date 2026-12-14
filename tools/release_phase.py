#!/usr/bin/env python3
"""First second of each release trial, signed by the release side (s = sign(e0)).

For every trial of a release run (pi_loop --release-steps / --release-deg),
time 0 = the arm tick, and every angle / command is multiplied by s, so a
forward and a backward release read the same way: + = on the release side,
catching drive = + u.

  sat_s        seconds |u| sat at max_duty in the first 1.0 s after arm
  t_unsat      first time |u| < max_duty (None: never before the end)
  peak_g       fastest motion toward upright in the first 1.0 s [dps, + = toward]
               and t_peak its time
  t_turn       first time after t_peak the body stops moving toward upright
               (s*gyro >= 0): where it turned back or overshot
  e_turn       s*e at t_turn (+ = still on the release side, - = overshot)
  u_turn       s*u at t_turn, split as kpe_turn = s*kp*e, ui_turn = s*u_i
  shift_turn   s*(theta_ref_eff - theta_ref) at t_turn [deg]
  g_turn       theta_g - theta at t_turn, s-signed [deg]: theta_g = theta at
               arm + integral of gyro_dps (gyro only, no accelerometer), so +
               means the gyro says the body is further on the release side
               than the filter does (assumes the gyro scale is right)
  emin         smallest s*e before t_turn + 0.5 s (how close to upright)
  fell         the trial ended in a fault

Usage: python3 tools/release_phase.py <run>.csv [...]
"""
import csv
import json
import sys


def trials(path):
    with open(path[:-4] + "-meta.json") as f:
        meta = json.load(f)
    with open(path) as f:
        rows = list(csv.DictReader(f))
    s = meta["summary"]
    tl = s.get("trials") or []
    if not tl and s.get("armed_tick") is not None:
        arm = next(e for e in s["events"] if e.get("event") == "arm")
        tl = [{"arm_tick": s["armed_tick"], "e0": arm["e"], "end_tick": s.get("stop_tick"),
               "end": "fault" if s.get("final_fault") else "end"}]
    return meta, rows, tl


def phase(meta, rows, t, rate=200.0, first_s=1.0):
    ctrl = meta["applied"]["controller"]
    kp, ref, umax = ctrl["kp"], ctrl.get("theta_ref", 0.0), ctrl["max_duty"]
    arm, end = t["arm_tick"], t.get("end_tick")
    win = [r for r in rows if r["theta_deg"] and int(r["tick"]) >= arm
           and (end is None or int(r["tick"]) < end) and r["state"] == "ARMED"]
    s = 1.0 if t["e0"] > 0 else -1.0
    th0 = float(win[0]["theta_deg"])
    g, out = th0, {}
    unsat = turn = None
    sat_n = 0
    first = [r for r in win if (int(r["tick"]) - arm) / rate < first_s]
    pk = max(first, key=lambda r: -s * float(r["gyro_dps"]))
    t_peak, peak_g = (int(pk["tick"]) - arm) / rate, -s * float(pk["gyro_dps"])
    for i, r in enumerate(win):
        ts = (int(r["tick"]) - arm) / rate
        th, gy, u = float(r["theta_deg"]), float(r["gyro_dps"]), float(r["u_l"])
        if i:
            g += gy / rate
        if ts < first_s and abs(u) >= umax - 1e-9:
            sat_n += 1
        if unsat is None and abs(u) < umax - 1e-9:
            unsat = ts
        if turn is None and ts > t_peak and s * gy >= 0:
            ref_eff = float(r["theta_ref_eff"])
            e = th - ref_eff
            turn = dict(t_turn=round(ts, 3), e_turn=round(s * e, 2), u_turn=round(s * u, 3),
                        kpe_turn=round(s * kp * e, 3), ui_turn=round(s * float(r["u_i"]), 3),
                        shift_turn=round(s * (ref_eff - ref), 2), g_turn=round(s * (g - th), 2))
    emin_lim = (turn["t_turn"] + 0.5) if turn else first_s
    emin = min(s * (float(r["theta_deg"]) - float(r["theta_ref_eff"])) for r in win
               if (int(r["tick"]) - arm) / rate <= emin_lim)
    out = dict(side="F" if s > 0 else "B", e0=round(t["e0"], 2), sat_s=round(sat_n / rate, 3),
               peak_g=round(peak_g, 1), t_peak=round(t_peak, 3),
               t_unsat=None if unsat is None else round(unsat, 3), **(turn or {"t_turn": None}),
               emin=round(emin, 2), fell=str(t.get("end", "")).startswith("fault"),
               vbat=meta["applied"].get("vbat"))
    return out


def main(paths):
    cols = ["run", "trial", "side", "e0", "vbat", "sat_s", "t_unsat", "peak_g", "t_peak", "t_turn", "e_turn", "u_turn",
            "kpe_turn", "ui_turn", "shift_turn", "g_turn", "emin", "fell"]
    print("\t".join(cols))
    for p in paths:
        meta, rows, tl = trials(p)
        for i, t in enumerate(tl):
            r = phase(meta, rows, t)
            r.update(run=p.rsplit("/", 1)[-1][:-4], trial=i + 1)
            print("\t".join(str(r.get(c)) for c in cols))


if __name__ == "__main__":
    main(sys.argv[1:])
