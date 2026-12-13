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

from hw.limits import FALL_ANGLE_DEG, MOTOR_MAX_DUTY
from src.control.complementary import ComplementaryFilter
from src.sensing.imu_calib import ImuCalib, accel_theta_deg, gyro_theta_rate_dps
from src.sensing.imu_monitor import ImuMonitor, ImuReading

DISARMED, ARMED, FAULT = "DISARMED", "ARMED", "FAULT"

Controller = Callable[[float, float], tuple[float, float]]  # (theta, rate) -> (u_l, u_r)


def zero_controller(theta_deg: float, rate_dps: float) -> tuple[float, float]:
    """Stage 1 has no control law yet."""
    return 0.0, 0.0


THETA_REF_MAX_DEG = 5.0  # assumption: the balance angle is near upright (B3a: -1.85 deg)


class PDController:
    """u = kp * e + ki * I + kd * rate with e = theta - theta_ref, the same
    command to both wheels.

    I integrates e [deg s] with the nominal tick dt (1 / rate_hz; the loop
    measured 5.000 ms mean, 5.1 ms max). It only runs while the controller is
    called, i.e. while ARMED; reset() (called on arm) zeroes it. Anti-windup:
    |ki * I| is held at or below max_duty.

    theta_ref [deg] is the measured balance angle in the IMU frame (0 by
    default = the frame face, imu_calib theta0). Only the control law uses it:
    arming and the fall cut-off still look at theta itself.

    Signs (AGENTS.md 8-B): theta > 0 and rate > 0 = leaning / falling forward,
    u > 0 = wheels drive the robot forward (drive.MOTOR_SIGN), so positive
    gains push the wheels under the body. Output is limited to +-max_duty
    (a per-run limit at or below hw/limits.py MOTOR_MAX_DUTY); `clipped`
    counts the ticks that hit it.
    """

    def __init__(self, kp: float, kd: float, max_duty: float, theta_ref: float = 0.0,
                 ki: float = 0.0, rate_hz: float = 200.0):
        for name, v in (("kp", kp), ("kd", kd), ("ki", ki)):
            if not (math.isfinite(v) and v >= 0):
                raise ValueError(f"{name} must be finite and >= 0: {v!r}")
        if not (math.isfinite(theta_ref) and abs(theta_ref) <= THETA_REF_MAX_DEG):
            raise ValueError(f"theta_ref must be within +-{THETA_REF_MAX_DEG} deg: {theta_ref!r}")
        if not (0 < max_duty <= MOTOR_MAX_DUTY):
            raise ValueError(f"max_duty must be in (0, {MOTOR_MAX_DUTY}]: {max_duty!r}")
        if not (math.isfinite(rate_hz) and rate_hz > 0):
            raise ValueError(f"rate_hz must be > 0: {rate_hz!r}")
        self.kp, self.kd, self.max_duty, self.theta_ref = kp, kd, max_duty, theta_ref
        self.ki, self.dt = ki, 1.0 / rate_hz
        self.integral = 0.0  # deg s
        self.u_i = 0.0       # last ki * integral, for the log
        self.clipped = 0

    def __call__(self, theta_deg: float, rate_dps: float) -> tuple[float, float]:
        e = theta_deg - self.theta_ref
        if self.ki:
            self.integral += e * self.dt
            limit = self.max_duty / self.ki
            self.integral = max(-limit, min(limit, self.integral))  # NaN e -> NaN u below
            if math.isnan(e):
                self.integral = 0.0
        self.u_i = self.ki * self.integral
        u = self.kp * e + self.u_i + self.kd * rate_dps
        if math.isnan(e):
            u = float("nan")
        if u > self.max_duty:
            u, self.clipped = self.max_duty, self.clipped + 1
        elif u < -self.max_duty:
            u, self.clipped = -self.max_duty, self.clipped + 1
        return u, u  # NaN passes through: BalanceCore trips on it

    def reset(self) -> None:
        """Zero the integral (on arm)."""
        self.integral = 0.0
        self.u_i = 0.0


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

    def disarm(self, reason: str) -> None:
        """Stop from outside (operator abort): output 0 and latch FAULT."""
        self._trip(reason)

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
