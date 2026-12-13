"""Guided hand-tilt plan for the wheels-off B1 test (no hardware here).

A plan is a list of (target_deg, hold_s). After arming, the operator lifts
the robot and starts the plan (start(), on a second Enter); then they tilt
the body into each zone in turn, with no time limit to get there. Zones
(2026-12-13 05:40 change, the +-3 deg band around +-10 was too narrow by hand):
target > 0 -> theta >= target (forward, any amount), target < 0 -> theta <=
target (back), target 0 -> |theta| <= tol_deg (upright). The hold time counts
down only inside the zone, so leaving it pauses it. When every step
is held, the last segment "fall" asks for a slow forward tilt past the fall
limit. update() is called once per control tick and does no I/O.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from hw.limits import FALL_ANGLE_DEG

DEFAULT_PLAN = "+5:3,0:2,-5:3,0:2"
DEFAULT_TOL_DEG = 3.0  # upright zone half-width (assumption, 2026-12-13 05:21 plan)
FALL_SEG = "fall"
WAIT_SEG = "wait"
FALL_LIMIT_TEXT = f"{FALL_ANGLE_DEG:g}"  # shown to the operator; the cut-off itself is FALL_ANGLE_DEG


def parse_plan(text: str) -> list[tuple[float, float]]:
    plan = []
    for part in text.split(","):
        try:
            t, s = part.split(":")
            target, hold = float(t), float(s)
        except ValueError:
            raise ValueError(f"tilt plan step {part!r} is not <deg>:<seconds>") from None
        if not (math.isfinite(target) and math.isfinite(hold) and hold > 0):
            raise ValueError(f"tilt plan step {part!r}: need a finite angle and seconds > 0")
        plan.append((target, hold))
    if not plan:
        raise ValueError("empty tilt plan")
    return plan


def seg_label(i: int, target: float) -> str:
    return f"s{i + 1}:{target:+g}"


@dataclass
class SegStats:
    label: str
    target_deg: float | None
    hold_s: float | None
    ticks: int = 0
    in_band_s: float = 0.0
    theta_sum: float = 0.0
    u_sum: float = 0.0
    u_pos: int = 0
    u_neg: int = 0
    completed: bool = False

    def as_dict(self) -> dict:
        n = self.ticks or 1
        return {"label": self.label, "target_deg": self.target_deg, "hold_s": self.hold_s,
                "ticks": self.ticks, "in_band_s": round(self.in_band_s, 4),
                "theta_mean": self.theta_sum / n if self.ticks else None,
                "u_mean": self.u_sum / n if self.ticks else None,
                "u_pos_ticks": self.u_pos, "u_neg_ticks": self.u_neg,
                "completed": self.completed}


@dataclass
class TiltGuide:
    plan: list[tuple[float, float]]
    tol_deg: float = DEFAULT_TOL_DEG
    i: int = 0
    started: bool = False
    remaining_s: float = field(init=False)
    stats: list[SegStats] = field(init=False)

    def __post_init__(self):
        if not self.tol_deg > 0:
            raise ValueError(f"tol_deg must be > 0: {self.tol_deg!r}")
        self.stats = [SegStats(seg_label(k, t), t, h) for k, (t, h) in enumerate(self.plan)]
        self.stats.append(SegStats(FALL_SEG, None, None))
        self.remaining_s = self.plan[0][1]

    @property
    def done(self) -> bool:
        """Every hold step completed (now in the fall segment)."""
        return self.i >= len(self.plan)

    @property
    def label(self) -> str:
        return self.stats[self.i].label if self.started else WAIT_SEG

    def start(self) -> None:
        self.started = True

    def target(self) -> float | None:
        return None if self.done else self.plan[self.i][0]

    def zone(self, target: float) -> tuple[float, float]:
        if target > 0:
            return target, math.inf
        if target < 0:
            return -math.inf, target
        return -self.tol_deg, self.tol_deg

    def in_zone(self, theta: float, target: float) -> bool:
        lo, hi = self.zone(target)
        return lo <= theta <= hi

    def update(self, theta: float, u: float, dt_s: float) -> str:
        """Account one tick; returns "next" when a step was just completed, else ""."""
        if not self.started:
            return ""
        st = self.stats[self.i]
        st.ticks += 1
        st.theta_sum += theta
        st.u_sum += u
        st.u_pos += int(u > 0)
        st.u_neg += int(u < 0)
        if self.done:
            return ""
        if self.in_zone(theta, self.plan[self.i][0]):
            st.in_band_s += dt_s
            self.remaining_s -= dt_s
        if self.remaining_s <= 0:
            st.completed = True
            self.i += 1
            if not self.done:
                self.remaining_s = self.plan[self.i][1]
            return "next"
        return ""

    def banner(self) -> str:
        """One line shown when a segment begins."""
        if not self.started:
            return "== ARMED. Lift the robot, hold it upright, then press Enter to start the plan =="
        if self.done:
            return (f"== LAST: tilt FORWARD slowly past {FALL_LIMIT_TEXT} deg "
                    "(the motors cut off there) ==")
        t, h = self.plan[self.i]
        if t > 0:
            what = f"tilt FORWARD (>= {t:+g} deg, keep it under 30)"
        elif t < 0:
            what = f"tilt BACK (<= {t:+g} deg, keep it under 30)"
        else:
            what = f"return to UPRIGHT ({-self.tol_deg:+g}..{self.tol_deg:+g} deg)"
        return (f"== STEP {self.i + 1}/{len(self.plan)}: {what} and hold {h:g} s. "
                "No time limit to get there. ==")

    def prompt(self, theta: float | None) -> str:
        th = "  --  " if theta is None else f"{theta:+6.1f}"
        if not self.started:
            return f"theta {th} deg | waiting: press Enter to start the plan"
        if self.done:
            return f"theta {th} deg | tilt FORWARD slowly past {FALL_LIMIT_TEXT} deg"
        t, _ = self.plan[self.i]
        lo, hi = self.zone(t)
        goal = (f"FORWARD (>= {t:+g})" if t > 0 else f"BACK (<= {t:+g})" if t < 0
                else f"UPRIGHT ({lo:+g}..{hi:+g})")
        if theta is None:
            where = "no tilt"
        elif theta < lo:
            where = "move FORWARD"
        elif theta > hi:
            where = "move BACK"
        else:
            where = f"IN ZONE, {max(self.remaining_s, 0):.1f} s left"
        return f"theta {th} | target {goal} | {where}"

    def summary(self) -> dict:
        return {"plan": self.plan, "tol_deg": self.tol_deg, "started": self.started,
                "steps_completed": sum(s.completed for s in self.stats[:-1]),
                "steps": len(self.plan), "segments": [s.as_dict() for s in self.stats]}
