"""MPU-6050 health checks: never hand out a reading that may be stale or invalid.

I2C success is not enough (logs/experiments/2026-11-30-imu-startup-zero.md):
after a reset the sensor returned all-zero samples, and after every wake-up
the gyro swung far from rest for about 25 ms, all without an I2C error.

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

from src.sensing import mpu6050_raw as mpu

# Register -> value written by start() and read back. Same values as every
# recording so far: awake, 1 kHz/8 kHz sampling, DLPF off, +/-250 dps, +/-2 g.
CONFIG = {
    mpu.REG_PWR_MGMT_1: 0x00,
    0x19: 0x00,  # SMPLRT_DIV
    0x1A: 0x00,  # CONFIG (DLPF)
    0x1B: 0x00,  # GYRO_CONFIG
    0x1C: 0x00,  # ACCEL_CONFIG
}

SETTLE_MIN_S = 0.2       # transients ended by 25.8 ms in the scouts; ~8x margin
SETTLE_WINDOW = 100      # consecutive good samples (0.5 s at 200 Hz)
SETTLE_GYRO_PP = 200     # max peak-to-peak per gyro axis in the window [LSB] (~1.5 dps)
FROZEN_RUN = 3           # identical 7-value samples in a row; none seen even twice in saved data
REG_CHECK_EVERY = 20     # ticks between PWR_MGMT_1 checks (costs one extra I2C read)

FAULTS = ("i2c", "all_zero", "frozen", "gyro_sat", "register")


class ImuConfigError(RuntimeError):
    """Sensor identity or configuration does not match what we asked for."""


class Mpu6050Device:
    """Thin I2C access so that tests can swap in a fake sensor."""

    def __init__(self, bus, addr: int = mpu.MPU6050_ADDR):
        self.bus = bus
        self.addr = addr

    def configure(self) -> dict[str, str]:
        """Write CONFIG and return the values read back from the sensor."""
        who = mpu.check_who_am_i(self.bus, self.addr)
        if who != mpu.WHO_AM_I_EXPECTED:
            raise ImuConfigError(f"WHO_AM_I 0x{who:02X}")
        for reg, value in CONFIG.items():
            self.bus.write_byte_data(self.addr, reg, value)
        got = {reg: self.bus.read_byte_data(self.addr, reg) for reg in CONFIG}
        bad = {f"0x{r:02X}": f"0x{v:02X}" for r, v in got.items() if v != CONFIG[r]}
        if bad:
            raise ImuConfigError(f"register readback mismatch: {bad}")
        return {f"0x{r:02X}": f"0x{v:02X}" for r, v in got.items()}

    def read_raw(self) -> mpu.RawSample:
        return mpu.read_raw(self.bus, self.addr)

    def read_power(self) -> int:
        return self.bus.read_byte_data(self.addr, mpu.REG_PWR_MGMT_1)


@dataclass(frozen=True)
class ImuReading:
    raw: mpu.RawSample | None  # what this tick read (for the log); never an old value
    valid: bool                # usable for estimation and control
    fault: str                 # fault detected on this tick, "" if none


class ImuMonitor:
    def __init__(self, device):
        self.dev = device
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
            if self._ticks % REG_CHECK_EVERY == 0 and self.dev.read_power() != CONFIG[mpu.REG_PWR_MGMT_1]:
                fault = "register"
        except OSError:
            # Also drops a good burst if the register check failed on this tick
            raw, fault = None, "i2c"
        self._ticks += 1

        if raw is not None:
            values = (raw.ax, raw.ay, raw.az, raw.temp, raw.gx, raw.gy, raw.gz)
            self._run = self._run + 1 if values == self._last else 1
            self._last = values
            if not fault:
                if not any(values):
                    fault = "all_zero"
                elif self._run >= FROZEN_RUN:
                    fault = "frozen"
                elif self.ready and (raw.gy >= 32767 or raw.gy <= -32768):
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
            self._window.append((raw.gx, raw.gy, raw.gz))
            if len(self._window) == SETTLE_WINDOW:
                self.ready = all(max(a) - min(a) <= SETTLE_GYRO_PP for a in zip(*self._window))

        return ImuReading(raw, self.ready and not self.faulted and not fault, fault)
