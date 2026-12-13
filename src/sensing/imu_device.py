"""IMU device interface: everything the monitor and the loops may assume about a sensor.

One adapter per sensor model (now: src/sensing/mpu6050_raw.py, Mpu6050Device)
provides
  spec            ImuSpec below: name, raw field names, raw range, settle threshold
  configure()     write the settings and read them back; returns {register: value}
                  for the meta; raises ImuConfigError on a wrong identity or readback
  read_raw()      one sample: an object with one int attribute per spec.raw_fields;
                  raises OSError on a bus error
  health_check()  True while the sensor still holds the configured state (one extra
                  bus read); raises OSError on a bus error

Raw values stay in sensor counts. The only conversion to physical units is
src/sensing/imu_calib.py (AGENTS.md 5-5). A new sensor needs its own adapter
and new measurements (calibration, sign check, startup transients, loop timing):
the thresholds in a spec come from scouts on that sensor.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator, Protocol

IMU_KINDS = ("mpu6050",)  # --imu choices; add a kind here and in open_imu()
DEFAULT_IMU = "mpu6050"


class ImuConfigError(RuntimeError):
    """Sensor identity or configuration does not match what we asked for."""


@dataclass(frozen=True)
class ImuSpec:
    name: str
    raw_fields: tuple[str, ...]   # every raw value of a sample, in log order
    gyro_fields: tuple[str, ...]  # gyro axes that must be quiet before the sensor is ready
    sat_fields: tuple[str, ...]   # default axes whose full-scale value faults the sensor once ready
                                  # (the loops pass the calibration's rate_axis instead)
    raw_min: int                  # raw value at negative full scale
    raw_max: int                  # raw value at positive full scale
    settle_gyro_pp: int           # max peak-to-peak per gyro axis in the settle window [counts]

    def __post_init__(self):
        if len(self.raw_fields) < 3 or len(set(self.raw_fields)) != len(self.raw_fields):
            raise ValueError(f"{self.name}: raw_fields must name at least 3 distinct values")
        for group in ("gyro_fields", "sat_fields"):
            extra = set(getattr(self, group)) - set(self.raw_fields)
            if extra:
                raise ValueError(f"{self.name}: {group} {sorted(extra)} are not raw fields")
        if not self.raw_min < 0 < self.raw_max:
            raise ValueError(f"{self.name}: raw range {self.raw_min}..{self.raw_max}")


class ImuDevice(Protocol):
    spec: ImuSpec

    def configure(self) -> dict[str, str]: ...

    def read_raw(self) -> Any: ...

    def health_check(self) -> bool: ...


@contextmanager
def open_imu(kind: str = DEFAULT_IMU) -> Iterator[tuple[ImuDevice, dict]]:
    """Open the bus and the adapter for `kind`. Yields (device, settings for the meta).

    The only place that knows which adapter and bus a kind uses; the loops and
    tools take --imu and call this.
    """
    if kind == "mpu6050":
        from smbus2 import SMBus

        from src.sensing.mpu6050_raw import I2C_BUS, Mpu6050Device
        with SMBus(I2C_BUS) as bus:
            yield Mpu6050Device(bus), {"i2c_bus": I2C_BUS}
        return
    raise ValueError(f"unknown IMU {kind!r}; known: {', '.join(IMU_KINDS)}")
