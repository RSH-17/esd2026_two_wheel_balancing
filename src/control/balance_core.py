"""One control step: IMU health -> tilt estimate -> arm/fault state -> drive.

States: DISARMED -> (arm) -> ARMED -> (any fault) -> FAULT.
FAULT keeps the output at zero until prepare() has restarted and settled the
sensor AND arm() is called again. A sensor that recovers by itself never
re-enables the output. No threads or hardware here, so tests can drive it
tick by tick.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from hw.limits import FALL_ANGLE_DEG
from src.control.complementary import ComplementaryFilter
from src.sensing.imu_calib import ImuCalib, accel_theta_deg, gyro_theta_rate_dps
from src.sensing.imu_monitor import ImuMonitor, ImuReading

DISARMED, ARMED, FAULT = "DISARMED", "ARMED", "FAULT"

Controller = Callable[[float, float], tuple[float, float]]  # (theta, rate) -> (u_l, u_r)


def zero_controller(theta_deg: float, rate_dps: float) -> tuple[float, float]:
    """Stage 1 has no control law yet."""
    return 0.0, 0.0


@dataclass(frozen=True)
class Step:
    reading: ImuReading
    theta_acc_deg: float | None
    theta_deg: float | None
    gyro_dps: float | None
    u: tuple[float, float]
    state: str
    fault: str  # reason latched in FAULT, else ""


class BalanceCore:
    def __init__(self, monitor: ImuMonitor, calib: ImuCalib | None, drive,
                 controller: Controller = zero_controller):
        self.monitor = monitor
        self.calib = calib
        self.drive = drive
        self.controller = controller
        self.filter = ComplementaryFilter(calib.tau_s) if calib else None
        self.state = DISARMED
        self.fault = ""
        self.theta: float | None = None
        self._t_prev: float | None = None
        self.drive.stop()

    def prepare(self, now: float) -> None:
        """(Re)start the sensor. Output stays off; a latched FAULT stays latched."""
        self.drive.stop()
        if self.state == ARMED:
            self._trip("restart")
        self._forget()
        self.monitor.start(now)

    def arm(self) -> list[str]:
        """Arm if every condition holds. Returns the reasons it was refused."""
        problems = []
        if self.calib is None:
            problems.append("no measured calibration")
        if self.monitor.faulted:
            problems.append("IMU fault latched or not started")
        elif not self.monitor.ready:
            problems.append("IMU not settled")
        if self.theta is None:
            problems.append("no tilt estimate")
        elif not abs(self.theta) <= FALL_ANGLE_DEG:
            problems.append(f"tilt {self.theta:.1f} deg is beyond the fall limit")
        if not problems:
            self.state, self.fault = ARMED, ""
        return problems

    def _forget(self) -> None:
        self.theta = None
        self._t_prev = None
        if self.filter:
            self.filter.reset()

    def _trip(self, reason: str) -> None:
        self.drive.stop()
        self.state, self.fault = FAULT, reason

    def step(self, now: float) -> Step:
        r = self.monitor.update(now)
        theta_acc = rate = None
        if not r.valid:
            self._forget()
            if self.state == ARMED:
                self._trip(r.fault or "imu_not_valid")
        elif self.calib:
            theta_acc = accel_theta_deg(r.raw.ax, r.raw.az, self.calib)
            rate = gyro_theta_rate_dps(r.raw.gy, self.calib)
            dt = 0.0 if self._t_prev is None else now - self._t_prev
            self.theta = self.filter.update(theta_acc, rate, dt)
            self._t_prev = now

        # "not <=" instead of ">" so that NaN also trips
        if self.state == ARMED and not abs(self.theta) <= FALL_ANGLE_DEG:
            self._trip("fall")

        if self.state == ARMED:
            u = self.controller(self.theta, rate)
            if all(math.isfinite(x) for x in u):
                self.drive.write(*u)
            else:
                self._trip("bad_command")
        else:
            self.drive.stop()
        return Step(r, theta_acc, self.theta, rate, self.drive.last, self.state, self.fault)
