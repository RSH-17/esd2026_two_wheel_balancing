"""LgpioDrive call-order tests with a fake lgpio (no GPIO is touched).

Run from the repo root:
  python3 -m unittest tests.test_drive -v

These check what the driver asks lgpio to do. Whether the pins really do it
is the loopback test's job (AGENTS.md section 3-8).
"""

import math
import os
import unittest

from hw.limits import MOTOR_MAX_DUTY
from src.control.drive import ALL_PINS, PWM_FREQ_HZ, EstopLatched, LgpioDrive


class FakeError(Exception):
    """Shaped like lgpio.error: text in .value, str() is repr(value)."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return repr(self.value)


class FakeLg:
    BAD_PWM_MICROS = -86

    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on  # (name, pin) that raises
        self.active = set()  # pins with an active PWM, like lgpio's tx records

    @staticmethod
    def error_text(code):
        return {-86: "bad PWM micros"}.get(code, "unknown")

    def _rec(self, name, *args):
        self.calls.append((name,) + args)
        if self.fail_on and self.fail_on == (name, args[0] if args else None):
            raise OSError("fake failure")

    def gpiochip_open(self, chip):
        self._rec("open", chip)
        return 7

    def gpiochip_close(self, h):
        self._rec("close")

    def gpio_claim_output(self, h, pin, level=0):
        assert h == 7
        self._rec("claim", pin, level)

    def gpio_free(self, h, pin):
        self._rec("free", pin)

    def tx_pwm(self, h, pin, freq, duty):
        assert h == 7
        self._rec("pwm", pin, freq, duty)
        if freq == 0:
            if pin not in self.active:  # lgpio: PWM off with none active -> -86
                raise FakeError(self.error_text(-86))
            self.active.discard(pin)
        else:
            self.active.add(pin)

    def gpio_write(self, h, pin, level):
        self._rec("write", pin, level)

    def since(self, n):
        return self.calls[n:]


def pwm_state(calls):
    """Replay the calls into pin -> ('pwm', duty) / ('low',) / ('off',)."""
    st = {}
    for c in calls:
        if c[0] == "pwm":
            st[c[1]] = ("off",) if c[2] == 0 else ("pwm", c[3])
        elif c[0] == "write":
            st[c[1]] = ("low",) if c[2] == 0 else ("high",)
    return st


class LgpioDriveTest(unittest.TestCase):
    def setUp(self):
        self.lg = FakeLg()
        self.d = LgpioDrive(lg=self.lg, sign=(1, 1))  # pin-level tests: p = u
        self.n0 = len(self.lg.calls)

    def test_init_claims_low_then_zero_pwm_on_all_pins(self):
        claims = [c for c in self.lg.calls if c[0] == "claim"]
        self.assertEqual(claims, [("claim", p, 0) for p in ALL_PINS])
        st = pwm_state(self.lg.calls)
        self.assertEqual(st, {p: ("pwm", 0.0) for p in ALL_PINS})
        self.assertTrue(all(c[2] == PWM_FREQ_HZ for c in self.lg.calls if c[0] == "pwm"))

    def test_sign_selects_pin(self):
        self.d.write(0.3, -0.2)
        st = pwm_state(self.lg.calls)
        self.assertEqual(st[12], ("pwm", 30.0))
        self.assertEqual(st[13], ("pwm", 0.0))
        self.assertEqual(st[18], ("pwm", 0.0))
        self.assertAlmostEqual(st[19][1], 20.0)

    def test_clamp_to_limit(self):
        out = self.d.write(0.9, -0.9)
        self.assertEqual(out, (MOTOR_MAX_DUTY, -MOTOR_MAX_DUTY))
        self.assertEqual(self.d.clipped, 1)
        st = pwm_state(self.lg.calls)
        self.assertAlmostEqual(st[12][1], MOTOR_MAX_DUTY * 100)
        self.assertAlmostEqual(st[19][1], MOTOR_MAX_DUTY * 100)

    def test_unchanged_command_makes_no_lgpio_call(self):
        self.d.write(0.3, 0.3)
        n = len(self.lg.calls)
        for _ in range(10):
            self.d.write(0.3, 0.3)
        self.assertEqual(len(self.lg.calls), n)

    def test_direction_change_old_pin_low_before_new_pin_starts(self):
        self.d.write(0.5, 0.0)
        n = len(self.lg.calls)
        self.d.write(-0.5, 0.0)
        calls = self.lg.since(n)
        i_off = calls.index(("pwm", 12, 0, 0))
        i_low = calls.index(("write", 12, 0))
        i_new = calls.index(("pwm", 13, PWM_FREQ_HZ, 50.0))
        self.assertLess(i_off, i_low)
        self.assertLess(i_low, i_new)
        self.assertEqual(pwm_state(self.lg.calls)[12], ("pwm", 0.0))  # back to 0 % PWM

    def test_zero_command_is_zero_pwm_not_off(self):
        self.d.write(0.5, -0.5)
        self.d.write(0.0, 0.0)
        st = pwm_state(self.lg.calls)
        self.assertEqual(st, {p: ("pwm", 0.0) for p in ALL_PINS})

    def test_stop_is_zero_pwm(self):
        self.d.write(0.5, 0.4)
        self.d.stop()
        self.assertEqual(pwm_state(self.lg.calls), {p: ("pwm", 0.0) for p in ALL_PINS})

    def test_estop_all_off_before_any_low_and_latches(self):
        self.d.write(0.5, -0.5)
        n = len(self.lg.calls)
        self.d.estop()
        calls = self.lg.since(n)
        offs = [i for i, c in enumerate(calls) if c[0] == "pwm" and c[2] == 0]
        lows = [i for i, c in enumerate(calls) if c[0] == "write" and c[2] == 0]
        self.assertEqual(len(offs), 4)
        self.assertEqual(len(lows), 4)
        self.assertLess(max(offs), min(lows))
        self.assertEqual(pwm_state(self.lg.calls), {p: ("low",) for p in ALL_PINS})
        with self.assertRaises(EstopLatched):
            self.d.write(0.1, 0.1)

    def test_estop_continues_after_a_failing_call(self):
        lg = FakeLg()
        d = LgpioDrive(lg=lg)
        lg.fail_on = ("pwm", 13)
        with self.assertRaises(RuntimeError):
            d.estop()
        lows = {c[1] for c in lg.calls if c[0] == "write" and c[2] == 0}
        self.assertEqual(lows, set(ALL_PINS))

    def test_second_estop_and_close_after_estop_do_not_raise(self):
        self.d.write(0.5, -0.5)
        self.d.estop()
        n = len(self.lg.calls)
        self.d.estop()  # every PWM already off -> lgpio says -86 on each
        self.assertEqual({c[1] for c in self.lg.since(n) if c[0] == "write" and c[2] == 0},
                         set(ALL_PINS))  # LOW still written
        self.d.close()
        self.assertEqual(self.lg.calls[-1][0], "close")

    def test_matches_the_real_lgpio_error_object(self):
        try:
            import lgpio
        except ImportError:
            self.skipTest("lgpio not installed")
        d = LgpioDrive.__new__(LgpioDrive)
        d.lg = lgpio
        self.assertTrue(d._pwm_already_off(lgpio.error(lgpio.error_text(lgpio.BAD_PWM_MICROS))))
        self.assertFalse(d._pwm_already_off(lgpio.error(lgpio.error_text(lgpio.BAD_PWM_FREQ))))
        self.assertFalse(d._pwm_already_off(OSError("bad PWM micros")))

    def test_other_pwm_off_error_still_raises(self):
        self.d.write(0.5, 0.5)
        self.lg.fail_on = ("pwm", 18)
        with self.assertRaises(RuntimeError):
            self.d.estop()

    def test_heartbeat_one_byte_per_write(self):
        r, w = os.pipe()
        try:
            d = LgpioDrive(lg=FakeLg(), heartbeat_fd=w)
            for _ in range(3):
                d.write(0.1, 0.1)
            self.assertEqual(os.read(r, 100), b"hhh")
            d.estop()
            d.close()
            self.assertEqual(os.read(r, 100), b"ss")  # stopped, after the LOW writes
        finally:
            os.close(r)
            os.close(w)

    def test_heartbeat_to_dead_supervisor_estops(self):
        r, w = os.pipe()
        os.close(r)  # supervisor gone
        lg = FakeLg()
        d = LgpioDrive(lg=lg, heartbeat_fd=w)
        try:
            with self.assertRaises(BrokenPipeError):
                d.write(0.4, 0.4)
            self.assertTrue(d.estopped)
            self.assertEqual(pwm_state(lg.calls), {p: ("low",) for p in ALL_PINS})
        finally:
            os.close(w)

    def test_non_finite_command_estops(self):
        for bad in (math.nan, math.inf, -math.inf):
            lg = FakeLg()
            d = LgpioDrive(lg=lg)
            d.write(0.4, 0.4)
            with self.assertRaises(ValueError):
                d.write(bad, 0.0)
            self.assertTrue(d.estopped)
            self.assertEqual(pwm_state(lg.calls), {p: ("low",) for p in ALL_PINS})

    def test_close_estops_then_frees(self):
        self.d.write(0.5, 0.5)
        self.d.close()
        names = [c[0] for c in self.lg.calls]
        last_low = max(i for i, c in enumerate(self.lg.calls) if c[0] == "write")
        first_free = names.index("free")
        self.assertLess(last_low, first_free)
        self.assertEqual(names[-1], "close")

    def test_positive_control_replay_detects_missing_low(self):
        """The replay helper must flag a PWM-off without LOW as not LOW."""
        st = pwm_state([("pwm", 12, 1000, 50.0), ("pwm", 12, 0, 0)])
        self.assertEqual(st[12], ("off",))
        self.assertNotEqual(st[12], ("low",))


if __name__ == "__main__":
    unittest.main()
