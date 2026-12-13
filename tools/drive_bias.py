#!/usr/bin/env python3
"""Drive bias in balance runs (pi_loop --drive lgpio): the mean command while
the robot stands untouched, and the integral left after each disturbance.

e = theta - theta_ref (theta_ref from the -meta.json controller), ARMED rows only.

quiet (default)  1 s blocks counted from the first ARMED tick; a block is quiet
                 when it has >= 190 ARMED rows and max |e| < 2 deg. Reports per
                 run: n blocks, mean u_l (mean of block means) +- pstdev, blocks
                 with u < 0, mean u_i, mean e, vbat_before and the gains.
--after          for each disturbance (first tick with |e| >= 3 deg after a tick
                 below 3), its sign = the largest |e| within 0.3 s; keeps it
                 when the window 2-4 s after the start has >= 390 ARMED rows
                 with |e| < 3 deg, and reports mean u_i and u_l there, then the
                 summary by sign.

Runs without a -meta.json, without a controller or not on LgpioDrive are
skipped (open-loop and bench logs).

Usage: python3 tools/drive_bias.py <run>.csv ... [--after]
B20 positive control: b20-0 n=16 u=-0.120, b20-1 n=20 u=-0.064 (quiet).
"""
import argparse
import csv
import json
import os
import statistics as st

RATE = 200


def load(path):
    """(meta controller, rows) with rows[i] = (t, e, u, u_i, v_hat) or None if not ARMED."""
    mp = path[:-4] + "-meta.json"
    if not os.path.exists(mp):
        return None, None
    meta = json.load(open(mp))
    ap = meta.get("applied") or {}
    c = ap.get("controller")
    if not c or ap.get("drive") != "LgpioDrive":
        return None, None
    ref = c.get("theta_ref") or 0.0
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f):
            if r.get("state") != "ARMED" or not r.get("theta_deg"):
                rows.append(None)
                continue
            num = lambda k: float(r[k]) if r.get(k) else None
            rows.append((float(r["t"]), float(r["theta_deg"]) - ref, float(r["u_l"]),
                         num("u_i"), num("v_hat")))
    c = dict(c, vbat=(meta.get("start") or {}).get("vbat_before"))
    return c, rows


def quiet(c, rows):
    armed = [x for x in rows if x]
    if not armed:
        return None
    t0, blocks = armed[0][0], {}
    for x in armed:
        blocks.setdefault(int((x[0] - t0) // 1), []).append(x)
    q = [b for b in blocks.values() if len(b) >= 190 and max(abs(x[1]) for x in b) < 2]
    if not q:
        return {"n": 0}
    mu = [st.mean(x[2] for x in b) for b in q]
    ui = [st.mean(x[3] for x in b) for b in q if b[0][3] is not None]
    return {"n": len(q), "u": st.mean(mu), "u_sd": st.pstdev(mu), "neg": sum(v < 0 for v in mu),
            "ui": st.mean(ui) if ui else None, "e": st.mean(st.mean(x[1] for x in b) for b in q)}


def after(rows):
    out, i = [], 0
    while i < len(rows):
        x = rows[i]
        if x and abs(x[1]) >= 3 and (i == 0 or rows[i - 1] is None or abs(rows[i - 1][1]) < 3):
            seg = [y for y in rows[i:i + int(0.3 * RATE)] if y]
            peak = max(seg, key=lambda y: abs(y[1]))[1]
            w = [y for y in rows[i + 2 * RATE:i + 4 * RATE] if y]
            if len(w) >= 390 and max(abs(y[1]) for y in w) < 3 and w[0][3] is not None:
                out.append((x[0], peak, st.mean(y[3] for y in w), st.mean(y[2] for y in w)))
            i += 2 * RATE
        else:
            i += 1
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("csv", nargs="+")
    p.add_argument("--after", action="store_true", help="integral left 2-4 s after each disturbance")
    a = p.parse_args()
    events = []
    for path in sorted(a.csv):
        c, rows = load(path)
        if c is None:
            continue
        name = os.path.join(os.path.basename(os.path.dirname(path)), os.path.basename(path))
        if a.after:
            for t, peak, ui, u in after(rows):
                events.append((peak, ui, u))
                print(f"{name:50s} t={t:7.1f} peak {peak:+6.1f}  u_i(2-4s) {ui:+.3f}  u {u:+.3f}")
            continue
        r = quiet(c, rows)
        if r is None or r["n"] == 0:
            print(f"{name:50s} n=0")
            continue
        ui = f"{r['ui']:+.3f}" if r["ui"] is not None else "  -   "
        print(f"{name:50s} n={r['n']:3d} u={r['u']:+.3f}±{r['u_sd']:.3f} neg={r['neg']:3d} ui={ui} "
              f"e={r['e']:+.2f} V={c['vbat']} kp={c.get('kp')} ki={c.get('ki')} kv={c.get('kv', 0)} "
              f"ref={c.get('theta_ref')} md={c.get('max_duty')}")
    if a.after:
        for s, label in ((1, "+"), (-1, "-")):
            g = [e for e in events if e[0] * s > 0]
            if g:
                print(f"{label} n={len(g)}  u_i mean {st.mean(e[1] for e in g):+.3f} "
                      f"(neg {sum(e[1] < 0 for e in g)})  u mean {st.mean(e[2] for e in g):+.3f}")


if __name__ == "__main__":
    main()
