"""Guided hand-tilt plan for the wheels-off B1 test (no hardware here).

A plan is a list of (target_deg, hold_s). After arming, the operator lifts
the robot and starts the plan (start(), on a second Enter); then they tilt
the body to each target in turn, with no time limit to get there; the hold time counts down only while
|theta - target| <= tol_deg, so leaving the band pauses it. When every step
is held, the last segment "fall" asks for a slow forward tilt past the fall
limit. update() is called once per control tick and does no I/O.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

DEFAULT_PLAN = "+10:3,0:2,-10:3,0:2"
DEFAULT_TOL_DEG = 3.0  # assumption (2026-12-13 05:21 plan)
FALL_SEG = "fall"
WAIT_SEG = "wait"
FALL_LIMIT_TEXT = "35"  # shown to the operator; the cut-off itself is hw/limits.FALL_ANGLE_DEG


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
        if abs(theta - self.plan[self.i][0]) <= self.tol_deg:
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
            what = f"tilt FORWARD to {t:+g} deg"
        elif t < 0:
            what = f"tilt BACK to {t:+g} deg"
        else:
            what = "return to UPRIGHT (0 deg)"
        return (f"== STEP {self.i + 1}/{len(self.plan)}: {what} and hold {h:g} s. "
                "No time limit to get there. ==")

    def prompt(self, theta: float | None) -> str:
        th = "  --  " if theta is None else f"{theta:+6.1f}"
        if not self.started:
            return f"theta {th} deg | waiting: press Enter to start the plan"
        if self.done:
            return f"theta {th} deg | tilt FORWARD slowly past {FALL_LIMIT_TEXT} deg"
        t, _ = self.plan[self.i]
        lo, hi = t - self.tol_deg, t + self.tol_deg
        if theta is None:
            where = "no tilt"
        elif theta < lo:
            where = "move FORWARD"
        elif theta > hi:
            where = "move BACK"
        else:
            where = f"IN BAND, {max(self.remaining_s, 0):.1f} s left"
        return f"theta {th} | target {t:+g} (band {lo:+g}..{hi:+g}) | {where}"

    def summary(self) -> dict:
        return {"plan": self.plan, "tol_deg": self.tol_deg, "started": self.started,
                "steps_completed": sum(s.completed for s in self.stats[:-1]),
                "steps": len(self.plan), "segments": [s.as_dict() for s in self.stats]}
