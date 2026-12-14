"""Print the time course of one release trial: every N ticks after its arm event.

Columns: time after arm, e = theta - theta_ref (base), gyro, u_l, u_i, v_hat,
theta_ref_eff, fault. Read-only, for the chronology of a single trial (AGENTS.md 5-1).

usage: python3 tools/trial_trace.py <csv> --trial K [--every 20] [--until 3.0]
"""
import argparse
import csv
import json


def f(x):
    return float(x) if x not in ("", None) else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--trial", type=int, required=True, help="1-based arm event index")
    ap.add_argument("--every", type=int, default=20)
    ap.add_argument("--until", type=float, default=3.0, help="seconds after arm")
    a = ap.parse_args()
    with open(a.csv[:-4] + "-meta.json") as fh:
        ref = json.load(fh)["applied"]["controller"]["theta_ref"]
    with open(a.csv) as fh:
        rows = list(csv.DictReader(fh))
    arms = [i for i, r in enumerate(rows) if r["event"] == "arm"]
    i0 = arms[a.trial - 1]
    t0 = f(rows[i0]["t"])
    print(f"trial {a.trial}  arm t={t0:.3f}  theta_ref={ref}")
    print("t_after      e   gyro    u_l     u_i   v_hat ref_eff fault")
    for r in rows[i0::a.every]:
        t = f(r["t"]) - t0
        if t > a.until or r["theta_deg"] == "":
            break
        print(f"{t:7.2f} {f(r['theta_deg']) - ref:6.2f} {f(r['gyro_dps']):6.1f} "
              f"{f(r['u_l']):6.2f} {f(r['u_i']):7.3f} {f(r['v_hat']):7.3f} "
              f"{f(r['theta_ref_eff']):7.2f} {r['fault']}")


if __name__ == "__main__":
    main()
