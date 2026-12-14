"""--free-s (end an upright run a fixed time after arming) and --demo (skip the
start-condition questions and the battery entry). B35 preregistration 1, 2026-12-15."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from src.control import balance_core, pi_loop
import tests.test_balance_b0 as b0

FALL = b0.FALL


class FreeRunTest(unittest.TestCase):
    FREE = ("--tilt-plan", "none", "--free-s", "1")
    run_real = b0.PiLoopLgpioTest.run_real  # reuse the harness without re-running its tests

    def test_free_s_ends_the_run_one_second_after_arm(self):
        code, meta, text, lg = self.run_real([(0, 3.0)], [(200, "")], *self.FREE)
        s = meta["summary"]
        self.assertEqual(code, 0, text)
        self.assertEqual(s["free_end_tick"] - s["armed_tick"], 200)  # 1 s at 200 Hz
        self.assertEqual(s["stop_tick"], s["free_end_tick"])
        self.assertEqual((s["final_state"], s["final_fault"], s["aborted"]), ("DISARMED", "", None))
        self.assertGreater(s["probe"]["high_ticks_while_armed"], 0)
        self.assertEqual(s["probe"]["high_ticks_after_stop"], 0)
        self.assertEqual(s["ticks"], s["stop_tick"] + 1 + 200)  # ended 1 s after the stop, not at 5 s
        self.assertTrue(all(st == ("low",) for st in
                            [v for p, v in __import__("tests.test_drive", fromlist=["pwm_state"])
                             .pwm_state(lg.calls).items() if p in (12, 13, 18, 19)]))
        self.assertEqual(meta["applied"]["free_s"], 1.0)
        self.assertIn("free_end", [e["event"] for e in s["events"]])

    def test_control_without_free_s_the_run_goes_on(self):
        code, meta, text, _ = self.run_real([(0, 3.0)], [(200, ""), (700, "q")], "--tilt-plan", "none")
        s = meta["summary"]
        self.assertEqual(code, 1, text)  # q
        self.assertIsNone(s["free_end_tick"])
        self.assertGreaterEqual(s["stop_tick"] - s["armed_tick"], 450)
        self.assertIsNone(meta["applied"]["free_s"])

    def test_fall_before_the_free_end_is_an_outcome(self):
        code, meta, text, _ = self.run_real([(0, 3.0), (350, FALL)], [(200, "")],
                                            "--tilt-plan", "none", "--free-s", "2")
        s = meta["summary"]
        self.assertEqual(code, 0, text)
        self.assertEqual(s["final_fault"], "fall")
        self.assertIsNone(s["free_end_tick"])

    def test_positive_control_a_free_end_that_does_not_happen_fails(self):
        with mock.patch.object(balance_core.BalanceCore, "end_trial", lambda self: False):
            code, meta, text, _ = self.run_real([(0, 3.0)], [(200, "")], *self.FREE, duration="3")
        self.assertEqual(code, 1, text)
        self.assertIn("--free-s 1 did not end the run", text)

    def test_arguments_checked(self):
        base = ["--out", "x", "--drive", "lgpio", "--switch", "on", "--setup", "t", "--kp", "0.1",
                "--tilt-plan", "none", "--duration", "100"]
        parse = pi_loop.build_parser().parse_args
        self.assertEqual(pi_loop.check_args(parse(base + ["--free-s", "60", "--demo"])), [])
        self.assertTrue(pi_loop.check_args(parse(base + ["--free-s", "100"])))
        self.assertTrue(pi_loop.check_args(parse(base + ["--free-s", "0"])))
        self.assertTrue(pi_loop.check_args(parse(base + ["--free-s", "60", "--release-steps=20,-20"])))
        self.assertTrue(pi_loop.check_args(parse(["--out", "x", "--free-s", "1"])))
        self.assertTrue(pi_loop.check_args(parse(["--out", "x", "--demo"])))


class DemoStartTest(unittest.TestCase):
    ARGS = ["--out", "x", "--drive", "lgpio", "--switch", "on", "--setup", "floor", "--kp", "0.1",
            "--tilt-plan", "none", "--free-s", "60", "--duration", "100"]

    def test_demo_asks_nothing(self):
        a = pi_loop.build_parser().parse_args(self.ARGS + ["--demo"])

        def read(prompt):
            raise AssertionError(f"asked: {prompt}")
        with redirect_stdout(io.StringIO()):
            info = pi_loop.start_info(a, read)
        self.assertEqual(info["confirm"], "skipped (demo)")
        self.assertIsNone(info["vbat_before"])
        self.assertIn("git", info)

    def test_control_without_demo_asks_six_questions_and_the_battery(self):
        a = pi_loop.build_parser().parse_args(self.ARGS)
        asked = []

        def read(prompt):
            asked.append(prompt)
            return "12.0" if "battery" in prompt else "y"
        with redirect_stdout(io.StringIO()):
            info = pi_loop.start_info(a, read)
        self.assertEqual(len(asked), 7)
        self.assertEqual(info["vbat_before"], 12.0)

    def test_control_without_demo_a_no_still_stops(self):
        a = pi_loop.build_parser().parse_args(self.ARGS)
        with redirect_stdout(io.StringIO()):
            self.assertIsNone(pi_loop.start_info(a, lambda prompt: "n"))


if __name__ == "__main__":
    unittest.main()
