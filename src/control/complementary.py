"""Complementary filter for the tilt angle (AGENTS.md section 8-B)."""

from __future__ import annotations


class ComplementaryFilter:
    """theta = a * (theta + rate * dt) + (1 - a) * theta_acc, a = tau / (tau + dt).

    dt is the measured interval, so a late tick is integrated over its real
    length. reset() drops the old angle: the next update starts again from
    the accelerometer.
    """

    def __init__(self, tau_s: float):
        if not tau_s > 0:
            raise ValueError(f"tau_s must be > 0: {tau_s!r}")
        self.tau_s = tau_s
        self.theta: float | None = None

    def reset(self) -> None:
        self.theta = None

    def update(self, theta_acc_deg: float, rate_dps: float, dt_s: float) -> float:
        if self.theta is None:
            self.theta = theta_acc_deg
        else:
            if not dt_s > 0:
                raise ValueError(f"dt_s must be > 0: {dt_s!r}")
            a = self.tau_s / (self.tau_s + dt_s)
            self.theta = a * (self.theta + rate_dps * dt_s) + (1.0 - a) * theta_acc_deg
        return self.theta
