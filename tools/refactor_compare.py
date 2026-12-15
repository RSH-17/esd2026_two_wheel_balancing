#!/usr/bin/env python3
"""Field-level before/after comparison for refactoring commits (AGENTS.md 5-6).

The refactoring commits must not change behaviour, so compare deterministic runs
field by field instead of by hash: reuse the pi_loop test harness (scripted fake
IMU, fake lgpio, scripted typed lines) and dump every run's exit code, meta,
CSV rows, stdout and pin calls as one canonical JSON.

  dump: tools/refactor_compare.py dump OUT.json [--nudge]
  diff: tools/refactor_compare.py diff BEFORE.json AFTER.json [--expect same|diff]

Volatile fields (wall clock, temp paths, per-tick timing, queue depth, machine)
are dropped: they differ between two runs of the same code. --nudge changes kp
by 0.0001 in every scenario, the positive control that shows the comparison can
see a behaviour change at all.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from unittest import mock  # noqa: E402  (after ROOT, to keep the import block together)

import tests.test_balance_b0 as b0  # noqa: E402  (needs ROOT on the path)
from src.control import pi_loop  # noqa: E402


class FakeClock:
    """pi_loop's clock, advanced only by its own sleeps: one period per tick.

    The real clock makes the complementary filter's dt differ run to run, so two
    runs of the same code already differ in theta. pi_loop is the only module in
    this path that reads the clock (it passes `now` into BalanceCore.step).
    """

    STAMP = "2026-01-01 00:00:00 KST"

    def __init__(self, start_ns: int = 1_000_000_000):
        self.ns = start_ns

    def monotonic_ns(self) -> int:
        return self.ns

    def monotonic(self) -> float:
        return self.ns / 1e9

    def sleep(self, seconds: float) -> None:
        self.ns += int(seconds * 1e9)

    def strftime(self, fmt: str) -> str:
        return self.STAMP


KP = "0.02"
KP_NUDGED = "0.0201"

# name -> (imu script, typed-line script, extra argv, duration, probe wiring)
SCENARIOS = {
    "fall": ([(0, 3.0), (400, b0.FALL)], [(200, "")], ("--tilt-plan", "none"), "5", {5: 13}),
    "fall_backward": ([(0, -3.0), (400, -b0.FALL)], [(200, "")], ("--tilt-plan", "none"), "5", {5: 12}),
    "q_abort": ([(0, 3.0)], [(200, ""), (300, "q")], ("--tilt-plan", "none"), "5", {5: 13}),
    "arm_refused": ([(0, 8.0)], [(200, "")], ("--tilt-plan", "none"), "2", {5: 13}),
    "free_s": ([(0, 3.0)], [(200, "")], ("--tilt-plan", "none", "--free-s", "1"), "5", {5: 13}),
    "release": ([(0, 20.0), (300, 20.0), (600, 3.0)], [(200, "")],
                ("--tilt-plan", "none", "--release-deg", "20", "--kd", "0.0025", "--kv", "4.0"),
                "5", {5: 13}),
}

DROP_META = ("started", "argv")
DROP_ARGS = ("out", "calib")
DROP_APPLIED = ("python", "kernel", "cpu_governor", "i2c_clock_hz")
DROP_SUMMARY = ("dt_ms", "work_us", "step_us", "overruns")
DROP_ROW = ("t", "dt_ms", "work_us", "step_us", "q_depth")

TMP_PATH = re.compile(r"/tmp/[^\s\"']+")
VOLATILE_LINE = re.compile(r'"(dt_ms|work_us|step_us|overruns|mean|sd|p99|max)"\s*:')


def canonical_text(text: str) -> list[str]:
    """stdout minus the lines that carry per-run timing, temp paths masked."""
    return [TMP_PATH.sub("<tmp>", ln) for ln in text.splitlines()
            if not VOLATILE_LINE.search(ln)]


def canonical_meta(meta: dict) -> dict:
    out = {k: v for k, v in meta.items() if k not in DROP_META and k != "_rows"}
    if isinstance(out.get("args"), dict):
        out["args"] = {k: v for k, v in out["args"].items() if k not in DROP_ARGS}
    if isinstance(out.get("applied"), dict):
        out["applied"] = {k: v for k, v in out["applied"].items() if k not in DROP_APPLIED}
    if isinstance(out.get("summary"), dict):
        out["summary"] = {k: v for k, v in out["summary"].items() if k not in DROP_SUMMARY}
    return json.loads(TMP_PATH.sub("<tmp>", json.dumps(out, default=list, ensure_ascii=False)))


def canonical_rows(rows: list[dict]) -> list[dict]:
    return [{k: v for k, v in r.items() if k not in DROP_ROW} for r in rows]


def run_scenario(name: str, nudge: bool) -> dict:
    imu_script, lines_script, extra, duration, wired = SCENARIOS[name]
    lg = b0.ProbeLg(dict(wired))
    extra = ("--kp", KP_NUDGED if nudge else KP) + tuple(extra)
    with mock.patch.object(pi_loop, "time", FakeClock()):
        code, meta, text, lg = b0.PiLoopLgpioTest.run_real(
            object(), imu_script, lines_script, *extra, lg=lg, duration=duration)
    return {
        "exit_code": code,
        "meta": canonical_meta(meta),
        "rows": canonical_rows(meta.get("_rows", [])),
        "stdout": canonical_text(text),
        "pin_calls": json.loads(json.dumps(lg.calls, default=list)),
        "all_low_reads": lg.all_low_reads,
    }


def flatten(obj, path="", out=None) -> dict:
    out = {} if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            flatten(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            flatten(v, f"{path}[{i}]", out)
    else:
        out[path] = obj
    return out


def cmd_dump(args) -> int:
    dump = {"scenarios": {n: run_scenario(n, args.nudge) for n in SCENARIOS},
            "nudge": args.nudge, "kp": KP_NUDGED if args.nudge else KP}
    with open(args.out, "w") as f:
        json.dump(dump, f, indent=1, ensure_ascii=False)
    fields = len(flatten(dump["scenarios"]))
    print(f"dump: {args.out}  scenarios {len(SCENARIOS)}  fields {fields}  kp {dump['kp']}")
    return 0


def cmd_diff(args) -> int:
    with open(args.before) as f:
        a = json.load(f)["scenarios"]
    with open(args.after) as f:
        b = json.load(f)["scenarios"]
    fa, fb = flatten(a), flatten(b)
    both = sorted(set(fa) & set(fb))
    only_a = sorted(set(fa) - set(fb))
    only_b = sorted(set(fb) - set(fa))
    differ = [k for k in both if fa[k] != fb[k]]
    print(f"compared fields : {len(both)}")
    print(f"differing       : {len(differ)}")
    print(f"only in before  : {len(only_a)}")
    print(f"only in after   : {len(only_b)}")
    for k in differ[:args.show]:
        print(f"  DIFF {k}: {fa[k]!r} -> {fb[k]!r}")
    if len(differ) > args.show:
        print(f"  ... {len(differ) - args.show} more")
    for k in only_a[:args.show]:
        print(f"  ONLY-BEFORE {k}")
    for k in only_b[:args.show]:
        print(f"  ONLY-AFTER {k}")
    same = not differ and not only_a and not only_b
    print("verdict: identical" if same else "verdict: different")
    if args.expect == "same" and not same:
        print("FAIL: expected no difference")
        return 1
    if args.expect == "diff" and same:
        print("FAIL: expected a difference (positive control did not fire)")
        return 1
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump", help="run the scenarios and write a canonical JSON")
    d.add_argument("out")
    d.add_argument("--nudge", action="store_true", help="positive control: kp 0.02 -> 0.0201")
    d.set_defaults(func=cmd_dump)
    c = sub.add_parser("diff", help="compare two dumps field by field")
    c.add_argument("before")
    c.add_argument("after")
    c.add_argument("--show", type=int, default=20, help="how many differing fields to print")
    c.add_argument("--expect", choices=("same", "diff"), help="exit 1 unless the result matches")
    c.set_defaults(func=cmd_diff)
    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
