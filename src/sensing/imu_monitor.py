"""IMU health checks: never hand out a reading that may be stale or invalid.

Works with any device that follows src/sensing/imu_device.py; the sensor
specific numbers (raw fields, full scale, settle threshold) come from the
device's spec. Found on the MPU-6050: I2C success is not enough
(logs/experiments/2026-11-30-imu-startup-zero.md): after a reset the sensor
returned all-zero samples, and after every wake-up the gyro swung far from
rest for about 25 ms, all without an I2C error.

Rules:
  * a bad tick yields no valid reading; the previous value is never reused
  * any fault latches until start() is called again (wake, configure, settle)
  * `ready` needs a minimum wait AND a quiet gyro over a full window

The thresholds below are assumptions chosen from scout data, not confirmed
limits. The startup wait has to be verified on the real sensor (stage 1-5).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

SETTLE_MIN_S = 0.2       # transients ended by 25.8 ms in the scouts; ~8x margin
SETTLE_WINDOW = 100      # consecutive good samples (0.5 s at 200 Hz)
FROZEN_RUN = 3           # identical samples (every raw field) in a row; none seen even twice in saved data
REG_CHECK_EVERY = 20     # ticks between device health checks (costs one extra bus read)

FAULTS = ("i2c", "all_zero", "frozen", "gyro_sat", "register")


@dataclass(frozen=True)
class ImuReading:
    raw: Any | None            # what this tick read (for the log); never an old value
    valid: bool                # usable for estimation and control
    fault: str                 # fault detected on this tick, "" if none


class ImuMonitor:
    def __init__(self, device, sat_fields=None):
        """sat_fields: axes checked for full scale once ready; pass (calib.rate_axis,)
        so it follows the mounting. Default: the device spec's sat_fields."""
        self.dev = device
        self.spec = device.spec
        self.sat_fields = tuple(sat_fields) if sat_fields is not None else self.spec.sat_fields
        extra = set(self.sat_fields) - set(self.spec.raw_fields)
        if extra:
            raise ValueError(f"sat_fields {sorted(extra)} are not raw fields of {self.spec.name}")
        self.counts = {name: 0 for name in FAULTS}
        self.applied: dict[str, str] = {}
        self.faulted = True  # not usable until start() succeeds
        self.ready = False
        self._reset(0.0)

    def _reset(self, now: float) -> None:
        self.ready = False
        self._t_start = now
        self._window: deque = deque(maxlen=SETTLE_WINDOW)
        self._last = None
        self._run = 0
        self._ticks = 0

    def start(self, now: float) -> None:
        """Wake, configure and begin settling. The only way to clear a fault."""
        self.faulted = True
        self._reset(now)
        self.applied = self.dev.configure()
        self.faulted = False

    def update(self, now: float) -> ImuReading:
        raw, fault = None, ""
        try:
            raw = self.dev.read_raw()
            if self._ticks % REG_CHECK_EVERY == 0 and not self.dev.health_check():
                fault = "register"
        except OSError:
            # Also drops a good burst if the register check failed on this tick
            raw, fault = None, "i2c"
        self._ticks += 1

        if raw is not None:
            spec = self.spec
            values = tuple(getattr(raw, f) for f in spec.raw_fields)
            self._run = self._run + 1 if values == self._last else 1
            self._last = values
            if not fault:
                if not any(values):
                    fault = "all_zero"
                elif self._run >= FROZEN_RUN:
                    fault = "frozen"
                elif self.ready and any(getattr(raw, f) >= spec.raw_max or getattr(raw, f) <= spec.raw_min
                                        for f in self.sat_fields):
                    fault = "gyro_sat"

        # Zeros and swings are expected right after start(): they only delay
        # `ready`. Other faults, and any fault once ready, latch.
        if fault:
            self.counts[fault] += 1
            self._window.clear()
            if self.ready or fault != "all_zero" or now - self._t_start >= SETTLE_MIN_S:
                self.faulted = True
                self.ready = False
        elif not self.faulted and not self.ready and now - self._t_start >= SETTLE_MIN_S:
            self._window.append(tuple(getattr(raw, f) for f in self.spec.gyro_fields))
            if len(self._window) == SETTLE_WINDOW:
                self.ready = all(max(a) - min(a) <= self.spec.settle_gyro_pp for a in zip(*self._window))

        return ImuReading(raw, self.ready and not self.faulted and not fault, fault)
