"""Raw IMU counts -> tilt angle and tilt rate. The only place this happens
(AGENTS.md sections 5-5 and 8-B).

Sign convention (decided 2026-11-30, checked by tilting 3/3 times, see
logs/experiments/2026-11-30-imu-tilt-sign.md):
  forward = sensor +X, rotation axis = sensor Y, az is negative when upright
  theta > 0 when the robot leans forward
  theta_acc  = atan2(-ax, -az) - theta0
  theta_rate = -(gy - bias)
Check the signs again whenever the IMU is removed or remounted.

Every calibration value comes from a JSON file and has no default: a value
that has not been measured must stop the robot from arming. Example layout
(null = not measured yet, refused by load_calib):
  {"theta0_deg": null, "gy_bias_lsb": null, "gyro_lsb_per_dps": null,
   "ax_offset_lsb": null, "az_offset_lsb": null,
   "ax_lsb_per_g": null, "az_lsb_per_g": null,
   "tau_s": null, "source": "experiment record and date"}
There are no wheel encoders, so there is no tick conversion here.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, fields

DEFAULT_PATH = "src/sensing/imu_calib.json"
_POSITIVE = ("gyro_lsb_per_dps", "ax_lsb_per_g", "az_lsb_per_g", "tau_s")


class CalibError(ValueError):
    """Calibration file is missing, incomplete or not usable."""


@dataclass(frozen=True)
class ImuCalib:
    theta0_deg: float
    gy_bias_lsb: float
    gyro_lsb_per_dps: float
    ax_offset_lsb: float
    az_offset_lsb: float
    ax_lsb_per_g: float
    az_lsb_per_g: float
    tau_s: float  # complementary filter time constant
    source: str   # where the numbers were measured

    def __post_init__(self):
        for f in fields(self):
            v = getattr(self, f.name)
            if f.name == "source":
                if not isinstance(v, str) or not v.strip():
                    raise CalibError("source must say where the values were measured")
            elif isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise CalibError(f"{f.name} is not measured or not a finite number: {v!r}")
            elif f.name in _POSITIVE and v <= 0:
                raise CalibError(f"{f.name} must be > 0: {v!r}")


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


def accel_theta_deg(ax: int, az: int, c: ImuCalib) -> float:
    """Tilt from gravity [deg], + = forward, wrapped to [-180, 180)."""
    x_g = (ax - c.ax_offset_lsb) / c.ax_lsb_per_g
    z_g = (az - c.az_offset_lsb) / c.az_lsb_per_g
    theta = math.degrees(math.atan2(-x_g, -z_g)) - c.theta0_deg
    return (theta + 180.0) % 360.0 - 180.0


def gyro_theta_rate_dps(gy: int, c: ImuCalib) -> float:
    """Tilt rate [deg/s], + = leaning further forward."""
    return -(gy - c.gy_bias_lsb) / c.gyro_lsb_per_dps
