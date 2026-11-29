"""Drive outputs. Stage 1 has only NullDrive, which touches no GPIO.

A real driver must offer the same write()/stop() and be approved separately
(AGENTS.md section 3).
"""

from __future__ import annotations

import math

from hw.limits import MOTOR_MAX_DUTY, clamp


class NullDrive:
    """Limits and records commands like a real driver, but drives nothing."""

    def __init__(self):
        self.last = (0.0, 0.0)
        self.writes = 0
        self.clipped = 0

    def write(self, u_l: float, u_r: float) -> tuple[float, float]:
        if not (math.isfinite(u_l) and math.isfinite(u_r)):
            self.stop()
            raise ValueError(f"non-finite command: {u_l!r}, {u_r!r}")
        l, cl = clamp(u_l, -MOTOR_MAX_DUTY, MOTOR_MAX_DUTY, "u_l")
        r, cr = clamp(u_r, -MOTOR_MAX_DUTY, MOTOR_MAX_DUTY, "u_r")
        self.clipped += int(cl or cr)
        self.last = (l, r)
        self.writes += 1
        return self.last

    def stop(self) -> None:
        self.last = (0.0, 0.0)
