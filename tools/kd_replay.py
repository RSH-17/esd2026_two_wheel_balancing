"""Open-loop replay of one release trial with another Kd (prediction only, no hardware).

Feeds the logged theta_deg and gyro_dps from the arm row on into
src.control.balance_core.PDController (reset at arm, the gains of the run's
meta), once with the run's own Kd and once with --kd. The plant trajectory is
the logged one, so the result is the command the controller would have asked
for on that trajectory, not what the robot would have done.

Positive control first: the replay with the run's own Kd must reproduce the
logged u_l, u_i, v_hat and theta_ref_eff (4 fields per row) to --tol, or the
script exits 1 (AGENTS.md 5-4).

usage: python3 tools/kd_replay.py <csv> --trial K --kd 0.0025 [--until 0.6]
"""
import argparse
import csv
import json
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import smbus2  # noqa: F401  (the Pi has it; a laptop may not)
except ImportError:  # no I2C here: balance_core imports it only through imu_monitor
    stub = types.ModuleType("smbus2")
    stub.SMBus = None
    sys.modules["smbus2"] = stub

from src.control.balance_core import PDController  # noqa: E402


def f(x):
    return float(x) if x not in ("", None) else float("nan")


def replay(rows, c, kd):
    pd = PDController(c["kp"], kd, c["max_duty"], c["theta_ref"], c["ki"],
                      1.0 / c["i_dt_s"], c["kv"], c["tau_m"], c["i_max"])
    pd.reset()
    out = []
    for r in rows:
        u, _ = pd(f(r["theta_deg"]), f(r["gyro_dps"]))
        out.append((u, pd.u_i, pd.v_hat, pd.theta_ref_eff))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--trial", type=int, required=True, help="1-based arm event index")
    ap.add_argument("--kd", type=float, required=True)
    ap.add_argument("--until", type=float, default=0.6, help="seconds after arm")
    ap.add_argument("--tol", type=float, default=1e-4)
    a = ap.parse_args()
    with open(a.csv[:-4] + "-meta.json") as fh:
        c = json.load(fh)["applied"]["controller"]
    with open(a.csv) as fh:
        rows = list(csv.DictReader(fh))
    i0 = [i for i, r in enumerate(rows) if r["event"] == "arm"][a.trial - 1]
    t0 = f(rows[i0]["t"])
    seg = []
    for r in rows[i0:]:
        if f(r["t"]) - t0 > a.until or r["theta_deg"] == "":
            break
        seg.append(r)
    base = replay(seg, c, c["kd"])
    worst = 0.0
    for r, b in zip(seg, base):
        for k, v in zip(("u_l", "u_i", "v_hat", "theta_ref_eff"), b):
            worst = max(worst, abs(f(r[k]) - v))
    print(f"trial {a.trial}  arm t={t0:.3f}  rows {len(seg)}  run kd {c['kd']}  replay kd {a.kd}")
    print(f"positive control: run-kd replay vs log, 4 fields x {len(seg)} rows, "
          f"max |diff| {worst:.2e} (tol {a.tol})")
    if worst > a.tol:
        print("FAIL: replay does not reproduce the log")
        sys.exit(1)
    new = replay(seg, c, a.kd)
    if all(abs(x[0] - y[0]) < 1e-12 for x, y in zip(base, new)) and a.kd != c["kd"]:
        print("FAIL: another kd gave the same command (kd not applied)")
        sys.exit(1)
    lim = c["max_duty"]
    side = -1 if f(seg[0]["theta_deg"]) - c["theta_ref"] < 0 else 1

    def sat_end(us):
        return next((i for i, x in enumerate(us) if side * x[0] < lim - 0.001), None)

    dt = c["i_dt_s"]
    cross = next((i for i, r in enumerate(seg)
                  if side * (f(r["theta_deg"]) - c["theta_ref"]) < 0), None)
    t = [f(r["t"]) - t0 for r in seg]
    sb, sn = sat_end(base), sat_end(new)
    print(f"saturation end: run kd {t[sb]:.3f} s   kd {a.kd} {t[sn]:.3f} s")
    if cross is not None:
        # side * u > 0 = drive toward the release side (wheels under the body)
        d1 = sum(side * (y[0] - x[0]) for x, y in zip(base[:cross], new[:cross])) * dt
        print(f"zero crossing {t[cross]:.3f} s (logged trajectory)")
        print(f"arm -> crossing: integral of (u_new - u_run), release-side sign: {d1:+.4f} duty s"
              f"  (< 0 = less drive toward the release side = less catch)")
        gmin = min(range(cross, len(seg)), key=lambda i: side * -f(seg[i]["gyro_dps"]))
        d2 = sum(side * (y[0] - x[0]) for x, y in zip(base[cross:], new[cross:])) * dt
        print(f"crossing -> {t[-1]:.3f} s: integral of (u_new - u_run), release-side sign: "
              f"{d2:+.4f} duty s  (> 0 = more drive toward the release side)")
        print("   t      e    gyro   u_run   u_new  D term")
        marks = sorted({0, sb, sn, cross, gmin} | set(range(0, len(seg), 10)))
        for i in marks:
            e = f(seg[i]["theta_deg"]) - c["theta_ref"]
            g = f(seg[i]["gyro_dps"])
            tag = {sb: " sat end (run)", sn: " sat end (new)", cross: " crossing",
                   gmin: " swing gyro peak"}.get(i, "")
            print(f"{t[i]:6.3f} {e:6.2f} {g:7.1f} {base[i][0]:7.3f} {new[i][0]:7.3f} "
                  f"{a.kd * g:+7.3f}{tag}")


if __name__ == "__main__":
    main()
