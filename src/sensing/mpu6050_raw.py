"""MPU-6050 raw register reads over I2C and its device adapter (AGENTS.md section 8-B).

Returns raw int16 register values only — no bias removal, no scale to
deg/s or g, no theta0 offset. Those conversions belong in
src/sensing/imu_calib.py (AGENTS.md section 5-5: raw -> physical conversion
lives in one place). Mpu6050Device is the adapter for the interface in
src/sensing/imu_device.py; everything MPU-6050 specific lives in this file.
"""

from __future__ import annotations

import struct
import time
from dataclasses import dataclass

from smbus2 import SMBus

from src.sensing.imu_device import ImuConfigError, ImuSpec

I2C_BUS = 1
MPU6050_ADDR = 0x68  # AD0 pin tied low; 0x69 if AD0 is tied high

REG_PWR_MGMT_1 = 0x6B
REG_WHO_AM_I = 0x75
REG_ACCEL_XOUT_H = 0x3B
REG_TEMP_OUT_H = 0x41
REG_GYRO_XOUT_H = 0x43

WHO_AM_I_EXPECTED = 0x68  # MPU-6050 reports this regardless of AD0 level


@dataclass
class RawSample:
    ax: int
    ay: int
    az: int
    temp: int
    gx: int
    gy: int
    gz: int


def _read_word(bus: SMBus, addr: int, reg_high: int) -> int:
    data = bus.read_i2c_block_data(addr, reg_high, 2)
    (value,) = struct.unpack(">h", bytes(data))
    return value


def wake_up(bus: SMBus, addr: int = MPU6050_ADDR) -> None:
    """Clear the sleep bit (register powers on in sleep mode)."""
    bus.write_byte_data(addr, REG_PWR_MGMT_1, 0x00)


def check_who_am_i(bus: SMBus, addr: int = MPU6050_ADDR) -> int:
    """Return the WHO_AM_I register value. Caller compares to WHO_AM_I_EXPECTED."""
    return bus.read_byte_data(addr, REG_WHO_AM_I)


def read_raw(bus: SMBus, addr: int = MPU6050_ADDR) -> RawSample:
    """Read accel/temp/gyro as one 14-byte burst (registers 0x3B-0x48)."""
    data = bus.read_i2c_block_data(addr, REG_ACCEL_XOUT_H, 14)
    ax, ay, az, temp, gx, gy, gz = struct.unpack(">7h", bytes(data))
    return RawSample(ax=ax, ay=ay, az=az, temp=temp, gx=gx, gy=gy, gz=gz)


# Register -> value written by configure() and read back. Same values as every
# recording so far: awake, 1 kHz/8 kHz sampling, DLPF off, +/-250 dps, +/-2 g.
CONFIG = {
    REG_PWR_MGMT_1: 0x00,
    0x19: 0x00,  # SMPLRT_DIV
    0x1A: 0x00,  # CONFIG (DLPF)
    0x1B: 0x00,  # GYRO_CONFIG
    0x1C: 0x00,  # ACCEL_CONFIG
}

SPEC = ImuSpec(
    name="mpu6050",
    raw_fields=("ax", "ay", "az", "temp", "gx", "gy", "gz"),  # burst order, 0x3B-0x48
    gyro_fields=("gx", "gy", "gz"),
    sat_fields=("gy",),     # default only; the loops use the calibration's rate_axis (gy as mounted)
    raw_min=-32768,         # int16 registers
    raw_max=32767,
    settle_gyro_pp=200,     # [LSB] (~1.5 dps at 131 LSB/dps); chosen from the 11-30 scouts
)


class Mpu6050Device:
    """Thin I2C access so that tests can swap in a fake sensor."""

    spec = SPEC

    def __init__(self, bus, addr: int = MPU6050_ADDR):
        self.bus = bus
        self.addr = addr

    def configure(self) -> dict[str, str]:
        """Write CONFIG and return the values read back from the sensor."""
        who = check_who_am_i(self.bus, self.addr)
        if who != WHO_AM_I_EXPECTED:
            raise ImuConfigError(f"WHO_AM_I 0x{who:02X}")
        for reg, value in CONFIG.items():
            self.bus.write_byte_data(self.addr, reg, value)
        got = {reg: self.bus.read_byte_data(self.addr, reg) for reg in CONFIG}
        bad = {f"0x{r:02X}": f"0x{v:02X}" for r, v in got.items() if v != CONFIG[r]}
        if bad:
            raise ImuConfigError(f"register readback mismatch: {bad}")
        return {f"0x{r:02X}": f"0x{v:02X}" for r, v in got.items()}

    def read_raw(self) -> RawSample:
        return read_raw(self.bus, self.addr)

    def read_power(self) -> int:
        return self.bus.read_byte_data(self.addr, REG_PWR_MGMT_1)

    def health_check(self) -> bool:
        """Still awake and configured: a reset sets the sleep bit in PWR_MGMT_1."""
        return self.read_power() == CONFIG[REG_PWR_MGMT_1]


def main() -> None:
    period_s = 0.1
    i2c_err = 0

    with SMBus(I2C_BUS) as bus:
        who = check_who_am_i(bus)
        if who != WHO_AM_I_EXPECTED:
            print(
                f"WHO_AM_I mismatch: got 0x{who:02X}, expected 0x{WHO_AM_I_EXPECTED:02X} "
                f"(addr=0x{MPU6050_ADDR:02X}, bus={I2C_BUS})"
            )
        wake_up(bus)

        t0 = time.monotonic()
        try:
            while True:
                t = time.monotonic() - t0
                try:
                    s = read_raw(bus)
                    print(
                        f"t={t:7.3f}s | "
                        f"ACC  ax={s.ax:6d} ay={s.ay:6d} az={s.az:6d} | "
                        f"GYRO gx={s.gx:6d} gy={s.gy:6d} gz={s.gz:6d} | "
                        f"temp={s.temp:6d} err={i2c_err}"
                    )
                except OSError:
                    i2c_err += 1
                    print(f"t={t:7.3f}s | READ_ERROR err={i2c_err}")
                time.sleep(period_s)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
