"""Provisional complementary filter time constant from existing rest logs.

Picks the largest candidate tau that meets both limits:
  bias : 3 * (largest |gy mean - calibration bias|) / 131 * tau <= 0.1 deg
  noise: sd of theta after the first 10 s <= 0.05 deg in all three static runs
Run from the repo root:  PYTHONPATH=. python3 <this file>            real data
                         PYTHONPATH=. python3 <this file> selftest   known-answer check
"""
import csv, math, random, statistics as st, sys

from src.control.complementary import ComplementaryFilter
from src.sensing.imu_calib import ImuCalib, accel_theta_deg, gyro_theta_rate_dps

TAUS = (0.25, 0.5, 1.0, 2.0)
BIAS, THETA0, GYRO = -20.27, 0.803, 131.0
MARGIN, BIAS_LIMIT, NOISE_LIMIT, SKIP_S = 3.0, 0.1, 0.05, 10.0
R = "logs/runs/"
STATIC = [f"{R}2026-11-30-imu-calib/static-{i}-a1.csv" for i in (1, 2, 3)]
# Rest data NOT used for the bias: (file, start s, end s)
CHECK = ([(R + "2026-11-30-imu-tilt-sign/tilt_sign.csv", 1.0, 18.0)]
         + [(f"{R}2026-11-30-imu-calib/rep{i}-pose1-a1.csv", 0.0, 10.0) for i in (1, 2, 3)]
         + [(f"{R}2026-11-30-imu-theta0/rep{i}-{d}-a1.csv", 0.0, 10.0) for i in (1, 2, 3) for d in "AB"])


def cal(tau):
    return ImuCalib(THETA0, BIAS, GYRO, 405.2, -1215.6, 16561.5, 16559.8, tau, "tau selection only")


def load(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    if any(r["err"] != "0" for r in rows):
        raise ValueError(f"{path}: read errors")
    return [(float(r["t"]), int(r["ax"]), int(r["az"]), int(r["gy"])) for r in rows]


def theta_sd(rows, tau):
    c, f, prev, out = cal(tau), ComplementaryFilter(tau), None, []
    for t, ax, az, gy in rows:
        theta = f.update(accel_theta_deg(ax, az, c), gyro_theta_rate_dps(gy, c), 0.0 if prev is None else t - prev)
        prev = t
        if t - rows[0][0] >= SKIP_S:
            out.append(theta)
    return st.stdev(out)


def select(bias_means, static_runs):
    worst = max(abs(b - BIAS) for b in bias_means)
    table, chosen = [], None
    for tau in TAUS:
        err = MARGIN * worst / GYRO * tau
        sds = [theta_sd(r, tau) for r in static_runs]
        ok = err <= BIAS_LIMIT and all(s <= NOISE_LIMIT for s in sds)
        table.append((tau, err, sds, ok))
        if ok:
            chosen = tau
    return worst, table, chosen


def synth(noise=1.0, n=3000, seed=4):
    """Still sensor at 100 Hz with roughly the recorded noise times `noise`."""
    rng, c = random.Random(seed), cal(1.0)
    a = math.radians(THETA0)
    return [(k / 100, c.ax_offset_lsb - c.ax_lsb_per_g * math.sin(a) + rng.gauss(0, 56 * noise),
             c.az_offset_lsb - c.az_lsb_per_g * math.cos(a) + rng.gauss(0, 75 * noise),
             BIAS + rng.gauss(0, 12.5 * noise)) for k in range(n)]


def selftest():
    lsb = lambda tau: BIAS_LIMIT / tau * GYRO / MARGIN  # bias difference that just reaches the limit at tau
    quiet = [synth()]
    checks = [
        ("no bias difference picks 2.0", select([BIAS], quiet)[2] == 2.0),
        ("bias limit between 0.5 and 1.0 picks 0.5", select([BIAS, BIAS - lsb(0.75)], quiet)[2] == 0.5),
        ("same difference with the other sign picks 0.5", select([BIAS + lsb(0.75)], quiet)[2] == 0.5),
        ("too large a bias difference picks nothing", select([BIAS + 1.1 * lsb(0.25)], quiet)[2] is None),
        ("20x noise picks nothing", select([BIAS], [synth(20.0)])[2] is None),
        ("one noisy run out of three is enough to reject", select([BIAS], [synth(), synth(), synth(20.0)])[2] is None),
    ]
    still = [(k / 100, *synth(0.0, 1)[0][1:]) for k in range(1500)]
    checks.append(("noise-free sensor gives sd 0", theta_sd(still, 1.0) < 1e-9))
    for name, ok in checks:
        print("OK " if ok else "BAD", name)
    return 0 if all(ok for _, ok in checks) else 1


def main():
    if sys.argv[1:] == ["selftest"]:
        return selftest()
    means = []
    for path, a, b in CHECK:
        rows = load(path)
        gy = [r[3] for r in rows if a <= r[0] < b]
        means.append(st.mean(gy))
        print(f"{path.split('runs/')[1]:48s} n={len(gy):5d} gy mean={means[-1]:7.2f} difference={means[-1] - BIAS:+.2f} LSB")
    worst, table, chosen = select(means, [load(p) for p in STATIC])
    print(f"largest |difference| = {worst:.2f} LSB ({worst / GYRO:.4f} dps), n={len(means)} recordings")
    for tau, err, sds, ok in table:
        print(f"tau={tau:4.2f} s  bias error x{MARGIN:.0f}={err:.4f} deg (limit {BIAS_LIMIT})  "
              f"theta sd={[round(s, 4) for s in sds]} deg (limit {NOISE_LIMIT})  {'OK' if ok else 'no'}")
    print("provisional tau:", f"{chosen} s" if chosen else "NONE -> STOP and report")
    return 0 if chosen else 1


if __name__ == "__main__":
    sys.exit(main())
