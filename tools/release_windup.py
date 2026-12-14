#!/usr/bin/env python3
"""After the catch: integral and reference-shift state of each release trial, signed
by the release side (s = sign(e0), as in release_phase.py), so forward and backward
read the same way: + = toward the release side / the catching drive direction.

Per trial, time 0 = arm tick:
  ui_lim_s   total seconds with s*u_i >= 0.98 * i_max (integral at its limit on the
             release side), counted over the whole trial
  shift_lim_s  seconds s*shift sits at <= -0.98 * REF_SHIFT_MAX (shift against the
             release side = the reference moved toward upright's far side)
  at T in 0.5 / 1.0 / 1.5 / 2.0 s:  s*e_base (theta - theta_ref, base reference),
             s*u, s*u_i, s*shift, s*v_hat   (blank once the trial has ended)
  ui_5_10    mean raw u_i over 5-10 s after arm (not signed: + = integral drives forward);
             near 0 when theta_ref matches the balance angle (blank if the trial is shorter)
  e_5_10     mean raw theta - theta_ref (base) over 5-10 s after arm
  dur        trial length [s] (to the end tick or the fault)
  fell       the trial ended in a fault

Usage: python3 tools/release_windup.py <run>.csv [...]
"""
import sys

from release_phase import trials

REF_SHIFT_MAX = 1.0
TS = (0.5, 1.0, 1.5, 2.0)


def windup(meta, rows, t, rate=200.0):
    ctrl = meta["applied"]["controller"]
    ref, imax = ctrl.get("theta_ref", 0.0), ctrl.get("i_max") or ctrl["max_duty"]
    arm, end = t["arm_tick"], t.get("end_tick")
    win = [r for r in rows if r["theta_deg"] and int(r["tick"]) >= arm
           and (end is None or int(r["tick"]) < end) and r["state"] == "ARMED"]
    s = 1.0 if t["e0"] > 0 else -1.0
    n_ui = n_shift = 0
    snap = {}
    late_ui, late_e = [], []
    for r in win:
        ts = (int(r["tick"]) - arm) / rate
        ui = s * float(r["u_i"])
        sh = s * (float(r["theta_ref_eff"]) - ref)
        if ui >= 0.98 * imax:
            n_ui += 1
        if 5.0 <= ts < 10.0:
            late_ui.append(float(r["u_i"]))
            late_e.append(float(r["theta_deg"]) - ref)
        if sh <= -0.98 * REF_SHIFT_MAX:
            n_shift += 1
        for T in TS:
            if T not in snap and ts >= T:
                snap[T] = (s * (float(r["theta_deg"]) - ref), s * float(r["u_l"]), ui, sh,
                           s * float(r["v_hat"]))
    dur = (int(win[-1]["tick"]) - arm) / rate
    out = dict(side="F" if s > 0 else "B", e0=round(t["e0"], 2), dur=round(dur, 2),
               fell=str(t.get("end", "")).startswith("fault"), ui_lim_s=round(n_ui / rate, 2),
               shift_lim_s=round(n_shift / rate, 2),
               ui_5_10=round(sum(late_ui) / len(late_ui), 4) if dur >= 10.0 and late_ui else "",
               e_5_10=round(sum(late_e) / len(late_e), 3) if dur >= 10.0 and late_e else "",
               vbat=meta["applied"].get("vbat"), max_duty=ctrl["max_duty"])
    for T in TS:
        v = snap.get(T)
        out[f"e@{T}"], out[f"u@{T}"], out[f"ui@{T}"], out[f"sh@{T}"], out[f"vh@{T}"] = (
            tuple(round(x, 3 if i else 2) for i, x in enumerate(v)) if v else ("",) * 5)
    return out


def main(paths):
    cols = ["run", "trial", "max_duty", "vbat", "side", "e0", "dur", "fell", "ui_lim_s",
            "shift_lim_s", "ui_5_10", "e_5_10"] + [f"{k}@{T}" for T in TS for k in ("e", "u", "ui", "sh", "vh")]
    print("\t".join(cols))
    for p in paths:
        meta, rows, tl = trials(p)
        for i, t in enumerate(tl):
            r = windup(meta, rows, t)
            r.update(run=p.rsplit("/", 1)[-1][:-4], trial=i + 1)
            print("\t".join(str(r.get(c)) for c in cols))


if __name__ == "__main__":
    main(sys.argv[1:])
