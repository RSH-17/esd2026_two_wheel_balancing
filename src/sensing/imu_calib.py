"""Raw IMU counts -> tilt angle and tilt rate. The only place this happens
(AGENTS.md sections 5-5 and 8-B).

Which raw axis is which, and its sign, comes from the calibration file, so a
remounted or different IMU needs a new file, not new code:
  fwd_axis  : accelerometer axis along the robot's forward direction
  vert_axis : accelerometer axis along the robot's vertical
  rate_axis : gyro axis of the tilt (pitch) rotation
  theta_acc  = atan2(fwd_sign * fwd_g, vert_sign * vert_g) - theta0
  theta_rate = rate_sign * (rate - rate_bias) / rate_lsb_per_dps
  theta > 0 when the robot leans forward
Mounting as of 2026-11-30 (checked by tilting 3/3 times, see
logs/experiments/2026-11-30-imu-tilt-sign.md): forward = sensor +X, rotation
axis = sensor Y, az is negative when upright -> fwd ax -1, vert az -1, rate gy -1.
Check the signs again whenever the IMU is removed or remounted.

Every calibration value comes from a JSON file and has no default: a value
that has not been measured must stop the robot from arming. Example layout
(null = not measured yet, refused by load_calib):
  {"theta0_deg": null,
   "fwd_axis": null, "fwd_sign": null, "fwd_offset_lsb": null, "fwd_lsb_per_g": null,
   "vert_axis": null, "vert_sign": null, "vert_offset_lsb": null, "vert_lsb_per_g": null,
   "rate_axis": null, "rate_sign": null, "rate_bias_lsb": null, "rate_lsb_per_dps": null,
   "tau_s": null, "source": "experiment record and date"}
Axis names must be raw fields of the IMU in use (check_axes). There are no
wheel encoders, so there is no tick conversion here.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, fields

DEFAULT_PATH = "src/sensing/imu_calib.json"
_POSITIVE = ("fwd_lsb_per_g", "vert_lsb_per_g", "rate_lsb_per_dps", "tau_s")
_AXES = ("fwd_axis", "vert_axis", "rate_axis")
_SIGNS = ("fwd_sign", "vert_sign", "rate_sign")


class CalibError(ValueError):
    """Calibration file is missing, incomplete or not usable."""


@dataclass(frozen=True)
class ImuCalib:
    theta0_deg: float
    fwd_axis: str
    fwd_sign: int
    fwd_offset_lsb: float
    fwd_lsb_per_g: float
    vert_axis: str
    vert_sign: int
    vert_offset_lsb: float
    vert_lsb_per_g: float
    rate_axis: str
    rate_sign: int
    rate_bias_lsb: float
    rate_lsb_per_dps: float
    tau_s: float  # complementary filter time constant
    source: str   # where the numbers were measured

    def __post_init__(self):
        for f in fields(self):
            v = getattr(self, f.name)
            if f.name == "source":
                if not isinstance(v, str) or not v.strip():
                    raise CalibError("source must say where the values were measured")
            elif f.name in _AXES:
                if not isinstance(v, str) or not v.strip():
                    raise CalibError(f"{f.name} must name a raw IMU field: {v!r}")
            elif f.name in _SIGNS:
                if isinstance(v, bool) or v not in (-1, 1):
                    raise CalibError(f"{f.name} must be -1 or 1: {v!r}")
            elif isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise CalibError(f"{f.name} is not measured or not a finite number: {v!r}")
            elif f.name in _POSITIVE and v <= 0:
                raise CalibError(f"{f.name} must be > 0: {v!r}")
        if len({self.fwd_axis, self.vert_axis}) != 2:
            raise CalibError(f"fwd_axis and vert_axis are the same: {self.fwd_axis!r}")


def load_calib(path: str = DEFAULT_PATH) -> ImuCalib:
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise CalibError(f"cannot read {path}: {e}") from e
    if not isinstance(data, dict):
        raise CalibError(f"{path}: expected a JSON object")
    names = {f.name for f in fields(ImuCalib)}
    missing, unknown = sorted(names - set(data)), sorted(set(data) - names)
    if missing or unknown:
        raise CalibError(f"{path}: missing {missing}, unknown {unknown}")
    return ImuCalib(**data)


def check_axes(c: ImuCalib, spec) -> list[str]:
    """Problems if the calibration names axes the IMU in use does not have."""
    return [f"{name} {getattr(c, name)!r} is not a raw field of {spec.name} {spec.raw_fields}"
            for name in _AXES if getattr(c, name) not in spec.raw_fields]


def accel_theta_deg(fwd: float, vert: float, c: ImuCalib) -> float:
    """Tilt from gravity [deg], + = forward, wrapped to [-180, 180).
    fwd, vert: raw counts of the fwd_axis and vert_axis."""
    x_g = (fwd - c.fwd_offset_lsb) / c.fwd_lsb_per_g
    z_g = (vert - c.vert_offset_lsb) / c.vert_lsb_per_g
    theta = math.degrees(math.atan2(c.fwd_sign * x_g, c.vert_sign * z_g)) - c.theta0_deg
    return (theta + 180.0) % 360.0 - 180.0


def gyro_theta_rate_dps(rate: float, c: ImuCalib) -> float:
    """Tilt rate [deg/s], + = leaning further forward. rate: raw counts of rate_axis."""
    return c.rate_sign * (rate - c.rate_bias_lsb) / c.rate_lsb_per_dps


def tilt_inputs(raw, c: ImuCalib) -> tuple[float, float]:
    """(theta_acc [deg], theta_rate [deg/s]) from one raw sample, axes per the calibration."""
    return (accel_theta_deg(getattr(raw, c.fwd_axis), getattr(raw, c.vert_axis), c),
            gyro_theta_rate_dps(getattr(raw, c.rate_axis), c))
