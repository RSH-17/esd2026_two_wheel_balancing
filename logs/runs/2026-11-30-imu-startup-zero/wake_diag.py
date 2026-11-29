import csv, sys, time
from smbus2 import SMBus
from src.sensing import mpu6050_raw as m

N, WIN, SLEEP = 10, 0.2, 0x40
out = sys.argv[1]
summary = []
with SMBus(m.I2C_BUS) as bus, open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["cond", "rep", "i", "t_start_ms", "t_end_ms", "err", "ax", "ay", "az", "temp", "gx", "gy", "gz"])
    who = m.check_who_am_i(bus)
    print(f"WHO_AM_I=0x{who:02X}")
    if who != m.WHO_AM_I_EXPECTED:
        sys.exit("ABORT: WHO_AM_I mismatch")
    try:
        for cond in ("sleep", "control"):
            if cond == "control":
                m.wake_up(bus)
                time.sleep(0.5)
            for rep in range(N):
                if cond == "sleep":
                    bus.write_byte_data(m.MPU6050_ADDR, m.REG_PWR_MGMT_1, SLEEP)
                time.sleep(0.2)
                pre = bus.read_byte_data(m.MPU6050_ADDR, m.REG_PWR_MGMT_1)
                m.wake_up(bus)
                t0 = time.monotonic_ns()  # right after the wake write returns
                rows = []
                while time.monotonic_ns() - t0 < WIN * 1e9:
                    a = time.monotonic_ns()
                    try:
                        s = m.read_raw(bus)
                        v, err = [s.ax, s.ay, s.az, s.temp, s.gx, s.gy, s.gz], 0
                    except OSError:
                        v, err = None, 1
                    rows.append(((a - t0) / 1e6, (time.monotonic_ns() - t0) / 1e6, err, v))
                post = bus.read_byte_data(m.MPU6050_ADDR, m.REG_PWR_MGMT_1)
                for i, (a, b, err, v) in enumerate(rows):
                    w.writerow([cond, rep, i, f"{a:.3f}", f"{b:.3f}", err, *(v or [""] * 7)])
                ok = [r for r in rows if r[3] is not None]
                zero = [not any(r[3]) for r in ok]
                lead = zero.index(False) if False in zero else len(zero)
                later = sum(zero[lead:])
                first = ok[lead] if lead < len(ok) else None
                last_zero = ok[lead - 1] if lead else None
                nerr = len(rows) - len(ok)
                summary.append((cond, pre, lead, later, nerr, first))
                print(f"{cond:7s} rep={rep} pre=0x{pre:02X} post=0x{post:02X} n={len(rows)} err={nerr} "
                      f"lead_zero={lead} later_zero={later} "
                      f"last_zero_start_ms={'-' if not last_zero else round(last_zero[0], 2)} "
                      f"first_nonzero_start_ms={'-' if not first else round(first[0], 2)} "
                      f"end_ms={'-' if not first else round(first[1], 2)} "
                      f"first={first[3] if first else None} final={ok[-1][3] if ok else None}")
    finally:
        m.wake_up(bus)  # always leave the sensor awake
        print(f"restored PWR_MGMT_1=0x{bus.read_byte_data(m.MPU6050_ADDR, m.REG_PWR_MGMT_1):02X}")
sl = [r for r in summary if r[0] == "sleep"]
ct = [r for r in summary if r[0] == "control"]
print("premise sleep pre==0x40:", sum(r[1] == 0x40 for r in sl), "/", len(sl),
      "| control pre==0x00:", sum(r[1] == 0 for r in ct), "/", len(ct))
print("sleep reps zero->nonzero, no later zero:", sum(r[2] > 0 and r[5] is not None and r[3] == 0 for r in sl), "/", len(sl))
print("control reps with any zero:", sum(r[2] + r[3] > 0 for r in ct), "/", len(ct), "| read errors:", sum(r[4] for r in summary))
