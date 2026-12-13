#!/usr/bin/env python3
"""Print the tilt angle from the IMU (no motors). Ctrl-C to stop.

Uses the same path as the control loop: ImuMonitor (health checks and settle),
imu_calib (the only raw -> angle conversion) and ComplementaryFilter.

Usage: python3 tools/print_theta.py [--rate 200] [--every 0.1] [--imu mpu6050]
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.control.complementary import ComplementaryFilter  # noqa: E402
from src.sensing import imu_monitor as im  # noqa: E402
from src.sensing.imu_device import DEFAULT_IMU, IMU_KINDS, open_imu  # noqa: E402
from src.sensing.imu_calib import CalibError, check_axes, load_calib, tilt_inputs  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--rate", type=float, default=200.0, help="IMU read rate [Hz]")
    p.add_argument("--every", type=float, default=0.1, help="print interval [s]")
    p.add_argument("--imu", choices=IMU_KINDS, default=DEFAULT_IMU, help="IMU model")
    a = p.parse_args()

    calib = load_calib()
    filt = ComplementaryFilter(calib.tau_s)
    period = 1.0 / a.rate
    with open_imu(a.imu) as (dev, _):
        bad_axes = check_axes(calib, dev.spec)
        if bad_axes:
            raise CalibError("; ".join(bad_axes))
        mon = im.ImuMonitor(dev, sat_fields=(calib.rate_axis,))
        t0 = time.monotonic()
        mon.start(t0)
        print(f"tau_s {calib.tau_s}  theta0_deg {calib.theta0_deg}  (waiting for the IMU to settle)")
        next_t, next_print, t_prev = t0, t0, None
        try:
            while True:
                now = time.monotonic()
                r = mon.update(now)
                if r.raw is not None and r.fault == "":
                    theta_acc, rate = tilt_inputs(r.raw, calib)
                    theta = filt.update(theta_acc, rate, 0.0 if t_prev is None else now - t_prev)
                    t_prev = now
                    if now >= next_print:
                        tag = "" if r.valid else "  (not settled)"
                        print(f"{now - t0:7.2f} s  theta {theta:+7.2f} deg  acc {theta_acc:+7.2f}"
                              f"  rate {rate:+7.1f} dps{tag}", flush=True)
                        next_print += a.every
                else:
                    filt.reset()
                    t_prev = None
                    print(f"{now - t0:7.2f} s  IMU fault: {r.fault or 'no reading'}", flush=True)
                    if mon.faulted:
                        mon.start(time.monotonic())
                next_t += period
                time.sleep(max(0.0, next_t - time.monotonic()))
        except KeyboardInterrupt:
            print("\nstopped. fault counts:", mon.counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
