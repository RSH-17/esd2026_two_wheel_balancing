import csv, sys, time
from smbus2 import SMBus
from src.sensing import mpu6050_raw as m

N, WIN, RESET = 10, 0.2, 0x80
CFG = (0x19, 0x1A, 0x1B, 0x1C)
res = []
with SMBus(m.I2C_BUS) as bus, open(sys.argv[1], "w", newline="") as f:
    rd = lambda r: bus.read_byte_data(m.MPU6050_ADDR, r)
    w = csv.writer(f)
    w.writerow(["rep", "cond", "i", "t_start_ms", "t_end_ms", "err", "ax", "ay", "az", "temp", "gx", "gy", "gz"])
    if m.check_who_am_i(bus) != m.WHO_AM_I_EXPECTED:
        sys.exit("ABORT: WHO_AM_I mismatch")
    print("before any write: PWR_MGMT_1=0x%02X cfg=%s" % (rd(m.REG_PWR_MGMT_1), [hex(rd(r)) for r in CFG]))
    try:
        for rep in range(N):
            for cond in ("reset", "control"):
                m.wake_up(bus)
                time.sleep(0.5)  # same awake settling time before both conditions
                if cond == "reset":
                    bus.write_byte_data(m.MPU6050_ADDR, m.REG_PWR_MGMT_1, RESET)
                time.sleep(0.2)
                pre, cfg = rd(m.REG_PWR_MGMT_1), [rd(r) for r in CFG]
                m.wake_up(bus)
                t0 = time.monotonic_ns()
                rows = []
                while time.monotonic_ns() - t0 < WIN * 1e9:
                    a = time.monotonic_ns()
                    try:
                        s = m.read_raw(bus)
                        v, err = [s.ax, s.ay, s.az, s.temp, s.gx, s.gy, s.gz], 0
                    except OSError:
                        v, err = None, 1
                    rows.append(((a - t0) / 1e6, (time.monotonic_ns() - t0) / 1e6, err, v))
                post = rd(m.REG_PWR_MGMT_1)
                for i, (a, b, err, v) in enumerate(rows):
                    w.writerow([rep, cond, i, f"{a:.3f}", f"{b:.3f}", err, *(v or [""] * 7)])
                ok = [r for r in rows if r[3] is not None]
                zero = [not any(r[3]) for r in ok]
                lead = zero.index(False) if False in zero else len(zero)
                later = sum(zero[lead:])
                first = ok[lead] if lead < len(ok) else None
                nerr = len(rows) - len(ok)
                reg_ok = pre == (0x40 if cond == "reset" else 0) and not any(cfg) and post == 0
                res.append((cond, reg_ok, lead, later, nerr, first, len(rows)))
                print(f"rep={rep} {cond:7s} pre=0x{pre:02X} cfg={cfg} post=0x{post:02X} n={len(rows)} err={nerr} "
                      f"lead_zero={lead} later_zero={later} first_nonzero_start_ms={'-' if not first else round(first[0], 2)} "
                      f"first={first[3] if first else None} final={ok[-1][3] if ok else None}")
    finally:
        m.wake_up(bus)
        print(f"restored PWR_MGMT_1=0x{rd(m.REG_PWR_MGMT_1):02X}")
R = [r for r in res if r[0] == "reset"]; C = [r for r in res if r[0] == "control"]
a = sum(r[2] > 0 and r[5] is not None and r[3] == 0 for r in R)
b = sum(r[2] + r[3] > 0 for r in C)
regs = sum(r[1] for r in res); errs = sum(r[4] for r in res)
print(f"reset zero->nonzero, no later zero: {a}/{len(R)} | control with any zero: {b}/{len(C)} | "
      f"registers as expected: {regs}/{len(res)} | read errors: {errs} | reads: {sum(r[6] for r in res)}")
print("CRITERION", "MET" if a == len(R) == N and b == 0 and len(C) == N and regs == len(res) and errs == 0 else "NOT MET")
