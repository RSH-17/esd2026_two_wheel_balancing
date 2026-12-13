"""B12 sign check: does the speed loop stop a B11-like roll in a toy model?

Model only, not evidence for the floor (AGENTS.md 4-6, 4-7). It drives the
real PDController with a linear cart-pendulum:
  wheel speed  v' = (C * u - v) / TAU_M_TRUE          [m/s]
  tilt         th'' = (G * th - v') / L               [rad]
The true balance angle is BAL_DEG; the controller is given theta_ref =
BAL_DEG + ref_err, as when theta_ref is a little off (B11). No dead zone,
no noise, no sensor filter, so it is deterministic: one run per setting.
C, L and TAU_M_TRUE are assumptions (C from the 65 mm spec wheel and
200 rpm at duty 1, L a guess for the body).

  python3 tools/sim_b12.py
"""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.control.balance_core import PDController  # noqa: E402

C = 0.68           # m/s per duty (assumption: 65 mm spec wheel, 200 rpm at duty 1, no load)
L = 0.15           # m, pivot to centre of mass (assumption)
TAU_M_TRUE = 0.15  # s, motor lag in the plant (assumption; the controller is given --tau-m 0.15)
G = 9.81
BAL_DEG = -0.9
RATE = 200.0
SUB = 10           # plant steps per control tick
FALL_DEG = 35.0


def run(kv, ref_err, kp=0.1, ki=0.2, kd=0.0, max_duty=0.3, duration=45.0, th0_deg=None):
    pd = PDController(kp, kd, max_duty, BAL_DEG + ref_err, ki, RATE, kv, 0.15)
    th = math.radians(BAL_DEG if th0_deg is None else th0_deg)
    w = v = x = 0.0
    h = 1.0 / RATE / SUB
    u = 0.0
    sat = 0
    for k in range(int(duration * RATE)):
        u, _ = pd(math.degrees(th), math.degrees(w))
        sat += abs(u) >= max_duty
        for _ in range(SUB):
            a = (C * u - v) / TAU_M_TRUE
            alpha = (G * math.sin(th - math.radians(BAL_DEG)) - a) / L
            v += a * h
            x += v * h
            w += alpha * h
            th += w * h
        if abs(math.degrees(th)) > FALL_DEG:
            return {"fell_s": (k + 1) / RATE, "v": v, "x": x, "v_hat": pd.v_hat,
                    "shift": pd.theta_ref_eff - pd.theta_ref, "sat": sat / (k + 1)}
    return {"fell_s": None, "v": v, "x": x, "v_hat": pd.v_hat,
            "shift": pd.theta_ref_eff - pd.theta_ref, "sat": sat / (k + 1)}


def main():
    print(f"toy model: C {C} m/s/duty, L {L} m, tau {TAU_M_TRUE} s, Kp 0.1, Ki 0.2, Kd 0, "
          f"limit 0.3, theta_ref = {BAL_DEG} + ref_err, 45 s")
    print("(start +0.5 deg: starts 0.5 deg forward of the balance angle)")
    print(f"{'ref_err':>7} {'start':>6} {'kv':>5} | {'fell [s]':>8} {'v end':>7} {'x end':>7} "
          f"{'v_hat':>7} {'shift':>6} {'sat %':>6}")
    for ref_err, d0 in ((0.0, 0.0), (0.0, 0.5), (-0.5, 0.0), (0.5, 0.0)):
        for kv in (0.0, 1.0, 2.0, 4.0):
            r = run(kv, ref_err, th0_deg=BAL_DEG + d0)
            fell = "-" if r["fell_s"] is None else f"{r['fell_s']:.2f}"
            print(f"{ref_err:+7.1f} {d0:+6.1f} {kv:5.1f} | {fell:>8} {r['v']:+7.3f} {r['x']:+7.2f} "
                  f"{r['v_hat']:+7.3f} {r['shift']:+6.2f} {100 * r['sat']:6.1f}")


if __name__ == "__main__":
    main()
