"""Calibrated accelerometer angle change vs gyro angle change (nominal scale).

Same windows and integration as the committed tilt_analyze.py; only the
accelerometer calibration and the 3 % limit are new.
Run from the repo root:  PYTHONPATH=. python3 <this file>            real data
                         PYTHONPATH=. python3 <this file> selftest   known-answer check
"""
import csv, math, statistics as st, sys

from src.sensing.imu_calib import ImuCalib, accel_theta_deg, gyro_theta_rate_dps

LOG = "logs/runs/2026-11-30-imu-tilt-sign/tilt_sign.csv"
OX, OZ, SX, SZ = 405.2, -1215.6, 16561.5, 16559.8  # 7-pose result, imu-calib record
GYRO = 131.0    # nominal LSB per deg/s, the value under test
LIMIT = 0.03
BIAS_WIN = (1, 18)
REPS = [((10, 18), (29, 32), (41, 44)), ((41, 44), (51, 52.8), (59, 60)), ((59, 60), (67, 69.8), (76, 80))]


def analyse(R, verbose=True):
    win = lambda w: [r for r in R if w[0] <= r["t"] < w[1]]
    mean = lambda v, c: st.mean(r[c] for r in v)
    bias = mean(win(BIAS_WIN), "gy")
    # theta0 and tau do not affect an angle change; placeholders only
    c = ImuCalib(0.0, bias, GYRO, OX, OZ, SX, SZ, 1.0, "gyro comparison only")
    angle = lambda w: accel_theta_deg(mean(win(w), "ax"), mean(win(w), "az"), c)
    mid = lambda w: (w[0] + w[1]) / 2

    def integ(a, b):
        v = win((mid(a), mid(b)))
        return sum((gyro_theta_rate_dps(p["gy"], c) + gyro_theta_rate_dps(q["gy"], c)) / 2
                   * (q["t"] - p["t"]) for p, q in zip(v, v[1:]))

    out = []
    for i, (u, h, e) in enumerate(REPS, 1):
        for name, a, b in (("forward", u, h), ("return", h, e)):
            acc, gyr = angle(b) - angle(a), integ(a, b)
            rel = (gyr - acc) / acc
            out.append((i, name, acc, gyr, rel))
            if verbose:
                print(f"rep{i} {name:7s} accel={acc:+7.3f} gyro={gyr:+7.3f} diff={gyr - acc:+6.3f} deg ({100 * rel:+.2f} %)")
    ok = len(out) == 6 and all(abs(o[4]) <= LIMIT for o in out)
    return ok, bias, out


def synth(gyro_scale=1.0, sign=1.0):
    """15 deg tilts that fit the windows, seen by a sensor with the fitted accel errors."""
    moves = [(19, 28, 0, 15), (33, 40, 15, 0), (45, 50.5, 0, 15), (53, 58, 15, 0), (61, 66.5, 0, 15), (70, 74, 15, 0)]

    def state(t):
        th = rate = 0.0
        for a, b, p, q in moves:
            if t >= b:
                th = q
            elif t >= a:
                return p + (q - p) * (t - a) / (b - a), (q - p) / (b - a)
        return th, rate

    R = []
    for k in range(9000):
        t = k / 100
        th, rate = state(t)
        a = math.radians(th)
        R.append({"t": t, "ax": OX - SX * math.sin(a), "az": OZ - SZ * math.cos(a),
                  "gy": -22.0 - sign * rate * GYRO * gyro_scale})
    return R


def selftest():
    good = analyse(synth(), False)
    cases = [("exact sensor accepted", good[0] and max(abs(o[4]) for o in good[2]) < 0.005),
             ("gyro 5 % high rejected", not analyse(synth(1.05), False)[0]),
             ("gyro 5 % low rejected", not analyse(synth(0.95), False)[0]),
             ("gyro sign flipped rejected", not analyse(synth(1.0, -1.0), False)[0])]
    for name, ok in cases:
        print("OK " if ok else "BAD", name)
    print("exact sensor, worst relative error:", f"{100 * max(abs(o[4]) for o in good[2]):.3f} %")
    return 0 if all(ok for _, ok in cases) else 1


def main():
    if sys.argv[1:] == ["selftest"]:
        return selftest()
    with open(LOG) as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 9000 or any(r["err"] != "0" for r in rows):
        print("STOP: unexpected log contents")
        return 1
    ok, bias, out = analyse([{k: float(v) for k, v in r.items()} for r in rows])
    print(f"gy bias from this log, {BIAS_WIN[0]}-{BIAS_WIN[1]} s: {bias:.2f} LSB")
    for name in ("forward", "return"):
        rel = [100 * o[4] for o in out if o[1] == name]
        print(f"{name}: gyro vs accel {st.mean(rel):+.2f} +/- {st.stdev(rel):.2f} % (n={len(rel)})")
    print(f"largest |difference| = {100 * max(abs(o[4]) for o in out):.2f} % (limit {100 * LIMIT:.0f} %) -> {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
