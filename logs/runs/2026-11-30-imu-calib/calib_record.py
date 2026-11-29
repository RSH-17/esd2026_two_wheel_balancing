"""Raw recordings for the IMU calibration (no conversion, no motor, no GPIO).

Run from the repo root:
  static (3 x 60 s, robot still):  PYTHONPATH=. python3 -u <this file> static
  poses  (interactive, one rep):   PYTHONPATH=. python3 -u <this file> poses --rep 1
Every attempt is kept. attempts.jsonl holds the verdict of each one.
"""
import argparse, csv, json, math, os, statistics as st, subprocess, sys, time

from src.sensing import mpu6050_raw as m
from src.sensing.imu_monitor import FROZEN_RUN, Mpu6050Device

HERE = os.path.dirname(os.path.abspath(__file__))
RATE = 100
COLS = ("ax", "ay", "az", "temp", "gx", "gy", "gz")
# Preregistered validity limits (see the experiment record)
BLOCK_DEV = 100       # 1 s block means of ax/ay/az vs the 10 s mean [LSB]
AY_REF, AY_DEV = -330, 858  # upright ay on 2026-11-30 04:13; 858 LSB = 3 deg of side tilt
# (number, name, rough angle from raw counts [deg, + = forward], tolerance)
POSES = [(1, "upright", 0, 10), (2, "forward about 15 deg", 15, 10),
         (3, "forward about 30 deg", 30, 10), (4, "backward about 45 deg", -45, 20),
         (5, "backward about 90 deg (-X side down)", -90, 20),
         (6, "backward about 135 deg", -135, 20), (7, "upside down", 180, 20)]


def record(dev, path, seconds):
    rows, errs = [], 0
    with open(path, "x", newline="") as f:  # "x": never overwrite
        w = csv.writer(f)
        w.writerow(["t", "tick", "err", *COLS])
        t0 = time.monotonic()
        for k in range(int(RATE * seconds)):
            d = t0 + k / RATE - time.monotonic()
            if d > 0:
                time.sleep(d)
            t = time.monotonic() - t0
            try:
                s = dev.read_raw()
                v = [s.ax, s.ay, s.az, s.temp, s.gx, s.gy, s.gz]
                rows.append(v)
                w.writerow([f"{t:.6f}", k, 0, *v])
            except OSError:
                errs += 1
                w.writerow([f"{t:.6f}", k, 1, *[""] * 7])
    return rows, errs


def common_problems(path, rows, errs):
    out = []
    c = subprocess.run([sys.executable, "tools/check_log.py", path, "--rate", str(RATE)],
                       capture_output=True, text=True)
    if c.returncode:
        out.append("check_log: " + " ".join(c.stdout.split()))
    if errs:
        out.append(f"{errs} read errors")
    if any(not any(r) for r in rows):
        out.append("all-zero sample")
    run = 1
    for a, b in zip(rows, rows[1:]):
        run = run + 1 if a == b else 1
        if run >= FROZEN_RUN:
            out.append("frozen samples")
            break
    return out


def pose_problems(rows, target, tol):
    out, n = [], len(rows)
    mean = {c: st.mean(r[i] for r in rows) for i, c in enumerate(COLS)}
    for c in ("ax", "ay", "az"):
        i = COLS.index(c)
        for k in range(0, n - RATE + 1, RATE):
            dev = st.mean(r[i] for r in rows[k:k + RATE]) - mean[c]
            if abs(dev) > BLOCK_DEV:
                out.append(f"moved: {c} second {k // RATE} off by {dev:.0f} LSB")
                break
    if abs(mean["ay"] - AY_REF) > AY_DEV:
        out.append(f"side tilt: ay={mean['ay']:.0f}")
    rough = math.degrees(math.atan2(-mean["ax"], -mean["az"]))
    if abs((rough - target + 180) % 360 - 180) > tol:
        out.append(f"wrong pose: about {rough:.0f} deg, wanted {target} +/- {tol}")
    return out, mean, rough


def log_attempt(entry):
    with open(os.path.join(HERE, "attempts.jsonl"), "a") as f:
        f.write(json.dumps(entry) + "\n")


def attempt(dev, stem, seconds):
    k = 1
    while os.path.exists(os.path.join(HERE, f"{stem}-a{k}.csv")):
        k += 1
    path = os.path.join(HERE, f"{stem}-a{k}.csv")
    when = time.strftime("%Y-%m-%d %H:%M:%S")
    rows, errs = record(dev, path, seconds)
    return path, when, rows, common_problems(path, rows, errs)


def power_ok(dev):
    return dev.read_power() == 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["static", "poses"])
    p.add_argument("--rep", type=int, choices=[1, 2, 3])
    a = p.parse_args()
    if a.mode == "poses" and a.rep is None:
        p.error("poses needs --rep")
    from smbus2 import SMBus
    with SMBus(m.I2C_BUS) as bus:
        dev = Mpu6050Device(bus)
        applied = dev.configure()
        time.sleep(1.0)
        print("registers read back:", applied)
        if a.mode == "static":
            bad = 0
            for i in (1, 2, 3):
                path, when, rows, probs = attempt(dev, f"static-{i}", 60)
                if not power_ok(dev):
                    probs.append("sensor asleep")
                log_attempt({"kind": "static", "run": i, "file": os.path.basename(path), "start": when,
                             "valid": not probs, "problems": probs, "registers": applied})
                print(f"static {i}: {'VALID' if not probs else 'VOID ' + str(probs)}", flush=True)
                if probs:
                    bad = 1
                    break  # stop at the first anomaly
            return bad
        for num, name, target, tol in POSES:
            while True:
                print(f"\n[rep {a.rep}, pose {num}/7] {name}")
                if input("Hold the pose, then press Enter (q = quit): ").strip().lower() == "q":
                    return 1
                for s in (3, 2, 1):
                    print(f"  starting in {s}", flush=True)
                    time.sleep(1)
                print("  RECORDING 10 s, keep still", flush=True)
                path, when, rows, probs = attempt(dev, f"rep{a.rep}-pose{num}", 10)
                if not power_ok(dev):
                    probs.append("sensor asleep")
                entry = {"kind": "pose", "rep": a.rep, "pose": num, "file": os.path.basename(path),
                         "start": when, "registers": applied}
                if rows:
                    more, mean, rough = pose_problems(rows, target, tol)
                    probs += more
                    entry.update(mean={c: round(v, 2) for c, v in mean.items()}, rough_deg=round(rough, 1))
                log_attempt({**entry, "valid": not probs, "problems": probs})
                if not probs:
                    print(f"  VALID (about {rough:.0f} deg). You may move now.")
                    break
                print(f"  VOID (kept on disk): {probs}")
                if any(not q.startswith(("moved", "side tilt", "wrong pose")) for q in probs):
                    print("  Sensor or log problem. Stopping: report this, do not retry.")
                    return 1
                print("  Pose problem only: adjust and record this pose again.")
        print(f"\nrep {a.rep} complete")
        return 0


if __name__ == "__main__":
    sys.exit(main())
