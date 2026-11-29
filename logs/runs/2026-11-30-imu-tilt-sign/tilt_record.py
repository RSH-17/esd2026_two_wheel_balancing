import csv, sys, time
from smbus2 import SMBus
from src.sensing import mpu6050_raw as m

RATE, DUR = 100, 90
with SMBus(m.I2C_BUS) as bus, open(sys.argv[1], "w", newline="") as f:
    rd = lambda r: bus.read_byte_data(m.MPU6050_ADDR, r)
    if m.check_who_am_i(bus) != m.WHO_AM_I_EXPECTED:
        sys.exit("ABORT: WHO_AM_I mismatch")
    print("before: PWR=0x%02X cfg=%s" % (rd(0x6B), [hex(rd(r)) for r in (0x19, 0x1A, 0x1B, 0x1C)]))
    m.wake_up(bus)
    time.sleep(1.0)  # well past the startup transient seen in the diagnostics
    w = csv.writer(f)
    w.writerow(["t", "tick", "err", "ax", "ay", "az", "temp", "gx", "gy", "gz"])
    t0 = time.monotonic()
    errs = zeros = 0
    for k in range(RATE * DUR):
        d = t0 + k / RATE - time.monotonic()
        if d > 0:
            time.sleep(d)
        t = time.monotonic() - t0
        try:
            s = m.read_raw(bus)
            v, e = [s.ax, s.ay, s.az, s.temp, s.gx, s.gy, s.gz], 0
            zeros += not any(v)
        except OSError:
            v, e = [""] * 7, 1
            errs += 1
        w.writerow([f"{t:.6f}", k, e, *v])
    print("after: PWR=0x%02X cfg=%s rows=%d err=%d all_zero=%d" % (
        rd(0x6B), [hex(rd(r)) for r in (0x19, 0x1A, 0x1B, 0x1C)], RATE * DUR, errs, zeros))
