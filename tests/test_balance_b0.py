"""B0: motor sign, PD law and the pi_loop real-drive path, with fakes only.

Run from the repo root:
  python3 -m unittest tests.test_balance_b0 -v

No GPIO and no IMU are touched. The fake lgpio reports a probe input as HIGH
while the motor pin it is "wired" to has a PWM duty above 0, which is how the
B1 jumper (motor output -> input GPIO) is meant to be read.
"""

import contextlib
import csv
import io
import json
import os
import queue
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from hw.limits import FALL_ANGLE_DEG, MOTOR_MAX_DUTY
from src.control import balance_core, pi_loop
from src.control.balance_core import PDController
from src.control.drive import MOTOR_SIGN, LgpioDrive
from src.control.tilt_guide import TiltGuide, parse_plan
from tests.test_drive import FakeLg, pwm_state
from tests.test_imu_stage1 import CAL, FakeImu

FALL = FALL_ANGLE_DEG + 5.0  # a scripted fall: past the cut-off, whatever its value
REL_MAX = pi_loop.RELEASE_ARM_MAX_DEG


class ProbeLg(FakeLg):
    """FakeLg plus input pins: probe pin -> the motor pin it is wired to."""

    def __init__(self, wired):
        super().__init__()
        self.wired = wired
        self.all_low_reads = 0  # probe reads taken while every motor pin was written LOW

    def gpio_claim_input(self, h, pin):
        self._rec("claim_in", pin)

    def gpio_read(self, h, pin):
        state = pwm_state(self.calls)
        self.all_low_reads += int(all(state.get(p) == ("low",) for p in (12, 13, 18, 19)))
        st = state.get(self.wired[pin], ("off",))
        return int(st[0] == "pwm" and st[1] > 0 or st[0] == "high")


class ScriptedImu(FakeImu):
    """Tilt follows a list of (from_read_count, theta_deg)."""

    def __init__(self, script):
        super().__init__(script[0][1])
        self.script = script

    def read_raw(self):
        for n, th in self.script:
            if self.n >= n:
                self.theta_deg = th
        return super().read_raw()


class GyroScriptedImu(ScriptedImu):
    """ScriptedImu plus a raw gyro offset (LSB) from a given read count."""

    def __init__(self, script, gy_from, gy_extra):
        super().__init__(script)
        self.gy_from, self.gy_set = gy_from, gy_extra

    def read_raw(self):
        if self.n >= self.gy_from:
            self.gy_extra = self.gy_set
        return super().read_raw()


class ScriptedLines:
    """Typed lines that appear once the IMU has been read n times."""

    def __init__(self, imu, script):
        self.imu = imu
        self.script = list(script)

    def get_nowait(self):
        if self.script and self.imu.n >= self.script[0][0]:
            return self.script.pop(0)[1]
        raise queue.Empty


class MotorSignTest(unittest.TestCase):
    def test_forward_command_drives_the_b_pins(self):
        self.assertEqual(MOTOR_SIGN, (-1, -1))
        lg = FakeLg()
        d = LgpioDrive(lg=lg)
        self.assertEqual(d.write(0.3, 0.2), (0.3, 0.2))  # logged in the u convention
        st = pwm_state(lg.calls)
        self.assertEqual((st[12], st[13], st[18]), (("pwm", 0.0), ("pwm", 30.0), ("pwm", 0.0)))
        self.assertAlmostEqual(st[19][1], 20.0)

    def test_positive_control_pin_sign_drives_the_a_pins(self):
        lg = FakeLg()
        LgpioDrive(lg=lg, sign=(1, 1)).write(0.3, 0.2)
        st = pwm_state(lg.calls)
        self.assertEqual((st[12], st[13]), (("pwm", 30.0), ("pwm", 0.0)))

    def test_bad_sign_refused(self):
        for bad in ((1,), (0, 1), (2, -1)):
            with self.assertRaises(ValueError):
                LgpioDrive(lg=FakeLg(), sign=bad)


class PDTest(unittest.TestCase):
    def test_signs_and_limit(self):
        pd = PDController(0.02, 0.001, 0.3)
        self.assertEqual(pd(10.0, 0.0), (0.2, 0.2))       # forward lean -> forward
        self.assertLess(pd(-5.0, 0.0)[0], 0)              # backward lean -> backward
        self.assertAlmostEqual(pd(0.0, 50.0)[0], 0.05)    # falling forward -> forward
        self.assertEqual(pd(40.0, 0.0), (0.3, 0.3))
        self.assertEqual(pd(-40.0, 0.0), (-0.3, -0.3))
        self.assertEqual(pd.clipped, 2)

    def test_theta_ref_shifts_the_law(self):
        pd = PDController(0.02, 0.001, 0.3, theta_ref=-1.85)
        self.assertEqual(pd(-1.85, 0.0), (0.0, 0.0))          # at the balance angle: no push
        self.assertAlmostEqual(pd(0.0, 0.0)[0], 0.037)        # upright = forward of balance -> forward
        self.assertLess(pd(-3.0, 0.0)[0], 0)                  # behind balance -> backward
        self.assertAlmostEqual(pd(-1.85, 50.0)[0], 0.05)      # rate term unchanged
        self.assertEqual(PDController(0.02, 0, 0.3)(10.0, 0.0), (0.2, 0.2))  # default 0 = old law
        for bad in (float("nan"), 5.01, -20.0):
            with self.assertRaises(ValueError):
                PDController(0.02, 0, 0.3, theta_ref=bad)

    def test_integral_sign_size_windup_and_reset(self):
        pd = PDController(0.0, 0.0, 0.3, theta_ref=-1.0, ki=0.1, rate_hz=200.0)
        for _ in range(200):                       # e = +1 deg for 1 s
            u = pd(0.0, 0.0)
        self.assertAlmostEqual(pd.integral, 1.0, places=9)
        self.assertAlmostEqual(u[0], 0.1, places=9)
        self.assertAlmostEqual(pd.u_i, 0.1, places=9)
        for _ in range(20000):                     # e = +10 deg for 100 s: windup limit
            u = pd(9.0, 0.0)
        self.assertAlmostEqual(pd.ki * pd.integral, 0.3, places=9)
        self.assertEqual(u[0], 0.3)
        for _ in range(200):                       # e = -2 deg for 1 s: unwinds at once
            u = pd(-3.0, 0.0)
        self.assertAlmostEqual(pd.integral, 3.0 - 2.0, places=9)
        pd.reset()
        self.assertEqual((pd.integral, pd.u_i), (0.0, 0.0))
        self.assertTrue(all(map(lambda x: x != x, pd(float("nan"), 0.0))))  # NaN out
        self.assertEqual(pd.integral, 0.0)
        old, new = PDController(0.02, 0.001, 0.3), PDController(0.02, 0.001, 0.3, ki=0.0)
        for th in (-5.0, 0.0, 3.0, 40.0):
            self.assertEqual(old(th, 7.0), new(th, 7.0))
        with self.assertRaises(ValueError):
            PDController(0.02, 0, 0.3, ki=-0.1)

    def test_speed_loop_off_is_the_old_law_field_by_field(self):
        old = PDController(0.1, 0.002, 0.3, theta_ref=-0.9, ki=0.2)
        new = PDController(0.1, 0.002, 0.3, theta_ref=-0.9, ki=0.2, kv=0.0, tau_m=0.15)
        fields = 0
        for k in range(2000):                      # 10 s of a slow swing past the limit
            th, rate = -0.9 + 6.0 * ((k % 400) / 200.0 - 1.0), 30.0 * ((k % 50) / 25.0 - 1.0)
            self.assertEqual(old(th, rate), new(th, rate))
            for f in ("integral", "u_i", "clipped", "theta_ref_eff", "v_hat"):
                self.assertEqual(getattr(old, f), getattr(new, f), f)
            fields += 2 + 5
        self.assertEqual(fields, 14000)
        self.assertEqual(new.v_hat, 0.0)
        self.assertEqual(new.theta_ref_eff, -0.9)

    def test_i_max_caps_the_integral_only(self):
        old = PDController(0.1, 0.0, 0.45, theta_ref=-0.9, ki=0.2, kv=4.0)
        same = PDController(0.1, 0.0, 0.45, theta_ref=-0.9, ki=0.2, kv=4.0, i_max=0.45)
        cap = PDController(0.1, 0.0, 0.45, theta_ref=-0.9, ki=0.2, kv=4.0, i_max=0.2)
        n = 0
        for k in range(2000):                      # default = max_duty: identical, field by field
            th = -0.9 + (3.0 if k < 1000 else -3.0)
            self.assertEqual(old(th, 0.0), same(th, 0.0))
            for f in ("integral", "u_i", "v_hat", "theta_ref_eff", "clipped"):
                self.assertEqual(getattr(old, f), getattr(same, f), f)
            n += 7
        self.assertEqual(n, 14000)
        # b13-a3 trial 2: body at e = -0.5 deg with the reference moved +1.0 deg
        for _ in range(2000):                      # 10 s: winds to the cap
            u = cap(-1.4, 0.0)
        self.assertAlmostEqual(cap.theta_ref_eff, 0.1, places=9)     # shift at its +1.0 limit
        self.assertAlmostEqual(cap.u_i, -0.2, places=12)
        self.assertAlmostEqual(u[0], 0.1 * (-1.4 - 0.1) - 0.2, places=9)   # -0.35: P keeps room
        for _ in range(2000):
            u_old = old(-1.4, 0.0)
        self.assertEqual(u_old[0], -0.45)          # without the cap the output saturates
        for bad in (0.0, -0.1, 0.46, float("nan")):
            with self.assertRaises(ValueError):
                PDController(0.1, 0.0, 0.45, ki=0.2, i_max=bad)

    def test_speed_estimate_follows_the_command_with_tau(self):
        # kd only: u = 0.001 * 100 = 0.1 every tick, whatever the reference does
        pd = PDController(0.0, 0.001, 0.3, kv=1.0, tau_m=0.15, rate_hz=200.0)
        for _ in range(30):                        # one tau = 30 ticks
            pd(0.0, 100.0)
        self.assertAlmostEqual(pd.v_hat, 0.1 * (1 - (1 - 1 / 30) ** 30), places=12)
        for _ in range(970):                       # 5 s in all
            pd(0.0, 100.0)
        self.assertAlmostEqual(pd.v_hat, 0.1, places=6)

    def test_rolling_backward_moves_the_reference_forward(self):
        pd = PDController(0.1, 0.001, 0.3, theta_ref=-0.9, kv=1.0, tau_m=0.15)
        for _ in range(200):                       # falling backward: u < 0, wheels roll back
            u = pd(-0.9, -100.0)
        self.assertLess(pd.v_hat, 0)
        self.assertGreater(pd.theta_ref_eff, -0.9)  # reference moved forward
        ref = PDController(0.1, 0.001, 0.3, theta_ref=-0.9)
        for _ in range(200):
            u0 = ref(-0.9, -100.0)
        # with the body held at -0.9 it is now behind the moved reference, so the
        # wheels first run further back: that tips the body forward of the old
        # balance angle, and holding that lean then needs forward drive (the
        # inverted pendulum's wrong-way first step); whether the whole loop then
        # slows the roll is a model / floor question, not this test's
        self.assertLess(u[0], u0[0])
        fwd = PDController(0.1, 0.001, 0.3, theta_ref=-0.9, kv=1.0)
        for _ in range(200):
            fwd(-0.9, 100.0)
        self.assertLess(fwd.theta_ref_eff, -0.9)    # and the other way round

    def test_integral_uses_the_moved_reference(self):
        # theta stays at theta_ref = 0, so only the moved reference can make e != 0
        pd = PDController(0.0, 0.001, 0.3, ki=0.1, kv=1.0)
        for _ in range(200):
            pd(0.0, 100.0)                          # u > 0 -> v_hat > 0 -> theta_ref_eff < 0
        self.assertLess(pd.theta_ref_eff, 0.0)
        self.assertGreater(pd.integral, 0.0)        # e = 0 - theta_ref_eff > 0 was integrated

    def test_reference_shift_is_clipped_and_reset_on_arm(self):
        pd = PDController(0.0, 0.001, 0.3, theta_ref=-0.9, kv=100.0)
        for _ in range(1000):
            pd(0.0, -100.0)                         # v_hat -> -0.1, -kv * v_hat = +10 deg
        pd(0.0, -100.0)
        self.assertAlmostEqual(pd.theta_ref_eff, -0.9 + balance_core.REF_SHIFT_MAX_DEG, places=12)
        pd.reset()
        self.assertEqual((pd.v_hat, pd.theta_ref_eff, pd.integral), (0.0, -0.9, 0.0))
        self.assertTrue(all(map(lambda x: x != x, pd(float("nan"), 0.0))))
        self.assertEqual(pd.v_hat, 0.0)             # a NaN tick does not feed v_hat
        for kv, tau in ((-0.1, 0.15), (float("nan"), 0.15), (1.0, 0.0), (1.0, 0.004),
                        (1.0, float("inf"))):
            with self.assertRaises(ValueError):
                PDController(0.1, 0, 0.3, kv=kv, tau_m=tau)

    def test_bad_settings_refused(self):
        for kp, kd, m in ((-0.1, 0, 0.3), (0.1, -1, 0.3), (float("nan"), 0, 0.3),
                          (0.1, 0, 0.0), (0.1, 0, MOTOR_MAX_DUTY + 0.01)):
            with self.assertRaises(ValueError):
                PDController(kp, kd, m)


class PiLoopLgpioTest(unittest.TestCase):
    """Settles in about 120 reads; Enter at read 200 (theta 3 deg -> u 0.06,
    pin 13), fall past FALL_ANGLE_DEG at read 400."""

    def run_real(self, imu_script, lines_script, *extra, lg=None, duration="5", imu=None):
        imu = imu or ScriptedImu(imu_script)
        lg = lg or ProbeLg({5: 13})
        with tempfile.TemporaryDirectory() as d:
            cpath = os.path.join(d, "calib.json")
            with open(cpath, "w") as f:
                json.dump(CAL, f)
            out = os.path.join(d, "run")
            a = pi_loop.build_parser().parse_args(
                ["--out", out, "--duration", duration, "--calib", cpath, "--drive", "lgpio",
                 "--switch", "on", "--setup", "test", "--kp", "0.02", "--probe-pin", "5",
                 *(extra or ("--tilt-plan", "none"))])
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = pi_loop.run(a, imu, lg=lg, lines=ScriptedLines(imu, lines_script),
                                   start_info={"vbat_before": 12.0})
            meta = {}
            if os.path.exists(out + "-meta.json"):
                with open(out + "-meta.json") as f:
                    meta = json.load(f)
                with open(out + ".csv") as f:
                    meta["_rows"] = list(csv.DictReader(f))
            return code, meta, buf.getvalue(), lg

    def test_fall_cuts_off_and_the_probe_goes_low(self):
        code, meta, text, lg = self.run_real([(0, 3.0), (400, FALL)], [(200, "")])
        s = meta["summary"]
        self.assertEqual(code, 0, text)
        self.assertEqual((s["final_fault"], s["aborted"]), ("fall", None))
        self.assertIsNotNone(s["armed_tick"])
        self.assertGreater(s["stop_tick"], s["armed_tick"])
        self.assertGreater(s["probe"]["high_ticks_while_armed"], 0)
        self.assertEqual(s["probe"]["ticks_after_stop"], 200)  # 1 s at 200 Hz
        self.assertEqual(s["probe"]["high_ticks_after_stop"], 0)
        self.assertLess(s["ticks"], 1000)  # the run ended after the stop
        # the stop tick itself (estop runs before its probe read) + 200 ticks after it
        self.assertEqual(lg.all_low_reads, 201)  # estop wrote LOW, not 0 % duty only
        st = pwm_state(lg.calls)
        self.assertTrue(all(st[p] == ("low",) for p in (12, 13, 18, 19)), st)
        self.assertEqual(meta["applied"]["motor_sign"], [-1, -1])
        self.assertEqual(meta["applied"]["controller"]["kp"], 0.02)

    def test_backward_lean_drives_the_other_pin(self):
        lg = ProbeLg({5: 12})
        code, meta, text, _ = self.run_real([(0, -3.0), (400, -FALL)], [(200, "")], lg=lg)
        self.assertEqual(code, 0, text)
        self.assertGreater(meta["summary"]["probe"]["high_ticks_while_armed"], 0)

    def test_q_stops_and_exits_1(self):
        code, meta, text, _ = self.run_real([(0, 3.0)], [(200, ""), (300, "q")])
        s = meta["summary"]
        self.assertEqual(code, 1, text)
        self.assertEqual((s["aborted"], s["final_fault"]), ("q typed", "abort"))
        self.assertEqual(s["probe"]["high_ticks_after_stop"], 0)

    def test_arm_refused_when_tilted(self):
        code, meta, text, _ = self.run_real([(0, 8.0)], [(200, "")], duration="2")
        self.assertEqual(code, 1)
        self.assertIn("arm_refused", [e["event"] for e in meta["summary"]["events"]])
        self.assertIn("never armed", text)

    def test_positive_control_dead_stop_path_is_caught(self):
        def no_estop(self):
            self.estopped = True
        with mock.patch.object(LgpioDrive, "stop", lambda self: None), \
                mock.patch.object(LgpioDrive, "estop", no_estop):
            code, meta, text, _ = self.run_real([(0, 3.0), (400, FALL)], [(200, "")])
        self.assertEqual(code, 1)
        self.assertIn("HIGH in", text)

    def test_positive_control_no_fall_limit_is_caught(self):
        with mock.patch.object(balance_core, "FALL_ANGLE_DEG", 90.0):
            code, meta, text, _ = self.run_real([(0, 3.0), (400, FALL)], [(200, "")])
        self.assertNotEqual(meta["summary"]["final_fault"], "fall")

    def run_sat(self, sat_from_read):
        """Fall at read 400 (cut-off near tick 600); gyro -32768 from `sat_from_read` on."""
        orig = ScriptedImu.read_raw

        def read_raw(imu):
            if imu.n + 1 >= sat_from_read:
                imu.gy_extra = -40000
            return orig(imu)
        with mock.patch.object(ScriptedImu, "read_raw", read_raw):
            return self.run_real([(0, 3.0), (400, FALL)], [(200, "")])

    def test_gyro_saturation_after_the_stop_is_a_note(self):
        code, meta, text, _ = self.run_sat(620)
        s = meta["summary"]
        self.assertEqual(code, 0, text)
        self.assertEqual(s["final_fault"], "fall")
        self.assertGreater(s["imu_fault_counts"]["gyro_sat"], 0)
        self.assertGreater(s["imu_fault_tick"], s["stop_tick"])
        self.assertTrue(s["imu_fault_after_stop"])
        self.assertIn("after the stop", text)

    def test_positive_control_gyro_saturation_while_armed_fails(self):
        code, meta, text, _ = self.run_sat(300)
        s = meta["summary"]
        self.assertEqual(code, 1, text)
        self.assertEqual(s["final_fault"], "gyro_sat")
        self.assertEqual(s["imu_fault_tick"], s["stop_tick"])
        self.assertFalse(s["imu_fault_after_stop"])
        self.assertIn("unexpected fault", text)

    def test_theta_ref_reaches_the_drive_and_the_meta(self):
        # held still at theta -1 deg, stopped with q: probe on the forward pin 13
        script = ([(0, -1.0)], [(200, ""), (400, "q")])
        code, meta, text, _ = self.run_real(*script, "--tilt-plan", "none", "--theta-ref", "-2")
        self.assertEqual(code, 1, text)  # q always exits 1
        self.assertEqual(meta["summary"]["aborted"], "q typed")
        self.assertEqual(meta["applied"]["controller"]["theta_ref"], -2.0)
        # theta -1 is forward of the -2 balance angle: u = 0.02 * (+1) drives forward
        self.assertGreater(meta["summary"]["probe"]["high_ticks_while_armed"], 150)
        # control: same script without theta_ref drives backward (u = -0.02), pin 13 stays LOW
        _, meta0, text0, _ = self.run_real(*script)
        self.assertEqual(meta0["applied"]["controller"]["theta_ref"], 0.0)
        self.assertEqual(meta0["summary"]["probe"]["high_ticks_while_armed"], 0, text0)

    def test_integral_runs_only_while_armed_and_is_logged(self):
        # still at theta -1 deg, theta_ref -2 (e = +1), Enter at read 200, q at read 600
        code, meta, text, _ = self.run_real([(0, -1.0)], [(200, ""), (600, "q")],
                                            "--tilt-plan", "none", "--theta-ref", "-2",
                                            "--ki", "0.05")
        self.assertEqual(code, 1, text)  # q
        c = meta["applied"]["controller"]
        self.assertEqual((c["law"], c["ki"], c["i_dt_s"]), ("pid", 0.05, 0.005))
        rows = meta["_rows"]
        armed = [r for r in rows if r["state"] == "ARMED"]
        before = [r for r in rows if r["state"] == "DISARMED"]
        self.assertTrue(all(float(r["u_i"]) == 0.0 for r in before))
        n = len(armed)
        self.assertGreater(n, 300)
        # u_i grows about 0.05 * 1 deg * 0.005 s per armed tick
        self.assertAlmostEqual(float(armed[-1]["u_i"]), 0.05 * 0.005 * n, delta=0.05 * 0.005 * 20)
        self.assertGreater(float(armed[-1]["u_l"]), float(armed[0]["u_l"]) + 0.05)
        _, meta0, _, _ = self.run_real([(0, -1.0)], [(200, ""), (600, "q")],
                                       "--tilt-plan", "none", "--theta-ref", "-2")
        self.assertEqual(meta0["applied"]["controller"]["law"], "pd")
        self.assertTrue(all(float(r["u_i"]) == 0.0 for r in meta0["_rows"]))

    def test_speed_loop_is_logged_and_in_the_meta(self):
        # still at theta -1, theta_ref -2: u > 0 forward, so v_hat > 0 and the reference moves back
        script = ([(0, -1.0)], [(200, ""), (600, "q")])
        code, meta, text, _ = self.run_real(*script, "--tilt-plan", "none", "--theta-ref", "-2",
                                            "--kv", "1.0", "--tau-m", "0.15")
        self.assertEqual(code, 1, text)  # q
        c = meta["applied"]["controller"]
        self.assertEqual((c["kv"], c["tau_m"], c["ref_shift_max_deg"]),
                         (1.0, 0.15, balance_core.REF_SHIFT_MAX_DEG))
        rows = meta["_rows"]
        before = [r for r in rows if r["state"] == "DISARMED"]
        armed = [r for r in rows if r["state"] == "ARMED"]
        self.assertGreater(len(armed), 300)
        self.assertTrue(all(float(r["v_hat"]) == 0.0 for r in before))
        self.assertTrue(all(float(r["theta_ref_eff"]) == -2.0 for r in before))
        self.assertGreater(float(armed[-1]["v_hat"]), 0.015)
        self.assertLess(float(armed[-1]["theta_ref_eff"]), -2.0)
        self.assertGreater(float(armed[-1]["u_l"]), float(armed[0]["u_l"]))
        self.assertEqual(c["i_max"], 0.3)  # default = max_duty
        _, meta0, _, _ = self.run_real(*script, "--tilt-plan", "none", "--theta-ref", "-2",
                                       "--i-max", "0.2")
        self.assertEqual(meta0["applied"]["controller"]["i_max"], 0.2)
        self.assertEqual(meta0["applied"]["controller"]["kv"], 0.0)
        self.assertTrue(all(float(r["v_hat"]) == 0.0 for r in meta0["_rows"]))
        self.assertTrue(all(float(r["theta_ref_eff"]) == -2.0 for r in meta0["_rows"]))

    REL = ("--tilt-plan", "none", "--theta-ref", "-0.9", "--release-deg", "3")

    def test_release_start_arms_inside_the_band_and_logs_it(self):
        # held at theta 2.1 = theta_ref -0.9 + 3, still: Enter arms, q later
        code, meta, text, _ = self.run_real([(0, 2.1)], [(200, ""), (400, "q")], *self.REL)
        self.assertEqual(code, 1, text)  # q
        arm = [e for e in meta["summary"]["events"] if e["event"] == "arm"]
        self.assertEqual(len(arm), 1, text)
        self.assertAlmostEqual(arm[0]["e"], 3.0, delta=0.3)
        self.assertLess(abs(arm[0]["gyro_dps"]), 1.0)
        self.assertEqual(meta["applied"]["release"],
                         {"deg": 3.0, "steps": [3.0], "tol": 0.5,
                          "gyro_max_dps": pi_loop.RELEASE_GYRO_MAX_DPS,
                          "arm_max_deg": pi_loop.RELEASE_ARM_MAX_DEG})
        self.assertIn("READY: Enter", text)

    def test_release_start_refused_outside_the_band(self):
        # theta 0.5: e = +1.4, not +3 +- 0.5 -> refused, never armed
        code, meta, text, _ = self.run_real([(0, 0.5)], [(200, ""), (400, "q")], *self.REL)
        s = meta["summary"]
        self.assertIsNone(s["armed_tick"], text)
        refused = [e for e in s["events"] if e["event"] == "arm_refused"]
        self.assertEqual(len(refused), 1)
        self.assertTrue(any("not within +3.00" in w for w in refused[0]["why"]), refused)
        self.assertEqual(s["drive_writes"], 0)
        # control: the same pose without --release-deg arms
        _, meta0, _, _ = self.run_real([(0, 0.5)], [(200, ""), (400, "q")],
                                       "--tilt-plan", "none", "--theta-ref", "-0.9")
        self.assertIsNotNone(meta0["summary"]["armed_tick"])
        self.assertIsNone(meta0["applied"]["release"])

    def test_release_start_refused_while_moving(self):
        # in the band but the gyro reads about 20 dps (2620 LSB) from read 190
        imu = GyroScriptedImu([(0, 2.1)], 190, 2620)
        code, meta, text, _ = self.run_real(None, [(200, ""), (400, "q")], *self.REL, imu=imu)
        s = meta["summary"]
        self.assertIsNone(s["armed_tick"], text)
        refused = [e for e in s["events"] if e["event"] == "arm_refused"]
        self.assertTrue(any("gyro" in w for w in refused[0]["why"]), refused)
        # control: the same pose held still arms
        code, meta, text, _ = self.run_real([(0, 2.1)], [(200, ""), (400, "q")], *self.REL)
        self.assertIsNotNone(meta["summary"]["armed_tick"], text)

    def test_release_arguments_checked(self):
        base = ["--out", "x", "--drive", "lgpio", "--switch", "on", "--setup", "t", "--kp", "0.1",
                "--tilt-plan", "none", "--theta-ref", "-0.9"]
        ok = pi_loop.build_parser().parse_args(base + ["--release-deg", "3"])
        self.assertEqual(pi_loop.check_args(ok), [])
        ok = pi_loop.build_parser().parse_args(base + ["--release-steps", "7,8,9,10"])
        self.assertEqual(pi_loop.check_args(ok), [])
        for extra in (["--release-deg", str(REL_MAX + 0.5)], ["--release-deg", str(-(REL_MAX - 0.5))],
                      ["--release-steps", f"7,8,9,{REL_MAX + 0.5}"], ["--release-steps", "7,x"],
                      ["--release-steps", "7,nan"], ["--release-deg", "3", "--release-steps", "7"],
                      ["--release-deg", "3", "--release-tol", "0"],
                      ["--release-deg", "3", "--tilt-plan", "3:1"]):
            a = pi_loop.build_parser().parse_args(base + extra)
            self.assertTrue(pi_loop.check_args(a), extra)
        a = pi_loop.build_parser().parse_args(["--out", "x", "--kp", "0.1", "--release-deg", "3"])
        self.assertIn("--release-deg is for --drive lgpio with --kp", pi_loop.check_args(a))

    LADDER = ("--tilt-plan", "none", "--theta-ref", "-0.9", "--release-steps", "7,8")

    def run_ladder(self, imu_script, lines_script, *extra, mutate=None):
        r, w = os.pipe()
        os.set_blocking(w, False)
        try:
            with mock.patch.dict(os.environ, {pi_loop.HEARTBEAT_ENV: str(w)}):
                ctx = mock.patch.object(*mutate) if mutate else contextlib.nullcontext()
                with ctx:
                    out = self.run_real(imu_script, lines_script, *(extra or self.LADDER))
            os.close(w)
            w = None
            hb = b""
            while chunk := os.read(r, 65536):
                hb += chunk
        finally:
            os.close(r)
            if w is not None:
                os.close(w)
        return (*out, hb)

    # trial 1 at theta 6.1 (e +7), Enter ends it, tilt to 7.1 (e +8), trial 2 falls
    # (the tilt estimate needs a few hundred reads to follow a step: complementary filter)
    LADDER_IMU = [(0, 6.1), (310, 7.1), (700, FALL)]
    LADDER_KEYS = [(200, ""), (300, ""), (600, "")]

    def test_ladder_two_trials_then_fall(self):
        code, meta, text, _, hb = self.run_ladder(self.LADDER_IMU, self.LADDER_KEYS)
        s = meta["summary"]
        t = s["trials"]
        self.assertEqual([x["target"] for x in t], [7.0, 8.0], text)
        self.assertEqual([x["end"] for x in t], ["enter", "fault fall"])
        self.assertAlmostEqual(t[0]["e0"], 7.0, delta=0.3)
        self.assertAlmostEqual(t[1]["e0"], 8.0, delta=0.3)
        self.assertEqual(s["final_fault"], "fall")
        self.assertEqual(code, 0, text)  # the fall cut-off is the expected end
        rows = meta["_rows"]
        r7 = [r for r in rows if r["seg"] == "r7"]
        r8 = [r for r in rows if r["seg"] == "r8"]
        self.assertGreater(len(r7), 90)
        self.assertGreater(len(r8), 90)
        self.assertTrue(all(r["state"] == "ARMED" for r in r7[:-1]))
        self.assertTrue(all(float(r["u_l"]) > 0 for r in r7[:-1]))
        gap = [r for r in rows if t[0]["end_tick"] < int(r["tick"]) < t[1]["arm_tick"]]
        self.assertGreater(len(gap), 100)
        self.assertTrue(all(r["state"] == "DISARMED" and float(r["u_l"]) == 0.0 for r in gap))
        self.assertTrue(all(int(r["probe"]) == 0 for r in gap[2:]))   # pin LOW between trials
        # one heartbeat per write, and the writes kept going between the trials
        self.assertEqual(hb.count(b"h"), s["drive_writes"])
        armed_ticks = sum(1 for r in rows if r["state"] == "ARMED")
        self.assertGreaterEqual(s["drive_writes"], armed_ticks + len(gap))

    def test_positive_control_stop_between_trials_sends_no_heartbeat(self):
        # mutation: the idle output uses stop() (no heartbeat) instead of write(0, 0)
        orig = balance_core.BalanceCore.step

        def step(core, now):
            core.hold_zero = False
            return orig(core, now)
        _, meta, text, _, hb = self.run_ladder(self.LADDER_IMU, self.LADDER_KEYS,
                                               mutate=(balance_core.BalanceCore, "step", step))
        rows = meta["_rows"]
        t = meta["summary"]["trials"]
        gap = [r for r in rows if t[0]["end_tick"] < int(r["tick"]) < t[1]["arm_tick"]]
        armed_ticks = sum(1 for r in rows if r["state"] == "ARMED")
        self.assertLess(meta["summary"]["drive_writes"], armed_ticks + len(gap))

    def test_ladder_done_ends_cleanly_and_wrong_target_is_refused(self):
        # trial 2 first tried at e +7 (target +8): refused; then tilted to e +8 and ended
        imu = [(0, 6.1), (410, 7.1)]
        keys = [(200, ""), (300, ""), (400, ""), (700, ""), (800, "")]
        code, meta, text, _, _ = self.run_ladder(imu, keys)
        s = meta["summary"]
        self.assertEqual(code, 0, text)
        self.assertEqual([x["end"] for x in s["trials"]], ["enter", "enter"])
        self.assertEqual(s["events"][-1]["event"], "estop (release steps done)")
        refused = [e for e in s["events"] if e["event"] == "arm_refused"]
        self.assertEqual(len(refused), 1)
        self.assertTrue(any("not within +8.00" in w for w in refused[0]["why"]), refused)
        self.assertEqual(s["probe"]["high_ticks_after_stop"], 0)

    def test_upright_arm_still_limited_to_5_deg(self):
        code, meta, text, _ = self.run_real([(0, 6.1)], [(200, ""), (400, "q")],
                                            "--tilt-plan", "none", "--theta-ref", "-0.9")
        s = meta["summary"]
        self.assertIsNone(s["armed_tick"], text)
        refused = [e for e in s["events"] if e["event"] == "arm_refused"]
        self.assertTrue(any(f"not within {pi_loop.ARM_MAX_DEG} deg" in w for w in refused[0]["why"]))

    def test_bad_arguments_refused(self):
        a = pi_loop.build_parser().parse_args(["--out", "x", "--drive", "lgpio", "--switch", "on",
                                               "--setup", "t"])
        self.assertIn("--drive lgpio needs --kp", pi_loop.check_args(a))
        a = pi_loop.build_parser().parse_args(["--out", "x", "--probe-pin", "5"])
        self.assertTrue(pi_loop.check_args(a))
        a = pi_loop.build_parser().parse_args(["--out", "x", "--kv", "1.0"])
        self.assertIn("--kv needs --kp", pi_loop.check_args(a))



class TiltGuideTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_plan("+10:3,0:2,-10:3"), [(10.0, 3.0), (0.0, 2.0), (-10.0, 3.0)])
        for bad in ("", "10", "10:0", "x:1", "10:nan"):
            with self.assertRaises(ValueError):
                parse_plan(bad)

    def test_hold_counts_only_inside_the_band(self):
        g = TiltGuide([(10.0, 0.1), (-10.0, 0.1)], tol_deg=3.0)
        for _ in range(100):  # not started: in the band but nothing counts
            self.assertEqual(g.update(10.0, 0.2, 0.005), "")
        self.assertEqual((g.label, g.stats[0].ticks, g.remaining_s), ("wait", 0, 0.1))
        self.assertIn("press Enter", g.prompt(0.0))
        g.start()
        self.assertIn("STEP 1/2: tilt FORWARD (>= +10", g.banner())
        self.assertIn("move FORWARD", g.prompt(5.0))
        self.assertIn("IN ZONE", g.prompt(25.0))  # forward zone has no upper bound
        for th in (5.0, 9.9, -12.0):  # short of the zone or the wrong way: never advances
            for _ in range(50):
                self.assertEqual(g.update(th, 0.1, 0.005), "")
        self.assertEqual((g.i, g.stats[0].in_band_s), (0, 0.0))
        ev = [g.update(18.0, 0.3, 0.005) for _ in range(20)]
        self.assertEqual(ev.count("next"), 1)
        self.assertEqual(g.label, "s2:-10")
        self.assertIn("move BACK", g.prompt(-9.0))
        for _ in range(50):  # forward lean during a back step: no time
            g.update(12.0, 0.24, 0.005)
        self.assertFalse(g.done)
        for _ in range(20):
            g.update(-25.0, -0.3, 0.005)
        self.assertTrue(g.done)
        self.assertEqual(g.label, "fall")
        self.assertIn("LAST", g.banner())
        self.assertIn("FORWARD", g.prompt(0.0))
        sm = g.summary()
        self.assertEqual(sm["steps_completed"], 2)
        self.assertEqual((sm["segments"][0]["u_pos_ticks"], sm["segments"][1]["u_neg_ticks"]),
                         (170, 20))

    def test_upright_zone_is_two_sided(self):
        g = TiltGuide([(0.0, 0.05)], tol_deg=3.0)
        g.start()
        for th in (3.5, -3.5):
            for _ in range(20):
                g.update(th, 0.0, 0.005)
        self.assertFalse(g.done)
        for _ in range(11):  # 0.05 s plus one tick (float sum of 0.005 steps)
            g.update(-2.9, 0.0, 0.005)
        self.assertTrue(g.done)


class PiLoopGuidedTest(PiLoopLgpioTest):
    """Arm at read 200 (0 deg), start the plan at 230; +10 from read 260, 0 from 500,
    -10 from 700, 40 from 950."""
    SCRIPT = [(0, 0.0), (260, 10.0), (500, 0.0), (700, -10.0), (950, FALL)]
    PLAN = ("--tilt-plan", "+5:0.5,0:0.3,-5:0.5")

    def test_guided_plan_then_fall(self):
        code, meta, text, _ = self.run_real(self.SCRIPT, [(200, ""), (230, "")], *self.PLAN, duration="8")
        s = meta["summary"]
        self.assertEqual(code, 0, text)
        g = s["tilt_guide"]
        self.assertEqual((g["steps_completed"], s["final_fault"]), (3, "fall"))
        seg = {x["label"]: x for x in g["segments"]}
        self.assertGreater(seg["s1:+5"]["u_pos_ticks"], 0)
        self.assertGreater(seg["s3:-5"]["u_neg_ticks"], 0)
        self.assertEqual([e["to"] for e in s["events"] if e["event"] == "next"],
                         ["s2:+0", "s3:-5", "fall"])
        self.assertEqual([e["event"] for e in s["events"]][:2], ["arm", "plan_start"])

    def test_positive_control_no_second_enter_never_counts(self):
        code, meta, text, _ = self.run_real(self.SCRIPT, [(200, "")], *self.PLAN, duration="8")
        g = meta["summary"]["tilt_guide"]
        self.assertEqual(code, 1)
        self.assertIn("tilt plan never started", text)
        self.assertEqual((g["started"], g["steps_completed"], g["segments"][0]["ticks"]), (False, 0, 0))

    def test_positive_control_skipped_step_fails(self):
        script = [(0, 0.0), (260, 10.0), (500, 0.0), (950, FALL)]  # never leans back
        code, meta, text, _ = self.run_real(script, [(200, ""), (230, "")], *self.PLAN, duration="8")
        self.assertEqual(code, 1)
        self.assertIn("tilt plan not completed: 2 of 3", text)

    # the inherited tests run without a plan; skip re-running them here
    test_fall_cuts_off_and_the_probe_goes_low = None
    test_backward_lean_drives_the_other_pin = None
    test_q_stops_and_exits_1 = None
    test_arm_refused_when_tilted = None
    test_positive_control_dead_stop_path_is_caught = None
    test_positive_control_no_fall_limit_is_caught = None
    test_bad_arguments_refused = None


if __name__ == "__main__":
    unittest.main()
