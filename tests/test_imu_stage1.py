"""Stage-1 tests: conversion, filter, IMU health, arming, loop (fake IMU only).

Run from the repo root:
  python3 -m unittest discover -s tests -t . -v
"""

import csv
import io
import json
import math
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from hw.limits import FALL_ANGLE_DEG, MOTOR_MAX_DUTY
from src.control import pi_loop
from src.control.balance_core import ARMED, DISARMED, FAULT, BalanceCore
from src.control.complementary import ComplementaryFilter
from src.control.drive import NullDrive
from src.sensing import imu_monitor as im
from src.sensing.imu_calib import (CalibError, ImuCalib, accel_theta_deg, check_axes,
                                   gyro_theta_rate_dps, load_calib, tilt_inputs)
from src.sensing import mpu6050_raw as mpu
from src.sensing.imu_device import ImuConfigError, ImuSpec
from src.sensing.mpu6050_raw import RawSample

# Test values only, NOT measured calibration
CAL = dict(theta0_deg=0.0,
           fwd_axis="ax", fwd_sign=-1, fwd_offset_lsb=0.0, fwd_lsb_per_g=16384.0,
           vert_axis="az", vert_sign=-1, vert_offset_lsb=0.0, vert_lsb_per_g=16384.0,
           rate_axis="gy", rate_sign=-1, rate_bias_lsb=-22.0, rate_lsb_per_dps=131.0,
           tau_s=0.5, source="unit test")
DT = 0.005


def calib(**kw):
    return ImuCalib(**{**CAL, **kw})


class FakeImu:
    """Upright and still with a little noise; set `mode` to misbehave."""

    spec = mpu.SPEC  # the fake stands in for the MPU-6050 adapter

    def __init__(self, theta_deg=0.0):
        self.theta_deg = theta_deg
        self.mode = "ok"
        self.n = 0
        self.power = 0x00
        self.configured = 0
        self.gy_extra = 0
        self.config_error = False

    def configure(self):
        if self.config_error:
            raise ImuConfigError("fake mismatch")
        self.configured += 1
        self.power = 0x00
        return {"0x6B": "0x00"}

    def health_check(self):
        return self.power == 0x00

    def read_raw(self):
        self.n += 1
        if self.mode == "i2c":
            raise OSError("fake")
        if self.mode == "zero":
            return RawSample(0, 0, 0, 0, 0, 0, 0)
        k = 0 if self.mode == "frozen" else self.n % 7
        th = math.radians(self.theta_deg)
        return RawSample(ax=round(-16384 * math.sin(th)) + k, ay=-330, az=round(-16384 * math.cos(th)),
                         temp=-1000, gx=100 + k, gy=-22 + k + self.gy_extra, gz=-133)


class Rig:
    def __init__(self, cal=None, controller=lambda th, rate: (0.1, 0.2), fake=None, use_calib=True):
        self.fake = fake or FakeImu()
        self.mon = im.ImuMonitor(self.fake)
        self.drive = NullDrive()
        self.core = BalanceCore(self.mon, (cal or calib()) if use_calib else None, self.drive, controller)
        self.now = 100.0
        self.core.prepare(self.now)

    def step(self, n=1):
        for _ in range(n):
            self.now += DT
            s = self.core.step(self.now)
        return s

    def settle(self):
        for _ in range(1000):
            self.step()
            if self.mon.ready:
                return
        raise AssertionError("never settled")

    def armed(self):
        self.settle()
        problems = self.core.arm()
        assert not problems, problems
        s = self.step()
        assert s.state == ARMED and s.u == (0.1, 0.2), s
        return self


class OtherImu:
    """A sensor that is not an MPU-6050: other field names, 12-bit range, no temperature."""

    spec = ImuSpec(name="other", raw_fields=("x_acc", "z_acc", "pitch_rate", "roll_rate"),
                   gyro_fields=("pitch_rate", "roll_rate"), sat_fields=("pitch_rate",),
                   raw_min=-2048, raw_max=2047, settle_gyro_pp=10)

    def __init__(self):
        self.n = 0
        self.rate = 0

    def configure(self):
        return {"mode": "fake"}

    def health_check(self):
        return True

    def read_raw(self):
        from types import SimpleNamespace
        self.n += 1
        k = self.n % 3
        return SimpleNamespace(x_acc=k, z_acc=-1000 + k, pitch_rate=self.rate + k, roll_rate=k)


class TestImuSpec(unittest.TestCase):
    def test_bad_specs_refused(self):
        good = dict(name="x", raw_fields=("a", "b", "g"), gyro_fields=("g",), sat_fields=("g",),
                    raw_min=-10, raw_max=10, settle_gyro_pp=1)
        ImuSpec(**good)
        for bad in ({"raw_fields": ("a", "g")}, {"raw_fields": ("a", "a", "g")},
                    {"gyro_fields": ("gz",)}, {"sat_fields": ("gz",)}, {"raw_min": 0}):
            with self.assertRaises(ValueError, msg=bad):
                ImuSpec(**{**good, **bad})

    def test_monitor_follows_another_sensors_spec(self):
        dev = OtherImu()
        mon = im.ImuMonitor(dev)
        mon.start(0.0)
        now = 0.0
        while not mon.ready and now < 5.0:
            now += DT
            r = mon.update(now)
        self.assertTrue(mon.ready and r.valid, mon.counts)
        dev.rate = 2047  # full scale on its own sat field, a value an int16 check would pass
        now += DT
        r = mon.update(now)
        self.assertEqual((r.valid, r.fault), (False, "gyro_sat"))


class TestCalib(unittest.TestCase):
    def test_accel_full_circle_sweep(self):
        c = calib()
        for i in range(-1799, 1800):
            deg = i / 10
            th = math.radians(deg)
            got = accel_theta_deg(-16384 * math.sin(th), -16384 * math.cos(th), c)
            self.assertAlmostEqual(got, deg, places=6)

    def test_accel_offset_scale_and_theta0(self):
        c = calib(theta0_deg=1.5, fwd_offset_lsb=200, vert_offset_lsb=-1400,
                  fwd_lsb_per_g=16000, vert_lsb_per_g=16800)
        for deg in range(-170, 171):
            th = math.radians(deg + 1.5)
            got = accel_theta_deg(200 - 16000 * math.sin(th), -1400 - 16800 * math.cos(th), c)
            self.assertAlmostEqual(got, deg, places=6)

    def test_theta0_wraps(self):
        got = accel_theta_deg(0, 16384, calib(theta0_deg=-10))  # 180 deg + 10
        self.assertAlmostEqual(abs(got), 170.0, places=6)

    def test_gyro_every_int16(self):
        c, prev = calib(), None
        for gy in range(-32768, 32768):
            rate = gyro_theta_rate_dps(gy, c)
            self.assertAlmostEqual(rate, -(gy + 22) / 131.0, places=9)
            if prev is not None:
                self.assertLess(rate, prev)
            prev = rate

    def test_signs_match_recorded_tilts(self):
        # 1 s means from logs/runs/2026-11-30-imu-tilt-sign/tilt_sign.csv
        c = calib()
        self.assertGreater(accel_theta_deg(-4410, -17101, c), accel_theta_deg(20, -17818, c) + 10)
        self.assertGreater(gyro_theta_rate_dps(-431, c), 0)  # t=21 s, leaning forward
        self.assertLess(gyro_theta_rate_dps(595, c), 0)      # t=37 s, coming back

    def test_load_refuses_unmeasured_or_bad_files(self):
        bad = [{**CAL, "theta0_deg": None}, {**CAL, "tau_s": 0}, {**CAL, "source": " "},
               {**CAL, "rate_lsb_per_dps": -131}, {**CAL, "rate_bias_lsb": float("nan")},
               {**CAL, "vert_lsb_per_g": True}, {**CAL, "typo": 1},
               {k: v for k, v in CAL.items() if k != "rate_bias_lsb"}, [1],
               {**CAL, "rate_sign": 0}, {**CAL, "fwd_sign": True}, {**CAL, "vert_sign": -1.5},
               {**CAL, "rate_axis": None}, {**CAL, "fwd_axis": ""}, {**CAL, "vert_axis": "ax"}]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.json")
            with self.assertRaises(CalibError):
                load_calib(path)
            for data in bad:
                with open(path, "w") as f:
                    json.dump(data, f)
                with self.subTest(data=data), self.assertRaises(CalibError):
                    load_calib(path)
            with open(path, "w") as f:
                json.dump(CAL, f)
            self.assertEqual(load_calib(path), calib())

    def test_committed_calibration_loads_and_matches_the_mpu(self):
        c = load_calib()  # src/sensing/imu_calib.json
        self.assertEqual(check_axes(c, mpu.SPEC), [])
        self.assertEqual((c.fwd_axis, c.vert_axis, c.rate_axis), ("ax", "az", "gy"))

    def test_axes_the_imu_does_not_have_are_refused(self):
        bad = check_axes(calib(rate_axis="pitch_rate"), mpu.SPEC)
        self.assertEqual(len(bad), 1)
        self.assertIn("rate_axis 'pitch_rate'", bad[0])
        with self.assertRaises(ValueError):
            BalanceCore(im.ImuMonitor(FakeImu()), calib(fwd_axis="x_acc"), NullDrive())

    def test_remounted_axes_give_the_same_tilt(self):
        # the same pose seen by a sensor turned 90 deg about its vertical: forward is
        # now +Y (fwd ay, sign -1) and the tilt rotation is about -X (rate gx, sign +1)
        c0, c1 = calib(), calib(fwd_axis="ay", rate_axis="gx", rate_sign=1)
        for deg in (-30.0, -5.0, 0.0, 7.5, 25.0):
            th = math.radians(deg)
            ax, az = round(-16384 * math.sin(th)), round(-16384 * math.cos(th))
            gy = -22 - 655  # leaning forward at 5 dps
            r0 = RawSample(ax=ax, ay=-330, az=az, temp=0, gx=100, gy=gy, gz=0)
            r1 = RawSample(ax=-330, ay=ax, az=az, temp=0, gx=-gy - 44, gy=100, gz=0)
            self.assertEqual(tilt_inputs(r0, c0), tilt_inputs(r1, c1))

    def test_signs_are_bit_exact_with_the_old_formula(self):
        c = calib(fwd_offset_lsb=405.2, vert_offset_lsb=-1215.6, fwd_lsb_per_g=16561.5,
                  vert_lsb_per_g=16559.8, rate_bias_lsb=-20.27, theta0_deg=0.803)
        for ax, az, gy in ((-4410, -17101, -431), (20, -17818, 595), (0, -16384, -20), (16000, 300, 32767)):
            x_g = (ax - 405.2) / 16561.5
            z_g = (az + 1215.6) / 16559.8
            old = math.degrees(math.atan2(-x_g, -z_g)) - 0.803
            self.assertEqual(accel_theta_deg(ax, az, c), (old + 180.0) % 360.0 - 180.0)
            self.assertEqual(gyro_theta_rate_dps(gy, c), -(gy - -20.27) / 131.0)


class TestFilterAndDrive(unittest.TestCase):
    def test_filter_start_step_and_reset(self):
        f = ComplementaryFilter(0.5)
        self.assertEqual(f.update(5.0, 100.0, 0.0), 5.0)  # starts from the accelerometer
        a = 0.5 / 0.505
        self.assertAlmostEqual(f.update(0.0, 10.0, DT), a * 5.05)
        with self.assertRaises(ValueError):
            f.update(0.0, 0.0, 0.0)
        f.reset()
        self.assertEqual(f.update(-3.0, 0.0, 0.0), -3.0)

    def test_filter_uses_measured_dt_and_converges(self):
        f = ComplementaryFilter(0.5)
        f.update(0.0, 0.0, 0.0)
        self.assertAlmostEqual(f.update(0.0, 10.0, 0.1), (0.5 / 0.6) * 1.0)
        for _ in range(2000):
            f.update(7.0, 0.0, DT)
        self.assertAlmostEqual(f.theta, 7.0, places=3)

    def test_null_drive_clips_and_rejects_nan(self):
        d = NullDrive()
        self.assertEqual(d.write(5.0, -5.0), (MOTOR_MAX_DUTY, -MOTOR_MAX_DUTY))
        self.assertEqual(d.clipped, 1)
        with self.assertRaises(ValueError):
            d.write(float("nan"), 0.0)
        self.assertEqual(d.last, (0.0, 0.0))


class TestSettling(unittest.TestCase):
    def test_needs_min_time_and_full_window(self):
        r = Rig()
        min_ticks = round(im.SETTLE_MIN_S / DT)
        r.step(min_ticks - 1)
        self.assertEqual(len(r.mon._window), 0)
        r.settle()
        elapsed = r.now - 100.0
        self.assertGreaterEqual(elapsed, im.SETTLE_MIN_S + (im.SETTLE_WINDOW - 2) * DT)

    def test_startup_zeros_delay_but_do_not_latch(self):
        r = Rig()
        r.fake.mode = "zero"
        s = r.step(5)
        self.assertFalse(s.reading.valid)
        self.assertFalse(r.mon.faulted)
        r.fake.mode = "ok"
        r.settle()

    def test_zeros_past_min_time_latch(self):
        r = Rig()
        r.fake.mode = "zero"
        r.step(round(im.SETTLE_MIN_S / DT) + 2)
        self.assertTrue(r.mon.faulted)

    def test_moving_gyro_never_becomes_ready(self):
        r = Rig()
        for i in range(600):
            r.fake.gy_extra = 2 * mpu.SPEC.settle_gyro_pp * (i % 2)
            r.step()
            self.assertFalse(r.mon.ready)
        self.assertIn("IMU not settled", r.core.arm())

    def test_config_error_leaves_monitor_unusable(self):
        fake = FakeImu()
        fake.config_error = True
        mon = im.ImuMonitor(fake)
        with self.assertRaises(ImuConfigError):
            mon.start(0.0)
        self.assertTrue(mon.faulted)

    def test_device_readback_mismatch_is_refused(self):
        class Bus:
            def __init__(self, bad=None):
                self.regs, self.bad = {0x75: 0x68}, bad

            def write_byte_data(self, addr, reg, v):
                self.regs[reg] = v

            def read_byte_data(self, addr, reg):
                return 0x18 if reg == self.bad else self.regs[reg]

        self.assertEqual(len(mpu.Mpu6050Device(Bus()).configure()), len(mpu.CONFIG))
        with self.assertRaises(ImuConfigError):
            mpu.Mpu6050Device(Bus(bad=0x1B)).configure()


class TestArmAndFaults(unittest.TestCase):
    def assert_latched(self, r, reason):
        self.assertEqual((r.core.state, r.core.fault), (FAULT, reason))
        self.assertEqual(r.drive.last, (0.0, 0.0))
        writes = r.drive.writes
        # The sensor is healthy again, but nothing may restart by itself
        r.fake.mode, r.fake.power, r.fake.gy_extra, r.fake.theta_deg = "ok", 0x00, 0, 0.0
        s = r.step(500)
        self.assertEqual((s.state, s.u, r.drive.writes), (FAULT, (0.0, 0.0), writes))

    def assert_rearm_needs_prepare_settle_arm(self, r):
        self.assertTrue(r.core.arm())  # refused: the IMU fault is latched
        r.core.prepare(r.now)
        self.assertTrue(r.core.arm())  # refused: not settled yet
        r.settle()
        self.assertEqual(r.step(5).state, FAULT)  # settled is still not armed
        self.assertEqual(r.core.arm(), [])
        self.assertEqual(r.step().u, (0.1, 0.2))

    def test_i2c_failure_stops_on_that_tick_without_old_values(self):
        r = Rig().armed()
        r.fake.mode = "i2c"
        s = r.step()
        self.assertIsNone(s.reading.raw)
        self.assertEqual((s.theta_deg, s.gyro_dps, s.theta_acc_deg), (None, None, None))
        self.assertEqual((s.reading.valid, s.u, s.state), (False, (0.0, 0.0), FAULT))
        self.assertEqual(r.mon.counts["i2c"], 1)
        self.assert_latched(r, "i2c")
        self.assert_rearm_needs_prepare_settle_arm(r)

    def test_all_zero_stops_on_that_tick(self):
        r = Rig().armed()
        r.fake.mode = "zero"
        s = r.step()
        self.assertEqual((s.u, s.state), ((0.0, 0.0), FAULT))
        self.assert_latched(r, "all_zero")
        self.assert_rearm_needs_prepare_settle_arm(r)

    def test_frozen_values_stop(self):
        r = Rig().armed()
        r.fake.mode = "frozen"
        s = r.step(im.FROZEN_RUN)
        self.assertEqual((s.u, s.state), ((0.0, 0.0), FAULT))
        self.assert_latched(r, "frozen")
        self.assert_rearm_needs_prepare_settle_arm(r)

    def test_sleep_bit_detected_within_check_interval(self):
        r = Rig().armed()
        r.fake.power = 0x40
        r.step(im.REG_CHECK_EVERY)
        self.assert_latched(r, "register")
        self.assert_rearm_needs_prepare_settle_arm(r)

    def test_gyro_saturation_both_ends(self):
        for extra in (32767 + 22 + 10, -32768 + 22 - 10):
            with self.subTest(extra=extra):
                r = Rig().armed()
                raw = r.fake.read_raw

                def saturated(extra=extra):
                    s = raw()
                    s.gy = 32767 if extra > 0 else -32768
                    return s

                r.fake.read_raw = saturated
                self.assertEqual(r.step().state, FAULT)
                r.fake.read_raw = raw
                self.assert_latched(r, "gyro_sat")

    def test_fall_cutoff_both_directions_and_rearm(self):
        for sign in (1, -1):
            with self.subTest(sign=sign):
                r = Rig(cal=calib(tau_s=0.001)).armed()
                r.fake.theta_deg = sign * (FALL_ANGLE_DEG - 1)
                self.assertEqual(r.step(20).state, ARMED)
                r.fake.theta_deg = sign * (FALL_ANGLE_DEG + 1)
                s = r.step(20)
                self.assertEqual((s.state, s.fault, s.u), (FAULT, "fall", (0.0, 0.0)))
                self.assertTrue(r.core.arm())  # still tilted too far
                self.assert_latched(r, "fall")
                self.assertEqual(r.core.arm(), [])

    def test_end_trial_zeroes_and_rearm_rechecks(self):
        r = Rig().armed()
        w = r.drive.writes
        self.assertTrue(r.core.end_trial())
        s = r.step(10)
        self.assertEqual((s.state, s.fault, s.u), (DISARMED, "", (0.0, 0.0)))
        self.assertEqual(r.drive.writes, w + 1 + 10)   # zero writes keep the heartbeat going
        self.assertFalse(r.core.end_trial())           # only from ARMED
        r.fake.mode = "zero"                           # sensor fails while idle
        r.step(400)
        r.fake.mode = "ok"
        r.step(400)
        self.assertIn("IMU fault latched or not started", r.core.arm())  # arm() checks again
        self.assertEqual(r.step().state, DISARMED)

    def test_end_trial_does_not_leave_fault(self):
        r = Rig(cal=calib(tau_s=0.001)).armed()
        r.fake.theta_deg = FALL_ANGLE_DEG + 1
        r.step(20)
        self.assertEqual(r.core.state, FAULT)
        self.assertFalse(r.core.end_trial())
        self.assertEqual((r.core.state, r.core.fault), (FAULT, "fall"))

    def test_bad_command_stops(self):
        out = [(0.1, 0.2)]
        r = Rig(controller=lambda th, rate: out[0]).armed()
        out[0] = (float("nan"), 0.1)
        s = r.step()
        self.assertEqual((s.state, s.fault, s.u), (FAULT, "bad_command", (0.0, 0.0)))

    def test_no_calibration_means_no_tilt_and_no_arming(self):
        r = Rig(use_calib=False)
        r.settle()
        s = r.step()
        self.assertTrue(s.reading.valid)
        self.assertIsNone(s.theta_deg)
        self.assertIn("no measured calibration", r.core.arm())
        self.assertEqual((r.core.state, r.step().u), (DISARMED, (0.0, 0.0)))

    def test_prepare_while_armed_stops(self):
        r = Rig().armed()
        r.core.prepare(r.now)
        self.assertEqual((r.core.state, r.core.fault, r.drive.last), (FAULT, "restart", (0.0, 0.0)))


class TestPiLoop(unittest.TestCase):
    def run_loop(self, *extra, with_calib=True, fake=None):
        with tempfile.TemporaryDirectory() as d:
            cpath = os.path.join(d, "calib.json")
            if with_calib:
                with open(cpath, "w") as f:
                    json.dump(CAL, f)
            out = os.path.join(d, "run")
            a = pi_loop.build_parser().parse_args(
                ["--out", out, "--duration", "1.5", "--calib", cpath, *extra])
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = pi_loop.run(a, fake or FakeImu())
            if not os.path.exists(out + ".csv"):
                return code, [], {}, buf.getvalue()
            with open(out + ".csv") as f:
                rows = list(csv.DictReader(f))
            with open(out + "-meta.json") as f:
                meta = json.load(f)
            with redirect_stdout(buf):
                self.assertEqual(pi_loop.run(a, FakeImu()), 1)  # never overwrites a run
            return code, rows, meta, buf.getvalue()

    def test_no_drive_prints_settled_and_hold_mark(self):
        code, rows, meta, text = self.run_loop("--hold-mark", "1.0")
        self.assertEqual(code, 0, text)
        self.assertIn("IMU settled. Move the robot to the mat now.", text)
        self.assertIn("t = 1 s: hold still from now until the end.", text)
        self.assertLess(text.index("IMU settled"), text.index("hold still"))
        self.assertEqual(text.count("hold still"), 1)  # printed once, not on every tick

    def test_armed_run_logs_every_tick(self):
        code, rows, meta, text = self.run_loop("--arm")
        self.assertEqual(code, 0, text)
        self.assertEqual([int(r["tick"]) for r in rows], list(range(300)))
        self.assertEqual(rows[-1]["state"], ARMED)
        self.assertGreater(meta["summary"]["drive_writes"], 0)
        self.assertNotEqual(rows[-1]["theta_deg"], "")

    def test_injected_i2c_failure_faults_and_leaves_blanks(self):
        code, rows, meta, text = self.run_loop("--arm", "--inject-i2c-at", "1.2")
        self.assertEqual(code, 0, text)
        bad = rows[240]
        self.assertEqual((bad["imu_fault"], bad["state"], bad["ax"], bad["theta_deg"], bad["gyro_dps"]),
                         ("i2c", FAULT, "", "", ""))
        self.assertEqual(rows[239]["state"], ARMED)
        for r in rows[240:]:
            self.assertEqual((r["state"], float(r["u_l"]), float(r["u_r"]), r["theta_deg"], r["i2c_err"]),
                             (FAULT, 0.0, 0.0, "", "1"))

    def test_no_calibration_logs_raw_but_refuses_arm(self):
        code, rows, meta, text = self.run_loop(with_calib=False)
        self.assertEqual(code, 0, text)
        self.assertNotEqual(rows[-1]["ax"], "")
        self.assertEqual(rows[-1]["theta_deg"], "")
        code, rows, _, _ = self.run_loop("--arm", with_calib=False)
        self.assertEqual((code, rows), (1, []))

    def test_dead_sensor_fails_the_run(self):
        fake = FakeImu()
        fake.mode = "zero"
        code, _, _, text = self.run_loop(fake=fake)
        self.assertEqual(code, 1)
        self.assertIn("never produced a valid reading", text)


if __name__ == "__main__":
    unittest.main()
