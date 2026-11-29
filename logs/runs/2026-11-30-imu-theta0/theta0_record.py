"""Interactive theta0 recordings: frame (-X side) on a fixed plate, A then B, 3 reps.

Raw data only; no motor, no GPIO. Run from the repo root:
  PYTHONPATH=. python3 -u <this file>
Restarting skips recordings that are already valid. Every attempt is kept.
"""
import json, os, statistics as st, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "2026-11-30-imu-calib"))
import calib_record as cr  # recording and common validity checks, reused unchanged

from src.sensing import mpu6050_raw as m
from src.sensing.imu_calib import ImuCalib, accel_theta_deg
from src.sensing.imu_monitor import Mpu6050Device

cr.HERE = HERE  # write attempts and CSV files here, not into the calib folder

# 7-pose result (imu-calib record). theta0 = 0 and the gyro/tau values are
# placeholders: they do not affect the accelerometer angle before theta0.
CAL = ImuCalib(0.0, 0.0, 131.0, 405.2, -1215.6, 16561.5, 16559.8, 1.0, "theta0 measurement only")
SEQ = [(r, d) for r in (1, 2, 3) for d in ("A", "B")]
BLOCK_DEV = 30            # 1 s block means vs the 10 s mean [LSB], hands off
TARGET, TOL = -90.0, 5.0  # calibrated angle before theta0 [deg]


def position_problems(rows):
    """Returns (problems, 10 s means, calibrated angle before theta0)."""
    out = []
    mean = {c: st.mean(r[i] for r in rows) for i, c in enumerate(cr.COLS)}
    for c in ("ax", "ay", "az"):
        i = cr.COLS.index(c)
        dev = max((st.mean(r[i] for r in rows[k:k + cr.RATE]) - mean[c]
                   for k in range(0, len(rows) - cr.RATE + 1, cr.RATE)), key=abs)
        if abs(dev) > BLOCK_DEV:
            out.append(f"moved: {c} block off by {dev:.0f} LSB")
    if abs(mean["ay"] - cr.AY_REF) > cr.AY_DEV:
        out.append(f"side tilt: ay={mean['ay']:.0f}")
    angle = accel_theta_deg(mean["ax"], mean["az"], CAL)
    if abs(angle - TARGET) > TOL:
        out.append(f"wrong pose: {angle:.1f} deg, wanted {TARGET:.0f} +/- {TOL:.0f}")
    return out, mean, angle


def done():
    path = os.path.join(HERE, "attempts.jsonl")
    if not os.path.exists(path):
        return set(), False
    with open(path) as f:
        E = [json.loads(x) for x in f]
    pose_only = ("moved", "side tilt", "wrong pose")
    blocked = any(not q.startswith(pose_only) for e in E for q in e["problems"])
    return {(e["rep"], e["dir"]) for e in E if e["valid"]}, blocked


def main():
    have, blocked = done()
    if blocked:
        print("An earlier attempt had a sensor or log problem. Stopping: report it, do not retry.")
        return 1
    todo = [x for x in SEQ if x not in have]
    print(f"{len(have)}/6 valid so far; to do: {todo}")
    if not todo:
        return 0
    from smbus2 import SMBus
    with SMBus(m.I2C_BUS) as bus:
        dev = Mpu6050Device(bus)
        applied = dev.configure()
        time.sleep(1.0)
        print("registers read back:", applied)
        for rep, d in todo:
            while True:
                print(f"\n[rep {rep}/3, direction {d}] frame (-X side) flat on the plate, hands off")
                if d == "A":
                    print("  Unwind the power cable first. Put the robot on the A marks.")
                else:
                    print("  Turn the robot 180 deg on the plate (do not flip it) onto the B marks.")
                ans = input(f"Type {d} and press Enter when only the frame touches (q = quit): ").strip().upper()
                if ans == "Q":
                    return 1
                if ans != d:
                    print(f"  Got {ans!r}, expected {d}. Nothing recorded.")
                    continue
                for s in (3, 2, 1):
                    print(f"  starting in {s}", flush=True)
                    time.sleep(1)
                print("  RECORDING 10 s, hands off", flush=True)
                path, when, rows, probs = cr.attempt(dev, f"rep{rep}-{d}", 10)
                if not cr.power_ok(dev):
                    probs.append("sensor asleep")
                entry = {"rep": rep, "dir": d, "file": os.path.basename(path), "start": when,
                         "registers": applied}
                if rows:
                    more, mean, _ = position_problems(rows)
                    probs += more
                    entry["mean"] = {c: round(v, 2) for c, v in mean.items()}
                cr.log_attempt({**entry, "valid": not probs, "problems": probs})
                if not probs:
                    print("  VALID. You may move the robot now (never the plate).")
                    break
                print(f"  VOID (kept on disk): {probs}")
                if any(not q.startswith(("moved", "side tilt", "wrong pose")) for q in probs):
                    print("  Sensor or log problem. Stopping: report this, do not retry.")
                    return 1
                print("  Position problem only: settle the robot and record this direction again.")
        print("\nall 6 recordings complete")
        return 0


if __name__ == "__main__":
    sys.exit(main())
