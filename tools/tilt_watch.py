"""Print the current tilt live, IMU only (no motor pins are touched).

Same path as the balance loop: ImuMonitor health checks, imu_calib conversion
(the only place raw -> deg lives, AGENTS.md 5-5) and the complementary filter
with the calibrated tau. An invalid reading resets the filter, as BalanceCore
does, and is shown instead of an old angle.

  python3 -m tools.tilt_watch [--theta-ref -0.9] [--rate 200] [--show 10]
Ctrl-C ends it.
"""

from __future__ import annotations

import argparse
import time

from smbus2 import SMBus

from src.control.complementary import ComplementaryFilter
from src.sensing import imu_monitor as im
from src.sensing.imu_calib import DEFAULT_PATH, accel_theta_deg, gyro_theta_rate_dps, load_calib
from src.sensing.mpu6050_raw import I2C_BUS


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--theta-ref", type=float, default=-0.9, help="shown as e = theta - theta_ref [deg]")
    p.add_argument("--rate", type=float, default=200.0, help="IMU read rate [Hz]")
    p.add_argument("--show", type=float, default=10.0, help="screen updates per second")
    p.add_argument("--calib", default=DEFAULT_PATH)
    a = p.parse_args()

    calib = load_calib(a.calib)
    filt = ComplementaryFilter(calib.tau_s)
    period, show_every = 1.0 / a.rate, max(1, round(a.rate / a.show))
    print(f"calib {a.calib}  theta0 {calib.theta0_deg:+.2f} deg  tau {calib.tau_s:g} s  "
          f"theta_ref {a.theta_ref:+.2f} deg  (+ = forward)")
    with SMBus(I2C_BUS) as bus:
        mon = im.ImuMonitor(im.Mpu6050Device(bus))
        mon.start(time.monotonic())
        t_prev, tick, t_next = None, 0, time.monotonic()
        try:
            while True:
                now = time.monotonic()
                r = mon.update(now)
                if r.valid:
                    theta_acc = accel_theta_deg(r.raw.ax, r.raw.az, calib)
                    rate = gyro_theta_rate_dps(r.raw.gy, calib)
                    theta = filt.update(theta_acc, rate, 0.0 if t_prev is None else now - t_prev)
                    t_prev = now
                    line = (f"theta {theta:+7.2f}  e {theta - a.theta_ref:+7.2f}  "
                            f"acc {theta_acc:+7.2f}  gyro {rate:+8.1f} dps")
                else:
                    filt.reset()
                    t_prev = None
                    state = "settling" if not mon.faulted else f"FAULT {r.fault or 'latched'}"
                    line = f"no valid reading ({state})  faults {mon.counts}"
                    if mon.faulted:  # a latched fault needs a new start, as in the loop
                        mon.start(time.monotonic())
                if tick % show_every == 0:
                    print("\r" + line + "    ", end="", flush=True)
                tick += 1
                t_next += period
                time.sleep(max(0.0, t_next - time.monotonic()))
        except KeyboardInterrupt:
            print(f"\nstopped  faults {mon.counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
