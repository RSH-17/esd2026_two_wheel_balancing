"""Actuator and safety limits — the only place these numbers live (AGENTS.md section 3-2).

Changing any value here needs an approved plan and a `rules:` or `hw:` commit
that says which value moved from what to what. Each value carries its source
(measurement, decision with who and when, or "assumption" until measured).
The fuse and the hand switch are the mechanical side of these limits.
"""

# Motor output: absolute ceiling for every command path (controller, drive, tools)
MOTOR_MAX_DUTY = 0.8    # 0.6 -> 0.7 (15:16, B25) -> 0.8: the student at 2026-12-14 15:25 (B26, -27.5 deg backward fell at 0.7); raise only after an approved plan
BAL_MAX_DUTY = 0.30     # pi_loop default per-run output limit, --max-duty (assumption, 2026-12-13 plan)
TEST_MAX_DUTY = 0.40    # tools/motor_open_loop.py speed test ceiling
RAMP_MAX = 0.06         # tools/motor_open_loop.py ramp ceiling (M1 scout 2026-12-12: wheels turned from the first 0.02 step)

# Fall cut-off: output goes to 0 beyond this tilt (AGENTS.md section 8-B)
FALL_ANGLE_DEG = 40.0  # 35 -> 40: AGENTS.md r7, the student at 2026-12-14 05:25 (lying angles +60 / -74 deg)

# Arming: pi_loop arms only inside these
ARM_MAX_DEG = 5.0      # upright start: |theta| at arm, near upright only
RELEASE_ARM_MAX_DEG = 31.5  # release start only: |theta| at arm (10 -> 30: the student at 2026-12-14 05:25, B16; 30 -> 31.5: the student at 14:43, B23 backward -30 deg); upright arm stays 5
RELEASE_GYRO_MAX_DPS = 10.0  # release start: the hand must be still at arm (assumption, B12 14:28)

# Balance reference angle (src/control/balance_core.py)
THETA_REF_MAX_DEG = 5.0  # assumption: the balance angle is near upright (B3a: -1.85 deg)
REF_SHIFT_MAX_DEG = 1.0  # assumption (B12 plan, 2026-12-13 13:56): speed loop moves theta_ref at most this far

# Stop path (src/control/supervisor.py)
HB_TIMEOUT_S = 0.05      # 11-30 criterion: command loss detected in 50 ms

# Battery: start check only. pi_loop and tools/motor_open_loop.py refuse to start
# below this typed voltage; nothing measures the pack or cuts the output during a run.
VBAT_MIN = 9.9         # assumption, 3.3 V per cell (3 cells)

assert BAL_MAX_DUTY <= MOTOR_MAX_DUTY
assert RAMP_MAX <= TEST_MAX_DUTY <= MOTOR_MAX_DUTY


def clamp(value, low, high, name="command"):
    """Clip a command into [low, high] and report whether it was clipped.

    Returns (clipped_value, was_clipped). Log was_clipped: a controller that
    keeps hitting its limits is saturating, and the log should show it.
    """
    if low > high:
        raise ValueError(f"{name}: low limit {low} is above high limit {high}")
    if value < low:
        return low, True
    if value > high:
        return high, True
    return value, False
