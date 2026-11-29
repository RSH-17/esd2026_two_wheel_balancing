"""theta0 from A/B pairs: theta0 = mean(A, B) + 90, plate tilt = (A - B) / 2.

Run from the repo root:  PYTHONPATH=. python3 <this file>            real data
                         PYTHONPATH=. python3 <this file> selftest   known-answer check
"""
import json, math, os, statistics as st, sys

from src.sensing.imu_calib import accel_theta_deg
from theta0_record import CAL, HERE, SEQ

SD_LIMIT = 0.2  # deg, sample sd over 3 reps (approved)


def analyse(angles):
    """angles: {(rep, dir): calibrated angle before theta0 [deg]}, exactly the six in SEQ."""
    if sorted(angles) != sorted(SEQ):
        raise ValueError(f"need exactly {SEQ}, have {sorted(angles)}")
    t0 = [(angles[(r, "A")] + angles[(r, "B")]) / 2 + 90 for r in (1, 2, 3)]
    plate = [(angles[(r, "A")] - angles[(r, "B")]) / 2 for r in (1, 2, 3)]
    return st.stdev(t0) <= SD_LIMIT, t0, plate


def raw(theta, theta0):
    a = math.radians(theta + theta0)
    return CAL.ax_offset_lsb - CAL.ax_lsb_per_g * math.sin(a), CAL.az_offset_lsb - CAL.az_lsb_per_g * math.cos(a)


def selftest():
    def case(t0s, plate):
        out = {}
        for r, t0 in zip((1, 2, 3), t0s):
            out[(r, "A")] = accel_theta_deg(*raw(-90 + plate, t0), CAL)
            out[(r, "B")] = accel_theta_deg(*raw(-90 - plate, t0), CAL)
        return out

    checks = []
    for t0, plate in ((1.0, 0.4), (-2.5, -1.5), (0.0, 0.0)):
        ok, got, pl = analyse(case([t0] * 3, plate))
        checks.append((f"theta0={t0}, plate={plate} recovered",
                       ok and all(abs(g - t0) < 1e-6 for g in got) and all(abs(p - plate) < 1e-6 for p in pl)))
    checks.append(("theta0 changing by 0.5 deg between reps rejected", not analyse(case([0.5, 1.0, 1.5], 0.4))[0]))
    c = case([1.0] * 3, 0.4)
    del c[(2, "B")]
    try:
        analyse(c)
        refused = False
    except ValueError:
        refused = True
    checks.append(("missing recording refused", refused))
    for name, ok in checks:
        print("OK " if ok else "BAD", name)
    return 0 if all(ok for _, ok in checks) else 1


def main():
    if sys.argv[1:] == ["selftest"]:
        return selftest()
    with open(os.path.join(HERE, "attempts.jsonl")) as f:
        E = [json.loads(x) for x in f]
    print("attempts:", len(E), "void:", sum(not e["valid"] for e in E))
    angles = {}
    for e in E:
        if e["valid"]:
            key = (e["rep"], e["dir"])
            if key in angles:
                print("STOP: more than one valid recording of", key)
                return 1
            angles[key] = accel_theta_deg(e["mean"]["ax"], e["mean"]["az"], CAL)
    try:
        ok, t0, plate = analyse(angles)
    except ValueError as err:
        print("STOP:", err)
        return 1
    for r in (1, 2, 3):
        print(f"rep{r} A={angles[(r, 'A')]:.3f} B={angles[(r, 'B')]:.3f} -> "
              f"theta0={t0[r - 1]:+.3f} deg, plate tilt={plate[r - 1]:+.3f} deg")
    print(f"plate tilt mean={st.mean(plate):+.3f} sd={st.stdev(plate):.3f} deg (reported, not judged)")
    print(f"theta0 mean={st.mean(t0):+.3f} sd={st.stdev(t0):.3f} deg (limit {SD_LIMIT}) -> {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
