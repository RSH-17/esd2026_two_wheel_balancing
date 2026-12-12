"""tools/motor_open_loop.py tests with a fake lgpio and a fake clock (no GPIO touched).

Run from the repo root:
  python3 -m unittest tests.test_motor_open_loop -v
"""

import os
import queue
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import motor_open_loop as mol  # noqa: E402
from hw.limits import MOTOR_MAX_DUTY  # noqa: E402
from src.control.drive import HEARTBEAT_ENV, LgpioDrive  # noqa: E402
from tests.test_drive import FakeLg  # noqa: E402


class FakeClock:
    def __init__(self):
        self.ns = 1_000_000_000

    def __call__(self):
        return self.ns

    def sleep(self, s):
        self.ns += int(s * 1e9)


def script_feeder(clock, lines, script):
    """script: phase -> list of (seconds_into_phase, text), consumed per segment."""
    state = {"seg": None, "phase": None, "t0": None, "todo": []}

    start = clock.ns

    def on_tick(r):
        clock.ns += 1000  # 1 us of work per tick
        if clock.ns - start > 1200e9:  # fail instead of hanging if a wait never ends
            raise AssertionError(f"still running after 1200 s (seg {r.seg_i}, {r.phase})")
        key = (r.seg_i, r.phase)
        if key != (state["seg"], state["phase"]):
            state.update(seg=r.seg_i, phase=r.phase, t0=clock.ns,
                         todo=list(script.get((r.seg_i, r.phase), script.get(r.phase, []))))
        while state["todo"] and clock.ns - state["t0"] >= state["todo"][0][0] * 1e9:
            lines.put((clock.ns, state["todo"].pop(0)[1]))
    return on_tick


def make_runner(mode, script, hb_fd=None):
    clock = FakeClock()
    lines = queue.Queue()
    rows = []
    lg = FakeLg()
    drive = LgpioDrive(lg, heartbeat_fd=hb_fd)
    r = mol.Runner(drive, mol.build_schedule(mode), lines, rows.append, imu=None,
                   clock_ns=clock, sleep=clock.sleep, say=lambda *a: None,
                   on_tick=script_feeder(clock, lines, script))
    return r, rows, lg, drive


RAMP_SCRIPT = {
    "ready": [(0.1, "")],
    "ask": [(0.1, "L"), (0.2, "F")],
    "end": [(0.1, "10.8")],
}


class Schedule(unittest.TestCase):
    def test_ramp_levels_stay_inside_limits(self):
        lv = mol.ramp_levels()
        self.assertEqual(len(lv), 12)
        self.assertAlmostEqual(lv[0], 0.005)
        self.assertAlmostEqual(lv[-1], mol.RAMP_MAX)
        self.assertAlmostEqual(mol.RAMP_MAX, 0.06)
        self.assertLessEqual(mol.TEST_MAX_DUTY, MOTOR_MAX_DUTY)

    def test_ramp_moves_one_command_at_a_time(self):
        segs = mol.build_schedule("ramp")
        self.assertEqual([s["label"] for s in segs], ["u_l+", "u_l-", "u_r+", "u_r-"])
        for s in segs:
            for _, ul, ur, _ in s["phases"]:
                if s["cmd"] == "u_l":
                    self.assertEqual(ur, 0.0)
                    self.assertGreaterEqual(ul * s["sign"], 0)
                else:
                    self.assertEqual(ul, 0.0)
                    self.assertGreaterEqual(ur * s["sign"], 0)
            self.assertEqual(s["phases"][-1][1:3], (0.0, 0.0))

    def test_speed_both_commands_equal(self):
        segs = mol.build_schedule("speed")
        self.assertEqual(len(segs), 8)
        for s in segs:
            name, ul, ur, sec = s["phases"][0]
            self.assertEqual(ul, ur)
            self.assertLessEqual(abs(ul), mol.TEST_MAX_DUTY)


class RampRun(unittest.TestCase):
    def test_full_ramp_marks_answers_and_heartbeat(self):
        r_fd, w_fd = os.pipe()
        os.set_blocking(r_fd, False)
        r, rows, lg, drive = make_runner("ramp", RAMP_SCRIPT, hb_fd=w_fd)
        # Enter during the 5th up step (0.025) and the 3rd down step (0.05) of every segment
        orig = r._run_phase
        counter = {}

        def run_phase(name, ul, ur, s):
            k = (r.seg_i, name)
            counter[k] = counter.get(k, 0) + 1
            if (name, counter[k]) in (("up", 5), ("down", 3)):
                r.lines.put((r.clock_ns(), ""))
            return orig(name, ul, ur, s)
        r._run_phase = run_phase
        r.run()
        res = mol.ramp_results(r.schedule, r.marks, r.answers)
        self.assertEqual(len(res), 4)
        for x in res:
            self.assertAlmostEqual(x["start_duty"], 0.025)
            self.assertAlmostEqual(x["stop_duty"], 0.05)
            self.assertEqual((x["marks_up"], x["marks_down"], x["wheel"], x["dir"]), (1, 1, "l", "f"))
        self.assertEqual(r.vbat_after, 10.8)
        self.assertEqual(mol.premise_problems(r, len(rows), "ramp", None), [])
        # one heartbeat byte per tick, so the supervisor never times out
        beats = b""
        while True:
            try:
                chunk = os.read(r_fd, 65536)
            except BlockingIOError:
                break
            if not chunk:
                break
            beats += chunk
        self.assertEqual(beats.count(b"h"), r.tick)
        os.close(r_fd)
        os.close(w_fd)
        # no PWM duty above 40 % was ever requested
        duties = [c[3] for c in lg.calls if c[0] == "pwm" and c[2] > 0]
        self.assertAlmostEqual(max(duties), 6.0)
        # 4 x (24 s up + 24 s down + 2 s at 0) of ticks at 200 Hz plus the waits
        self.assertGreater(r.tick, 4 * 50 * 200)

    def test_gap_between_ticks_is_the_period_while_waiting(self):
        script = {"ready": [(3.0, "")], "ask": [(0.1, "none"), (0.2, "none")], "end": [(0.1, "-")]}
        r, rows, lg, drive = make_runner("ramp", script)
        r.schedule = r.schedule[:1]
        r.run()
        self.assertLess(max(r.dts), 1.5 * 5.0)  # the wait keeps the 200 Hz cadence
        self.assertEqual(r.drive.writes, r.tick)
        self.assertEqual(len(rows), r.tick)

    def test_bad_answer_is_asked_again(self):
        script = {"ready": [(0.1, "")], "ask": [(0.1, "left"), (0.2, "R"), (0.3, "B")],
                  "end": [(0.1, "-")]}
        r, rows, lg, drive = make_runner("ramp", script)
        r.schedule = r.schedule[:1]
        r.run()
        self.assertEqual(r.answers["u_l+"], {"wheel": "r", "dir": "b"})


class Display(unittest.TestCase):
    def test_text_while_driving_is_not_a_mark_and_phases_are_shown(self):
        script = {"ready": [(0.1, "")], "up": [(0.2, "none"), (0.4, "")],
                  "ask": [(0.1, "none"), (0.2, "none")], "end": [(0.1, "-")]}
        said = []
        r, rows, lg, drive = make_runner("ramp", script)
        r.say = lambda *a: said.append(" ".join(map(str, a)))
        r.schedule = r.schedule[:1]
        r.run()
        self.assertEqual(len(r.marks), 1)
        self.assertEqual(r.marks[0]["text"], "")
        self.assertEqual([x["text"] for x in r.ignored], ["none"])
        self.assertEqual(sum(s.startswith("== UP") for s in said), 1)
        self.assertEqual(sum(s.startswith("== DOWN") for s in said), 1)
        steps = [s for s in said if s.strip().startswith(("up u_l", "down u_l"))]
        self.assertEqual(len(steps), 24)  # one line per duty step
        self.assertIn("up u_l +0.005", steps[0])
        self.assertIn("up u_l +0.060", steps[11])


class Abort(unittest.TestCase):
    def test_q_during_ramp_stops(self):
        script = {"ready": [(0.1, "")], "up": [(0.5, "q")]}
        r, rows, lg, drive = make_runner("ramp", script)
        with drive:
            with self.assertRaises(mol.Aborted):
                r.run()
        self.assertTrue(drive.estopped)
        # premise check does not demand the full schedule after an abort
        self.assertEqual(mol.premise_problems(r, len(rows), "ramp", "Aborted"), [])

    def test_premise_check_catches_a_short_run(self):
        """Positive control: a run that never reached the top duty must fail."""
        script = {"ready": [(0.1, "")], "up": [(0.5, "q")]}
        r, rows, lg, drive = make_runner("ramp", script)
        with drive:
            with self.assertRaises(mol.Aborted):
                r.run()
        probs = mol.premise_problems(r, len(rows), "ramp", None)
        self.assertTrue(any("largest command" in p for p in probs))
        self.assertTrue(any("no wheel/direction answer" in p for p in probs))

    def test_premise_check_catches_lost_rows(self):
        script = {"ready": [(0.1, "")], "up": [(0.5, "q")]}
        r, rows, lg, drive = make_runner("ramp", script)
        with drive:
            with self.assertRaises(mol.Aborted):
                r.run()
        probs = mol.premise_problems(r, len(rows) - 1, "ramp", "Aborted")
        self.assertTrue(any("rows_written" in p for p in probs))


class Supervised(unittest.TestCase):
    def test_reexec_under_supervisor_when_missing(self):
        calls = []
        old = os.environ.pop(HEARTBEAT_ENV, None)
        cwd = os.getcwd()
        try:
            paths = mol.out_paths("x")
            mol.ensure_supervised(["ramp", "x", "--switch", "off"], paths,
                                  execvp=lambda f, a: calls.append(a))
        finally:
            os.chdir(cwd)
            if old is not None:
                os.environ[HEARTBEAT_ENV] = old
        self.assertEqual(len(calls), 1)
        cmd = calls[0]
        self.assertEqual(cmd[1:3], ["-m", "src.control.supervisor"])
        self.assertIn("--", cmd)
        self.assertEqual(cmd[-4:], ["ramp", "x", "--switch", "off"])

    def test_no_reexec_when_supervised(self):
        calls = []
        os.environ[HEARTBEAT_ENV] = "99"
        try:
            mol.ensure_supervised([], mol.out_paths("x"), execvp=lambda f, a: calls.append(a))
        finally:
            del os.environ[HEARTBEAT_ENV]
        self.assertEqual(calls, [])


class StartConditions(unittest.TestCase):
    def answers(self, seq):
        it = iter(seq)
        return lambda prompt: next(it)

    def test_switch_on_needs_voltage_above_cutoff(self):
        y = ["y"] * 6
        a, v = mol.start_conditions("on", self.answers(y + ["10.9"]))
        self.assertEqual(v, 10.9)
        self.assertIsNone(mol.start_conditions("on", self.answers(y + ["9.5"]))[0])
        self.assertIsNone(mol.start_conditions("on", self.answers(y + ["-"]))[0])
        self.assertIsNone(mol.start_conditions("on", self.answers(["y", "n"]))[0])

    def test_switch_off_allows_no_voltage(self):
        a, v = mol.start_conditions("off", self.answers(["y"] * 6 + ["-"]))
        self.assertIsNotNone(a)
        self.assertIsNone(v)


if __name__ == "__main__":
    unittest.main()
