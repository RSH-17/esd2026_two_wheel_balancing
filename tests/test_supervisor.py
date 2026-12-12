"""Supervisor tests with a fake lgpio and real child processes (no GPIO touched).

Run from the repo root:
  python3 -m unittest tests.test_supervisor -v
"""

import os
import signal
import subprocess
import sys
import threading
import time
import unittest

from src.control.drive import ALL_PINS
from src.control.supervisor import Supervisor
from tests.test_drive import FakeLg

PY = sys.executable
BEAT = ("import os,time\n"
        "fd=int(os.environ['SUPERVISOR_HB_FD'])\n"
        "def beat(n, dt=0.005):\n"
        "    for _ in range(n):\n"
        "        os.write(fd, b'h'); time.sleep(dt)\n")


def low_pins(lg):
    claimed = {c[1] for c in lg.calls if c[0] == "claim" and c[2] == 0}
    written = {c[1] for c in lg.calls if c[0] == "write" and c[2] == 0}
    return claimed & written


class SupervisorTest(unittest.TestCase):
    def run_sup(self, code, during=None, hb=0.05, stop_max=5.0):
        lg = FakeLg()
        sup = Supervisor(lg=lg, hb_timeout_s=hb, log=lambda m: None, stop_exit_max_s=stop_max)
        t = None
        if during:  # signal handlers only work in the main thread: run the supervisor here
            t = threading.Thread(target=during, args=(sup,), daemon=True)
            t.start()
        rc = sup.run([PY, "-c", code])
        if t:
            t.join(10)
        return lg, sup.report, rc

    def test_normal_exit_sets_all_pins_low(self):
        lg, rep, rc = self.run_sup(BEAT + "beat(5)\n")
        self.assertEqual(rc, 0)
        self.assertEqual(rep["cause"], "child exited")
        self.assertEqual(low_pins(lg), set(ALL_PINS))
        self.assertGreaterEqual(rep["heartbeats"], 5)

    def test_sigkill_sets_all_pins_low(self):
        def kill_child(sup):
            time.sleep(0.3)
            pid = self._pid(sup)
            os.kill(pid, signal.SIGKILL)
        lg, rep, rc = self.run_sup(BEAT + "beat(100000)\n", during=kill_child)
        self.assertEqual(rep["child_returncode"], -signal.SIGKILL)
        self.assertEqual(rc, 128 + signal.SIGKILL)
        self.assertEqual(low_pins(lg), set(ALL_PINS))

    def test_hang_after_heartbeat_is_killed_then_low(self):
        t0 = time.monotonic()
        lg, rep, rc = self.run_sup(BEAT + "beat(5)\ntime.sleep(30)\n")
        self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual(rep["cause"], "heartbeat timeout")
        self.assertEqual(rep["child_returncode"], -signal.SIGKILL)
        self.assertEqual(low_pins(lg), set(ALL_PINS))

    def test_no_time_limit_before_first_heartbeat(self):
        lg, rep, rc = self.run_sup("import time; time.sleep(0.3)\n")
        self.assertEqual(rep["cause"], "child exited")
        self.assertEqual(rc, 0)
        self.assertEqual(low_pins(lg), set(ALL_PINS))

    def test_slow_exit_after_stop_is_not_killed(self):
        lg, rep, rc = self.run_sup(BEAT + "beat(5)\nos.write(fd, b's'); os.write(fd, b's')\n"
                                   "time.sleep(0.3)\n")
        self.assertEqual(rep["cause"], "child exited")
        self.assertEqual(rc, 0)
        self.assertEqual(rep["stops"], 2)
        self.assertGreater(rep["stop_to_exit_ms"], 250)
        self.assertEqual(low_pins(lg), set(ALL_PINS))

    def test_no_exit_after_stop_is_killed_after_limit(self):
        t0 = time.monotonic()
        lg, rep, rc = self.run_sup(BEAT + "beat(5)\nos.write(fd, b's')\ntime.sleep(30)\n",
                                   stop_max=0.3)
        self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual(rep["cause"], "no exit after stop")
        self.assertEqual(rep["child_returncode"], -signal.SIGKILL)
        self.assertEqual(low_pins(lg), set(ALL_PINS))

    def test_heartbeat_after_stop_rearms_the_limit(self):
        lg, rep, rc = self.run_sup(BEAT + "beat(5)\nos.write(fd, b's')\nbeat(5)\ntime.sleep(30)\n")
        self.assertEqual(rep["cause"], "heartbeat timeout")

    def test_low_retries_while_line_busy(self):
        lg = FakeLg()
        busy = {"n": 3}
        orig = lg.gpio_claim_output

        def claim(h, pin, level=0):
            if pin == 12 and busy["n"] > 0:
                busy["n"] -= 1
                raise OSError("GPIO busy")
            orig(h, pin, level)
        lg.gpio_claim_output = claim
        sup = Supervisor(lg=lg, log=lambda m: None)
        sup.run([PY, "-c", "pass"])
        self.assertEqual(sup.report["low"], {p: True for p in ALL_PINS})

    def test_positive_control_missing_low_is_detected(self):
        """With LOW-claiming disabled the same check must fail."""
        lg = FakeLg()
        sup = Supervisor(lg=lg, log=lambda m: None)
        sup._all_low = lambda h: {}
        sup.run([PY, "-c", "pass"])
        self.assertNotEqual(low_pins(lg), set(ALL_PINS))

    @staticmethod
    def _pid(sup):
        for _ in range(100):
            out = subprocess.run(["pgrep", "-f", "beat\\(100000\\)"], capture_output=True, text=True)
            pids = [int(x) for x in out.stdout.split()]
            if pids:
                return pids[0]
            time.sleep(0.02)
        raise AssertionError("child not found")


if __name__ == "__main__":
    unittest.main()
