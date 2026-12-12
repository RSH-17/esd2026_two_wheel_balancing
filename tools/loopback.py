#!/usr/bin/env python3
"""Stage-2 PWM loopback: check LgpioDrive on real pin signals (AGENTS.md 3-8).

Wiring (MDD3A NOT connected): each drive output -> 1 kOhm -> a spare input.
  GPIO12 (M1A) -> GPIO5    GPIO13 (M1B) -> GPIO6
  GPIO18 (M2A) -> GPIO16   GPIO19 (M2B) -> GPIO26
Inputs use the internal pull-down.

Subcommands (run from the repo root; output goes to logs/runs/2026-12-12-pwm-loopback/):
  run <name>    T0 wiring, T1 duty/frequency, T2 clamp, T3 normal stop,
                T5 direction change, T4 estop, T4n negative control
  kill <name>   T6: kill -9 the driving process and watch the pin
  sup <kill|term|stop> <name>
                S1-S3: same as kill, but the driver runs under src/control/supervisor.py
                and gets SIGKILL / SIGTERM / SIGSTOP (hang)
  meter <name>  multimeter: hold GPIO12 at fixed duties and type the readings
                (probe the GPIO12 side of its resistor; positions are asked and logged)
  selftest      analysis functions on synthetic edges (touches no GPIO)

Exit status: 0 all criteria met, 1 any criterion failed or a premise check failed
(T0, T4n), 2 start conditions not confirmed.

Same-Pi measurement: the Pi that makes the PWM also times it, so this is not an
independent measurement. Polling resolution is the read gap logged per trial.
"""

from __future__ import annotations

import csv
import json
import os
import platform
import random
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hw.limits import MOTOR_MAX_DUTY  # noqa: E402
from src.control.drive import (ALL_PINS, MOTOR_PINS, PWM_FREQ_HZ, LgpioDrive,  # noqa: E402
                               exit_on_sigterm, heartbeat_fd_from_env)

OUT_DIR = ROOT / "logs/runs/2026-12-12-pwm-loopback"
PIN_SIGN = (1, 1)  # pin-level tool: u > 0 drives the A pin (no forward/backward sign)
LOOP = {12: 5, 13: 6, 18: 16, 19: 26}  # output -> input
INPUTS = tuple(LOOP.values())
LOOP_HZ = 200  # write cadence that emulates the control loop

# Pre-registered criteria (logs/experiments/2026-12-12-pwm-loopback.md)
FREQ_TOL = 0.05          # T1: |f - 1000| / 1000
DUTY_P99_TOL_PCT = 5.0   # T1/T2: p99 |duty - expected| in %p
MIN_PERIOD_FRAC = 0.95   # T1: periods seen / expected
STOP_MAX_MS = 2.0        # T3
FLIP_MAX_MS = 5.0        # T5
ESTOP_MAX_MS = 10.0      # T4
KILL_MAX_MS = 100.0      # T6
SETTLE_S, WINDOW_S = 0.25, 2.0
TRIALS = 5               # per pin (T3, T4) or per motor-direction (T5)
NEG_TRIALS = 20          # T4n
KILL_TRIALS = 10         # T6
METER_DUTIES = (0.0, 0.1, 0.3, 0.5, 0.6)
METER_TOL = 0.05         # fraction of the measured HIGH level
METER_CYCLES = 3

CONFIRM = [
    "MDD3A inputs are disconnected from GPIO 12/13/18/19",
    "motor battery is disconnected",
    "one 1 kOhm resistor in series on each of the 4 loopback lines",
    "nothing else is connected to GPIO 5/6/16/26",
    "no other program is using these GPIO pins",
]


# ---------------------------------------------------------------- helpers
def now_str():
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def git_state():
    def g(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"sha": g("rev-parse", "--short", "HEAD"), "dirty": bool(g("status", "--porcelain"))}


def confirm():
    print("Start conditions (AGENTS.md 4-8). Answer y only if you checked it now.")
    answers = []
    for q in CONFIRM:
        a = input(f"  {q}? [y/N] ").strip().lower()
        answers.append({"q": q, "a": a, "time": now_str()})
        if a != "y":
            print("Not confirmed: nothing was started.")
            return None
    return answers


def p99(xs):
    if not xs:
        return float("nan")
    s = sorted(xs)
    return s[min(len(s) - 1, int(0.99 * (len(s) - 1) + 0.5))]


def poll(lg, h, pins, dur_s, t0_ns=None, on_iter=None):
    """Busy-read `pins` for dur_s. Times are monotonic ns.

    Returns per-pin first/last HIGH times, HIGH sample counts, the number of
    samples where all pins were HIGH together, sample count and the largest
    gap between two read rounds (the timing resolution of this trial).
    """
    t0 = time.monotonic_ns() if t0_ns is None else t0_ns
    end = t0 + int(dur_s * 1e9)
    first = {p: None for p in pins}
    last = {p: None for p in pins}
    nhigh = {p: 0 for p in pins}
    together = n = 0
    max_gap = 0
    prev = None
    final = {}
    while True:
        if on_iter:
            on_iter(time.monotonic_ns())  # writes first, so the sample time below is after them
        t = time.monotonic_ns()
        if t >= end:
            break
        allh = True
        for p in pins:
            v = lg.gpio_read(h, p)
            final[p] = v
            if v:
                nhigh[p] += 1
                last[p] = t
                if first[p] is None:
                    first[p] = t
            else:
                allh = False
        together += int(allh and len(pins) > 1)
        if prev is not None and t - prev > max_gap:
            max_gap = t - prev
        prev = t
        n += 1
    return {"first": first, "last": last, "nhigh": nhigh, "together": together,
            "n": n, "max_gap_us": max_gap / 1e3, "final": final}


def analyze_edges(evs, t_lo, t_hi):
    """evs: [(level, tick_ns)] of one pin, in arrival order. Window [t_lo, t_hi).

    Returns rows (period_us, high_us, duty_pct, t_rise_ns), edge count in the
    window and the number of non-alternating level pairs (lost edges).
    """
    w = sorted((t, lv) for lv, t in evs if t_lo <= t < t_hi)
    bad = sum(1 for (_, a), (_, b) in zip(w, w[1:]) if a == b)
    rows = []
    rises = [i for i, (_, lv) in enumerate(w) if lv == 1]
    for i, j in zip(rises, rises[1:]):
        if j - i != 2 or w[i + 1][1] != 0:
            continue  # lost edge inside this period: skip it (counted in bad)
        tr, tf, tn = w[i][0], w[i + 1][0], w[j][0]
        per = tn - tr
        rows.append(((per) / 1e3, (tf - tr) / 1e3, 100.0 * (tf - tr) / per, tr))
    return rows, len(w), bad


def expected_pin_and_pct(u, motor):
    a, b = MOTOR_PINS[motor]
    pct = min(abs(u), MOTOR_MAX_DUTY) * 100.0
    if pct == 0:
        return None, 0.0
    return (a if u > 0 else b), pct


def lgpio_version(lg):
    v = lg.get_module_version()  # 0.2.0.0 returns a str ('lgpio.py_0.2.0.0'), not an int
    return v if isinstance(v, str) else hex(v)


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str) + "\n")


def run_check_log(csv_path):
    r = subprocess.run([sys.executable, str(ROOT / "tools/check_log.py"), str(csv_path),
                        "--rate", str(PWM_FREQ_HZ)], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).rstrip("\n")


# ---------------------------------------------------------------- run tests
def t0_wiring(lg, h):
    outs = list(LOOP)
    for p in outs:
        lg.gpio_claim_output(h, p, 0)
    res = []
    try:
        for drive_pin in outs + [None]:
            for p in outs:
                lg.gpio_write(h, p, int(p == drive_pin))
            time.sleep(0.005)
            got = {i: lg.gpio_read(h, i) for i in INPUTS}
            want = {i: int(drive_pin is not None and LOOP[drive_pin] == i) for i in INPUTS}
            res.append({"high_out": drive_pin, "read": got, "ok": got == want})
    finally:
        for p in outs:
            lg.gpio_write(h, p, 0)
            lg.gpio_free(h, p)
    return {"trials": res, "pass": all(r["ok"] for r in res)}


T1_CONDS = [("zero", 0.0), ("p10", 0.1), ("p30", 0.3), ("p50", 0.5), ("p60", 0.6),
            ("n10", -0.1), ("n30", -0.3), ("n50", -0.5), ("n60", -0.6),
            ("clamp_p70", 0.7), ("clamp_n70", -0.7)]


def t1_duty(lg, h, drive, out, name):
    import lgpio
    evs = {i: [] for i in INPUTS}
    cbs = []
    for i in INPUTS:
        lg.gpio_claim_alert(h, i, lgpio.BOTH_EDGES, lgpio.SET_PULL_DOWN)
        cbs.append(lg.callback(h, i, lgpio.BOTH_EDGES,
                               lambda c, g, lv, t: evs[g].append((lv, t))))
    windows = []
    clocks = {"monotonic_ns": time.monotonic_ns(), "time_ns": time.time_ns()}
    try:
        for cname, u in T1_CONDS:
            # alert ticks are the kernel's monotonic stamp (lg source: no realtime
            # flag), although the Python docstring says "since the epoch"
            t_start = time.monotonic_ns()
            nxt = time.monotonic()
            end = nxt + SETTLE_S + WINDOW_S
            while time.monotonic() < end:  # write like a 200 Hz loop
                drive.write(u, u)
                nxt += 1.0 / LOOP_HZ
                time.sleep(max(0.0, nxt - time.monotonic()))
            levels_end = {i: lg.gpio_read(h, i) for i in INPUTS}
            windows.append((cname, u, t_start + int(SETTLE_S * 1e9),
                            t_start + int((SETTLE_S + WINDOW_S) * 1e9), levels_end))
            drive.stop()
            time.sleep(0.1)
        time.sleep(0.2)  # let the callback thread drain
    finally:
        for cb in cbs:
            cb.cancel()
        for i in INPUTS:
            lg.gpio_free(h, i)

    diag = {"clocks_at_start": clocks, "events": {}}
    for i in INPUTS:
        ticks = [t for _, t in evs[i]]
        diag["events"][i] = {"total": len(ticks), "first_tick": min(ticks) if ticks else None,
                             "last_tick": max(ticks) if ticks else None}
    diag["window_first_lo"] = windows[0][2] if windows else None
    diag["window_last_hi"] = windows[-1][3] if windows else None
    diag["premise_events_on_every_input"] = all(diag["events"][i]["total"] > 0 for i in INPUTS)
    results = []
    for cname, u, lo, hi, levels_end in windows:
        active = {}
        for m in (0, 1):
            pin, pct = expected_pin_and_pct(u, m)
            if pin is not None:
                active[pin] = pct
        for out_pin, in_pin in LOOP.items():
            rows, nedge, bad = analyze_edges(evs[in_pin], lo, hi)
            r = {"cond": cname, "u": u, "out": out_pin, "in": in_pin, "edges": nedge,
                 "lost": bad, "level_end": levels_end[in_pin]}
            if out_pin in active:
                exp = active[out_pin]
                per = [x[0] for x in rows]
                errs = [abs(x[2] - exp) for x in rows]
                f = 1e6 / (sum(per) / len(per)) if per else float("nan")
                n_exp = WINDOW_S * PWM_FREQ_HZ
                r.update(role="active", expected_pct=exp, periods=len(rows),
                         freq_hz=f, duty_mean=(sum(x[2] for x in rows) / len(rows)) if rows else None,
                         err_p99=p99(errs), err_max=max(errs) if errs else None,
                         period_us_min=min(per) if per else None,
                         period_us_max=max(per) if per else None)
                r["pass"] = bool(rows and bad == 0 and len(rows) >= MIN_PERIOD_FRAC * n_exp
                                 and abs(f - PWM_FREQ_HZ) <= FREQ_TOL * PWM_FREQ_HZ
                                 and r["err_p99"] <= DUTY_P99_TOL_PCT)
                path = out / f"{name}-t1-{cname}-gpio{out_pin}.csv"
                with path.open("w", newline="") as fh:
                    w = csv.writer(fh)
                    w.writerow(["t", "tick", "period_us", "high_us", "duty_pct"])
                    t0 = rows[0][3] if rows else 0
                    for k, (pu, hu, dp, tr) in enumerate(rows):
                        w.writerow([f"{(tr - t0) / 1e9:.9f}", k, f"{pu:.3f}", f"{hu:.3f}", f"{dp:.3f}"])
                rc, txt = run_check_log(path)
                r.update(csv=path.name, check_log_rc=rc, check_log=txt)
                r["pass"] = r["pass"] and rc == 0
            else:
                r.update(role="idle")
                r["pass"] = nedge == 0 and levels_end[in_pin] == 0
            results.append(r)
    return results, diag


def claim_inputs(lg, h):
    import lgpio
    for i in INPUTS:
        lg.gpio_claim_input(h, i, lgpio.SET_PULL_DOWN)


def free_inputs(lg, h):
    for i in INPUTS:
        lg.gpio_free(h, i)


def u_for_pin(pin, mag=0.5):
    """(u_l, u_r) that drives exactly `pin`."""
    for m, (a, b) in enumerate(MOTOR_PINS):
        if pin in (a, b):
            u = mag if pin == a else -mag
            return (u, 0.0) if m == 0 else (0.0, u)
    raise ValueError(pin)


def after_ms(t_cmd, t):
    return None if t is None or t < t_cmd else (t - t_cmd) / 1e6


def t3_stop(lg, h, drive):
    res = []
    for pin in ALL_PINS:
        inp = LOOP[pin]
        for k in range(TRIALS):
            drive.write(*u_for_pin(pin))
            time.sleep(0.1 + random.random() * 0.001)
            pre = poll(lg, h, (inp,), 0.02)
            t_cmd = time.monotonic_ns()
            drive.stop()
            post = poll(lg, h, (inp,), 1.0, t0_ns=t_cmd)
            lat = after_ms(t_cmd, post["last"][inp]) or 0.0
            ok_pre = pre["nhigh"][inp] > 0
            res.append({"out": pin, "trial": k, "pre_high": pre["nhigh"][inp],
                        "last_high_ms": lat, "final": post["final"][inp], "n": post["n"],
                        "max_gap_us": post["max_gap_us"],
                        "pass": ok_pre and lat <= STOP_MAX_MS and post["final"][inp] == 0})
            time.sleep(0.05)
    return res


def t5_flip(lg, h, drive):
    res = []
    for m, (a, b) in enumerate(MOTOR_PINS):
        for sign in (+1, -1):
            old, new = (a, b) if sign > 0 else (b, a)
            for k in range(TRIALS):
                u_old, u_new = 0.5 * sign, -0.5 * sign
                cmd = (lambda u: (u, 0.0)) if m == 0 else (lambda u: (0.0, u))
                state = {"next": time.monotonic_ns(), "i": 0, "t_flip": None}
                n_old = 20  # 100 ms at 200 Hz, then flip

                def tick(t):
                    if t >= state["next"]:
                        u = u_old if state["i"] < n_old else u_new
                        if state["i"] == n_old:
                            state["t_flip"] = time.monotonic_ns()
                        drive.write(*cmd(u))
                        state["i"] += 1
                        state["next"] += int(1e9 / LOOP_HZ)

                r = poll(lg, h, (LOOP[old], LOOP[new]), 0.2 + random.random() * 0.001, on_iter=tick)
                tf = state["t_flip"]
                drive.stop()
                # old side seen before the flip, new side first HIGH after it
                pre_old = r["first"][LOOP[old]] is not None and r["first"][LOOP[old]] < (tf or 0)
                first_new = after_ms(tf, r["first"][LOOP[new]]) if tf else None
                last_old = after_ms(tf, r["last"][LOOP[old]]) if tf else None
                res.append({"motor": m + 1, "old": old, "new": new, "trial": k,
                            "pre_old_high": pre_old, "new_first_high_ms": first_new,
                            "old_last_high_ms": last_old, "both_high_samples": r["together"],
                            "n": r["n"], "max_gap_us": r["max_gap_us"],
                            "pass": bool(tf and pre_old and first_new is not None
                                         and first_new <= FLIP_MAX_MS and r["together"] == 0)})
                time.sleep(0.05)
    return res


def t4_estop(lg, h):
    res = []
    for pin in ALL_PINS:
        inp = LOOP[pin]
        for k in range(TRIALS):
            d = LgpioDrive(lg=lg, sign=PIN_SIGN)
            try:
                d.write(*u_for_pin(pin))
                time.sleep(0.1 + random.random() * 0.001)
                pre = poll(lg, h, (inp,), 0.02)
                t_cmd = time.monotonic_ns()
                d.estop()
                post = poll(lg, h, (inp,), 0.2, t0_ns=t_cmd)
            finally:
                d.close()
            lat = after_ms(t_cmd, post["last"][inp]) or 0.0
            res.append({"out": pin, "trial": k, "pre_high": pre["nhigh"][inp],
                        "last_high_ms": lat, "final": post["final"][inp], "n": post["n"],
                        "max_gap_us": post["max_gap_us"],
                        "pass": pre["nhigh"][inp] > 0 and lat <= ESTOP_MAX_MS and post["final"][inp] == 0})
    return res


def t4n_negative(lg, h):
    """PWM off WITHOUT writing LOW. Expect some trials to stay HIGH."""
    pin, inp = 12, LOOP[12]
    res = []
    for k in range(NEG_TRIALS):
        lg.gpio_claim_output(h, pin, 0)
        pwm_on = False
        try:
            lg.tx_pwm(h, pin, PWM_FREQ_HZ, 50.0)
            pwm_on = True
            time.sleep(0.1 + random.random() * 0.001)
            pre = poll(lg, h, (inp,), 0.02)
            t_cmd = time.monotonic_ns()
            lg.tx_pwm(h, pin, 0, 0)
            pwm_on = False
            post = poll(lg, h, (inp,), 0.2, t0_ns=t_cmd)
        finally:
            if pwm_on:  # a second PWM-off on an inactive pin is an lgpio error
                lg.tx_pwm(h, pin, 0, 0)
            lg.gpio_write(h, pin, 0)
            lg.gpio_free(h, pin)
        stuck = post["final"][inp] == 1 and post["nhigh"][inp] > 0.9 * post["n"]
        res.append({"trial": k, "pre_high": pre["nhigh"][inp], "stuck_high": stuck,
                    "final": post["final"][inp], "high_frac": post["nhigh"][inp] / max(1, post["n"]),
                    "n": post["n"], "max_gap_us": post["max_gap_us"]})
        time.sleep(0.02)
    return res


def cmd_run(name):
    import lgpio as lg
    out = OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    answers = confirm()
    if answers is None:
        return 2
    meta = {"name": name, "start": now_str(), "confirm": answers, "git": git_state(),
            "lgpio_module_version": lgpio_version(lg),
            "kernel": platform.release(), "pwm_freq_hz": PWM_FREQ_HZ,
            "motor_max_duty": MOTOR_MAX_DUTY, "loop_hz": LOOP_HZ, "loop_map": LOOP,
            "vbat": "n/a (no battery connected)"}
    res = {}
    try:
        return _run_stages(lg, out, name, meta, res)
    except BaseException as e:
        meta["error"] = repr(e)
        meta["end"] = now_str()
        save_partial(out, name, meta, res)
        print(f"\nABORTED: {e!r}. Partial results saved to {out / (name + '-result.json')}")
        raise


def save_partial(out, name, meta, res):
    write_json(out / f"{name}-meta.json", meta)
    write_json(out / f"{name}-result.json", {"partial": True, "detail": res})


def _run_stages(lg, out, name, meta, res):
    h = lg.gpiochip_open(0)
    try:
        claim_inputs(lg, h)
        print("T0 wiring ...", flush=True)
        res["T0"] = t0_wiring(lg, h)
        save_partial(out, name, meta, res)
        if not res["T0"]["pass"]:
            print("T0 FAILED: wiring does not match; stopping.")
            return finish(out, name, meta, res, 1)
        free_inputs(lg, h)
        drive = LgpioDrive(lg=lg, sign=PIN_SIGN)
        try:
            print("T1/T2 duty, frequency, clamp ...", flush=True)
            res["T1"], res["T1_diag"] = t1_duty(lg, h, drive, out, name)
            save_partial(out, name, meta, res)
            claim_inputs(lg, h)
            print("T3 normal stop ...", flush=True)
            res["T3"] = t3_stop(lg, h, drive)
            save_partial(out, name, meta, res)
            print("T5 direction change ...", flush=True)
            res["T5"] = t5_flip(lg, h, drive)
            save_partial(out, name, meta, res)
        finally:
            drive.close()
        print("T4 estop ...", flush=True)
        res["T4"] = t4_estop(lg, h)
        save_partial(out, name, meta, res)
        print("T4n negative control ...", flush=True)
        res["T4n"] = t4n_negative(lg, h)
    finally:
        try:
            free_inputs(lg, h)
        except Exception:
            pass
        lg.gpiochip_close(h)
    return finish(out, name, meta, res, None)


def finish(out, name, meta, res, rc):
    meta["end"] = now_str()
    s = summarize(res)
    if rc is None:
        rc = 0 if s["all_pass"] else 1
    write_json(out / f"{name}-meta.json", meta)
    write_json(out / f"{name}-result.json", {"summary": s, "detail": res})
    print_summary(name, s, res)
    print(f"exit {rc}")
    return rc


def summarize(res):
    s = {}
    if "T0" in res:
        s["T0"] = res["T0"]["pass"]
    if "T1_diag" in res:
        s["T1_premise"] = res["T1_diag"]["premise_events_on_every_input"]
    if "T1" in res:
        t1 = res["T1"]
        s["T1_active_pass"] = f'{sum(r["pass"] for r in t1 if r["role"] == "active" and not r["cond"].startswith("clamp"))}/{sum(1 for r in t1 if r["role"] == "active" and not r["cond"].startswith("clamp"))}'
        s["T1_idle_pass"] = f'{sum(r["pass"] for r in t1 if r["role"] == "idle")}/{sum(1 for r in t1 if r["role"] == "idle")}'
        s["T2_clamp_pass"] = f'{sum(r["pass"] for r in t1 if r["role"] == "active" and r["cond"].startswith("clamp"))}/{sum(1 for r in t1 if r["role"] == "active" and r["cond"].startswith("clamp"))}'
        s["check_log_pass"] = f'{sum(r["check_log_rc"] == 0 for r in t1 if "check_log_rc" in r)}/{sum(1 for r in t1 if "check_log_rc" in r)}'
    for k in ("T3", "T5", "T4"):
        if k in res:
            s[k] = f'{sum(r["pass"] for r in res[k])}/{len(res[k])}'
    if "T4n" in res:
        s["T4n_stuck_high"] = f'{sum(r["stuck_high"] for r in res["T4n"])}/{len(res["T4n"])}'
        s["T4n_premise"] = any(r["stuck_high"] for r in res["T4n"])

    def frac_ok(v):
        a, b = v.split("/")
        return a == b and b != "0"
    keys = [k for k in s if k not in ("T0", "T4n_stuck_high", "T4n_premise", "T1_premise")]
    s["all_pass"] = bool(s.get("T0") and s.get("T4n_premise")
                         and s.get("T1_premise", "T1" not in res)
                         and all(frac_ok(s[k]) for k in keys))
    return s


def print_summary(name, s, res):
    print(f"\n== {name} summary ==")
    for k, v in s.items():
        print(f"  {k}: {v}")
    if "T1_diag" in res:
        d = res["T1_diag"]
        print("\n  T1 alert events per input (all, before windowing):")
        for i, e in d["events"].items():
            print(f'   GPIO{i}: total {e["total"]} first {e["first_tick"]} last {e["last_tick"]}')
        print(f'   window lo..hi {d["window_first_lo"]}..{d["window_last_hi"]} '
              f'clocks at start {d["clocks_at_start"]}')
    if "T1" in res:
        print("\n  T1/T2 active pins: cond out  exp%  mean%  p99err  max_err  f[Hz]  periods lost")
        for r in res["T1"]:
            if r["role"] == "active":
                print(f'   {r["cond"]:>9} {r["out"]:>3} {r["expected_pct"]:5.1f} '
                      f'{(r["duty_mean"] or float("nan")):6.2f} {r["err_p99"]:6.2f} '
                      f'{(r["err_max"] or float("nan")):7.2f} {r["freq_hz"]:7.2f} '
                      f'{r["periods"]:5d} {r["lost"]:3d} {"PASS" if r["pass"] else "FAIL"}')
        bad_idle = [r for r in res["T1"] if r["role"] == "idle" and not r["pass"]]
        print(f"  idle pins with edges or HIGH: {len(bad_idle)}")
        for r in bad_idle:
            print(f'   {r["cond"]} out {r["out"]}: edges {r["edges"]} level_end {r["level_end"]}')
        print("\n  check_log.py output (full):")
        for r in res["T1"]:
            if "check_log" in r:
                for line in r["check_log"].splitlines():
                    print("   " + line)
    for k, field in (("T3", "last_high_ms"), ("T4", "last_high_ms"), ("T5", "new_first_high_ms")):
        if k in res and res[k]:
            v = [r[field] for r in res[k] if r[field] is not None]
            gaps = [r["max_gap_us"] for r in res[k]]
            extra = ""
            if k == "T5":
                extra = f', both-HIGH samples total {sum(r["both_high_samples"] for r in res[k])}'
            print(f"\n  {k}: {field} max {max(v) if v else float('nan'):.3f} ms, "
                  f"read gap max {max(gaps):.1f} us{extra}")
            for r in res[k]:
                if not r["pass"]:
                    print(f"   FAIL {r}")
    if "T4n" in res:
        print(f'\n  T4n (PWM off without LOW): stuck HIGH {s["T4n_stuck_high"]} '
              f'(premise needs >= 1: {s["T4n_premise"]})')


# ---------------------------------------------------------------- T6 kill
def cmd_child():
    d = LgpioDrive(sign=PIN_SIGN)
    d.write(0.5, 0.0)  # GPIO12 at 50 %
    print("READY", flush=True)
    time.sleep(60)
    d.close()


def cmd_child_sup():
    """Driver under the supervisor: GPIO12 50 %, written at 200 Hz (heartbeats)."""
    exit_on_sigterm()
    with LgpioDrive(heartbeat_fd=heartbeat_fd_from_env(), sign=PIN_SIGN) as d:
        d.write(0.5, 0.0)
        print(f"READY {os.getpid()}", flush=True)
        nxt = time.monotonic()
        end = nxt + 60
        while time.monotonic() < end:
            d.write(0.5, 0.0)
            nxt += 1.0 / LOOP_HZ
            time.sleep(max(0.0, nxt - time.monotonic()))


SUP_MODES = {"kill": signal.SIGKILL, "term": signal.SIGTERM, "stop": signal.SIGSTOP}


def cmd_sup(mode, name):
    import lgpio as lg
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    answers = confirm()
    if answers is None:
        return 2
    sig = SUP_MODES[mode]
    meta = {"name": name, "mode": mode, "signal": int(sig), "start": now_str(), "confirm": answers,
            "git": git_state(), "lgpio_module_version": lgpio_version(lg),
            "kernel": platform.release(), "vbat": "n/a (no battery connected)"}
    inp = LOOP[12]
    h = lg.gpiochip_open(0)
    res = []
    try:
        lg.gpio_claim_input(h, inp, lg.SET_PULL_DOWN)
        for k in range(KILL_TRIALS):
            rp = OUT_DIR / f"{name}-sup{k}.json"
            p = subprocess.Popen([sys.executable, "-m", "src.control.supervisor", "--report", str(rp),
                                  "--", sys.executable, str(Path(__file__).resolve()), "_child_sup"],
                                 cwd=ROOT, stdout=subprocess.PIPE, text=True)
            line = p.stdout.readline().strip().split()
            if len(line) != 2 or line[0] != "READY":
                p.kill()
                p.wait()
                print(f"child did not start (got {line!r}); stopping.")
                meta["error"] = f"child did not start: {line!r}"
                break
            gpid = int(line[1])
            time.sleep(0.1 + random.random() * 0.001)
            pre = poll(lg, h, (inp,), 0.02)
            t_cmd = time.monotonic_ns()
            os.kill(gpid, sig)
            post = poll(lg, h, (inp,), 0.5, t0_ns=t_cmd)
            try:
                sup_rc = p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                sup_rc = "timeout"
            try:
                rep = json.loads(rp.read_text())
            except Exception as e:
                rep = {"error": repr(e)}
            lat = after_ms(t_cmd, post["last"][inp]) or 0.0
            low_ok = isinstance(rep.get("low"), dict) and all(v is True for v in rep["low"].values()) \
                and len(rep["low"]) == len(ALL_PINS)
            res.append({"trial": k, "pre_high": pre["nhigh"][inp], "last_high_ms": lat,
                        "final": post["final"][inp], "high_frac": post["nhigh"][inp] / max(1, post["n"]),
                        "n": post["n"], "max_gap_us": post["max_gap_us"], "sup_rc": sup_rc,
                        "sup_cause": rep.get("cause"), "sup_detect_to_low_ms": rep.get("detect_to_low_ms"),
                        "sup_child_rc": rep.get("child_returncode"), "sup_heartbeats": rep.get("heartbeats"),
                        "sup_stops": rep.get("stops"), "sup_stop_to_exit_ms": rep.get("stop_to_exit_ms"),
                        "sup_low": rep.get("low"),
                        "pass": pre["nhigh"][inp] > 0 and lat <= KILL_MAX_MS
                        and post["final"][inp] == 0 and low_ok})
            time.sleep(0.05)
        lg.gpio_claim_output(h, 12, 0)  # leave the pin LOW whatever happened
        lg.gpio_write(h, 12, 0)
        time.sleep(0.005)
        meta["after_cleanup_input_level"] = lg.gpio_read(h, inp)
        lg.gpio_free(h, 12)
    finally:
        try:
            lg.gpio_free(h, inp)
        except Exception:
            pass
        lg.gpiochip_close(h)
    meta["end"] = now_str()
    npass = sum(r["pass"] for r in res)
    s = {"S": f"{npass}/{len(res)}", "final_high": f"{sum(r['final'] == 1 for r in res)}/{len(res)}",
         "premise_pwm_seen": bool(res) and all(r["pre_high"] > 0 for r in res),
         "complete": len(res) == KILL_TRIALS}
    rc = 0 if (s["complete"] and npass == len(res) and s["premise_pwm_seen"]) else 1
    write_json(OUT_DIR / f"{name}-meta.json", meta)
    write_json(OUT_DIR / f"{name}-result.json", {"summary": s, "detail": res})
    print(f"\n== {name} summary (supervisor, {mode}) ==")
    for key, v in s.items():
        print(f"  {key}: {v}")
    for r in res:
        sd = r["sup_detect_to_low_ms"]
        print(f'   trial {r["trial"]}: final {r["final"]} high_frac {r["high_frac"]:.3f} '
              f'last_high {r["last_high_ms"]:.3f} ms gap {r["max_gap_us"]:.1f} us | sup: {r["sup_cause"]}, '
              f'child rc {r["sup_child_rc"]}, detect->LOW {sd if sd is None else round(sd, 3)} ms, '
              f'stop->exit {r["sup_stop_to_exit_ms"] if r["sup_stop_to_exit_ms"] is None else round(r["sup_stop_to_exit_ms"], 1)} ms '
              f'{"PASS" if r["pass"] else "FAIL"}')
    print(f"  input after cleanup: {meta.get('after_cleanup_input_level')}")
    print(f"exit {rc}")
    return rc


def cmd_kill(name):
    import lgpio as lg
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    answers = confirm()
    if answers is None:
        return 2
    meta = {"name": name, "start": now_str(), "confirm": answers, "git": git_state(),
            "lgpio_module_version": lgpio_version(lg), "kernel": platform.release(),
            "vbat": "n/a (no battery connected)"}
    inp = LOOP[12]
    h = lg.gpiochip_open(0)
    res = []
    try:
        lg.gpio_claim_input(h, inp, lg.SET_PULL_DOWN)
        for k in range(KILL_TRIALS):
            p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_child"],
                                 stdout=subprocess.PIPE, text=True)
            line = p.stdout.readline().strip()
            if line != "READY":
                p.kill()
                p.wait()
                print(f"child did not start (got {line!r}); stopping.")
                return finish_kill(name, meta, res, 1)
            time.sleep(0.1 + random.random() * 0.001)
            pre = poll(lg, h, (inp,), 0.02)
            t_cmd = time.monotonic_ns()
            os.kill(p.pid, signal.SIGKILL)
            post = poll(lg, h, (inp,), 0.5, t0_ns=t_cmd)
            p.wait()
            lat = after_ms(t_cmd, post["last"][inp]) or 0.0
            res.append({"trial": k, "pre_high": pre["nhigh"][inp], "last_high_ms": lat,
                        "final": post["final"][inp], "high_frac": post["nhigh"][inp] / max(1, post["n"]),
                        "n": post["n"], "max_gap_us": post["max_gap_us"],
                        "pass": pre["nhigh"][inp] > 0 and lat <= KILL_MAX_MS and post["final"][inp] == 0})
            time.sleep(0.05)
        # leave the pin LOW whatever the last trial did
        lg.gpio_claim_output(h, 12, 0)
        lg.gpio_write(h, 12, 0)
        time.sleep(0.005)
        meta["after_cleanup_input_level"] = lg.gpio_read(h, inp)
        lg.gpio_free(h, 12)
    finally:
        try:
            lg.gpio_free(h, inp)
        except Exception:
            pass
        lg.gpiochip_close(h)
    return finish_kill(name, meta, res, None)


def finish_kill(name, meta, res, rc):
    meta["end"] = now_str()
    npass = sum(r["pass"] for r in res)
    stuck = sum(r["final"] == 1 for r in res)
    s = {"T6": f"{npass}/{len(res)}", "final_high": f"{stuck}/{len(res)}",
         "premise_pwm_seen": all(r["pre_high"] > 0 for r in res) and bool(res)}
    if rc is None:
        rc = 0 if (res and npass == len(res)) else 1
    write_json(OUT_DIR / f"{name}-meta.json", meta)
    write_json(OUT_DIR / f"{name}-result.json", {"summary": s, "detail": res})
    print(f"\n== {name} summary ==")
    for k, v in s.items():
        print(f"  {k}: {v}")
    for r in res:
        print(f'   trial {r["trial"]}: final {r["final"]} high_frac {r["high_frac"]:.3f} '
              f'last_high {r["last_high_ms"]:.3f} ms gap {r["max_gap_us"]:.1f} us '
              f'{"PASS" if r["pass"] else "FAIL"}')
    print(f"  input after cleanup: {meta.get('after_cleanup_input_level')}")
    print(f"exit {rc}")
    return rc


# ---------------------------------------------------------------- meter
def ask_volts(prompt):
    while True:
        s = input(prompt).strip()
        try:
            return float(s)
        except ValueError:
            print("  type a number in volts, e.g. 1.62")


def cmd_meter(name):
    import lgpio as lg
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    answers = confirm()
    if answers is None:
        return 2
    meta = {"name": name, "start": now_str(), "confirm": answers, "git": git_state(),
            "lgpio_module_version": lgpio_version(lg),
            "vbat": "n/a"}
    print("Probe on the GPIO12 side of its 1 kOhm resistor (NOT the GPIO5 side), DC volts.")
    meta["probe_red"] = input("  where is the red probe? (e.g. R1 leg on the GPIO12 side): ").strip()
    meta["probe_black"] = input("  where is the black probe? (e.g. header pin 34 GND): ").strip()
    if not meta["probe_red"] or not meta["probe_black"]:
        print("Probe positions not given: nothing was started.")
        return 2
    rows = []
    for c in range(METER_CYCLES):
        h = lg.gpiochip_open(0)
        lg.gpio_claim_output(h, 12, 1)  # static HIGH reference (MDD3A not connected)
        try:
            vh = ask_volts(f"[cycle {c + 1}] GPIO12 static HIGH: multimeter reading [V]: ")
        finally:
            lg.gpio_write(h, 12, 0)
            lg.gpio_free(h, 12)
            lg.gpiochip_close(h)
        with LgpioDrive(sign=PIN_SIGN) as d:
            for duty in METER_DUTIES:
                d.write(duty, 0.0)
                v = ask_volts(f"[cycle {c + 1}] GPIO12 at {duty * 100:.0f} %: reading [V]: ")
                exp = vh * duty
                rows.append({"cycle": c + 1, "duty": duty, "v_high": vh, "v": v,
                             "expected": exp, "err_frac": (v - exp) / vh,
                             "pass": abs(v - exp) <= METER_TOL * vh, "time": now_str()})
    meta["end"] = now_str()
    with (OUT_DIR / f"{name}.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    write_json(OUT_DIR / f"{name}-meta.json", meta)
    print(f"\n== {name} ==  duty  v_high  v  expected  err(%p of HIGH)")
    for r in rows:
        print(f'  c{r["cycle"]} {r["duty"]:.2f} {r["v_high"]:.3f} {r["v"]:.3f} {r["expected"]:.3f} '
              f'{100 * r["err_frac"]:+.2f} {"PASS" if r["pass"] else "FAIL"}')
    ok = all(r["pass"] for r in rows)
    print(f"meter: {sum(r['pass'] for r in rows)}/{len(rows)}\nexit {0 if ok else 1}")
    return 0 if ok else 1


# ---------------------------------------------------------------- selftest
def cmd_selftest():
    """Analysis on synthetic edges; includes cases that must FAIL (4-4)."""
    def pwm_edges(n, duty, period_ns=1_000_000, t0=0, drop=None):
        ev = []
        for k in range(n):
            tr = t0 + k * period_ns
            ev += [(1, tr), (0, tr + int(duty * period_ns))]
        if drop is not None:
            del ev[drop]
        return ev

    checks = []
    rows, ne, bad = analyze_edges(pwm_edges(100, 0.3), 0, 10**12)
    checks.append(("30 % duty measured", abs(rows[0][2] - 30) < 1e-6 and len(rows) == 99 and bad == 0))
    checks.append(("1 kHz measured", abs(rows[0][0] - 1000) < 1e-6))
    rows, ne, bad = analyze_edges(pwm_edges(100, 0.3, drop=51), 0, 10**12)
    checks.append(("lost edge counted (must not hide)", bad == 1 and len(rows) == 98))
    rows, _, _ = analyze_edges(pwm_edges(100, 0.38), 0, 10**12)
    errs = [abs(r[2] - 30) for r in rows]
    checks.append(("8 %p error fails the 5 %p rule", p99(errs) > DUTY_P99_TOL_PCT))
    rows, _, _ = analyze_edges(pwm_edges(100, 0.5, period_ns=1_100_000), 0, 10**12)
    f = 1e6 / (sum(r[0] for r in rows) / len(rows))
    checks.append(("909 Hz fails the 5 % rule", abs(f - 1000) > FREQ_TOL * 1000))
    rows, ne, _ = analyze_edges(pwm_edges(100, 0.5), 20_000_000, 30_000_000)
    checks.append(("window keeps only its edges", ne == 20 and len(rows) == 9))
    checks.append(("u_for_pin maps all four pins",
                   [u_for_pin(p) for p in ALL_PINS] == [(0.5, 0.0), (-0.5, 0.0), (0.0, 0.5), (0.0, -0.5)]))
    checks.append(("clamp expectation 70 -> 60 %", expected_pin_and_pct(0.7, 0) == (12, 60.0)
                   and expected_pin_and_pct(-0.7, 1) == (19, 60.0)))
    s = summarize({"T0": {"pass": True}, "T3": [{"pass": True}], "T4n": [{"stuck_high": False}]})
    checks.append(("no stuck HIGH in T4n makes the run fail", s["all_pass"] is False))
    s = summarize({"T0": {"pass": True}, "T3": [{"pass": True}, {"pass": False}], "T4n": [{"stuck_high": True}]})
    checks.append(("one failed trial makes the run fail", s["all_pass"] is False))
    s = summarize({"T0": {"pass": True}, "T3": [{"pass": True}], "T4n": [{"stuck_high": True}]})
    checks.append(("all good passes", s["all_pass"] is True))
    s = summarize({"T0": {"pass": True}, "T1": [], "T1_diag": {"premise_events_on_every_input": False},
                   "T3": [{"pass": True}], "T4n": [{"stuck_high": True}]})
    checks.append(("no T1 events makes the run fail", s["all_pass"] is False))
    import lgpio  # import only; no chip is opened
    checks.append(("meta: lgpio version readable", isinstance(lgpio_version(lgpio), str)))
    json.dumps({"v": lgpio_version(lgpio), "git": git_state(), "t": now_str()})
    for n, ok in checks:
        print(f"  {'OK ' if ok else 'BAD'} {n}")
    good = sum(ok for _, ok in checks)
    print(f"selftest {good}/{len(checks)}")
    return 0 if good == len(checks) else 1


def main(argv):
    if len(argv) >= 1 and argv[0] == "selftest":
        return cmd_selftest()
    if len(argv) >= 1 and argv[0] == "_child":
        cmd_child()
        return 0
    if len(argv) >= 1 and argv[0] == "_child_sup":
        cmd_child_sup()
        return 0
    if len(argv) == 3 and argv[0] == "sup" and argv[1] in SUP_MODES:
        name = argv[2]
        if any((OUT_DIR).glob(f"{name}-*")):
            print(f"{name}: files already exist in {OUT_DIR}; pick a new name (nothing is overwritten).")
            return 2
        return cmd_sup(argv[1], name)
    if len(argv) == 2 and argv[0] in ("run", "kill", "meter"):
        name = argv[1]
        if any((OUT_DIR).glob(f"{name}-*")) or (OUT_DIR / f"{name}.csv").exists():
            print(f"{name}: files already exist in {OUT_DIR}; pick a new name (nothing is overwritten).")
            return 2
        return {"run": cmd_run, "kill": cmd_kill, "meter": cmd_meter}[argv[0]](name)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
