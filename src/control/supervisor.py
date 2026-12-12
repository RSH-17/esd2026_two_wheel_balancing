"""Stop supervisor: set the motor pins LOW when the driving process dies or hangs.

Why: a process that holds the pins cannot be relied on to clear them when it
is killed. After `kill -9` the kernel releases the lines but they keep their
last level (6 of 10 stayed HIGH, logs/runs/2026-12-12-pwm-loopback/kill-scout).
Only another process can clear them, once they are released.

  python3 -m src.control.supervisor [--report FILE] -- <driving command ...>

- The child gets a heartbeat pipe (env SUPERVISOR_HB_FD); LgpioDrive writes one
  byte per write().
- Child ends for any reason -> wait for it (so its lines are released) -> claim
  every motor pin as output LOW.
- After the first heartbeat, no heartbeat for HB_TIMEOUT_S -> SIGKILL the child,
  wait, then LOW. Before the first heartbeat (start-up) there is no time limit.
- b"s" from the driver = clean estop done (pins already LOW): the heartbeat limit
  is lifted so a slow but clean exit is not killed; the child gets STOP_EXIT_MAX_S
  to exit, then SIGKILL ("no exit after stop"). A new b"h" re-arms the limit.
- Ctrl-C: the child gets it too and stops itself; LOW is written afterwards anyway.

Not covered: this process itself dying, the OS freezing, power faults. The
hand switch on the motor supply stays the last resort.
"""

from __future__ import annotations

import json
import os
import select
import signal
import subprocess
import sys
import time

from src.control.drive import ALL_PINS, HEARTBEAT_ENV

HB_TIMEOUT_S = 0.05      # 11-30 criterion: command loss detected in 50 ms
CLAIM_RETRY_S = 0.05     # lines may take a moment to be released
STOP_EXIT_MAX_S = 5.0    # after a clean estop, time allowed for the child to exit


class Supervisor:
    def __init__(self, lg=None, pins=ALL_PINS, hb_timeout_s=HB_TIMEOUT_S, chip=0,
                 clock=time.monotonic_ns, log=None, stop_exit_max_s=STOP_EXIT_MAX_S):
        if lg is None:
            import lgpio as lg
        self.lg = lg
        self.pins = tuple(pins)
        self.hb_timeout_ns = int(hb_timeout_s * 1e9)
        self.stop_exit_max_ns = int(stop_exit_max_s * 1e9)
        self.chip = chip
        self.clock = clock
        self.log = log or (lambda msg: print(f"supervisor: {msg}", file=sys.stderr, flush=True))
        self.report = {}

    def run(self, argv: list[str]) -> int:
        h = self.lg.gpiochip_open(self.chip)  # opened now so LOW is fast later
        r, w = os.pipe()
        os.set_blocking(r, False)
        env = {**os.environ, HEARTBEAT_ENV: str(w)}
        child = subprocess.Popen(argv, pass_fds=(w,), env=env)
        os.close(w)
        old_int = signal.signal(signal.SIGINT, signal.SIG_IGN)  # child handles Ctrl-C
        old_term = signal.signal(signal.SIGTERM, lambda s, f: child.send_signal(signal.SIGTERM))
        rep = {"child_pid": child.pid, "argv": argv, "heartbeats": 0}
        try:
            cause, t_detect = self._watch(child, r, rep)
            rep["cause"] = cause
            rc = child.wait()
            t_reaped = self.clock()
            rep["child_returncode"] = rc
            rep["low"] = self._all_low(h)
            t_low = self.clock()
            rep["detect_to_low_ms"] = (t_low - t_detect) / 1e6
            rep["reap_to_low_ms"] = (t_low - t_reaped) / 1e6
            self.log(f"{cause}; child rc {rc}; pins LOW {rep['low']} "
                     f"{rep['detect_to_low_ms']:.3f} ms after detection")
            return rc if rc >= 0 else 128 - rc
        finally:
            signal.signal(signal.SIGINT, old_int)
            signal.signal(signal.SIGTERM, old_term)
            os.close(r)
            if child.poll() is None:  # only if something above failed
                child.kill()
                child.wait()
                rep.setdefault("low", self._all_low(h))
            for pin in self.pins:
                try:
                    self.lg.gpio_free(h, pin)  # level stays LOW after release
                except Exception:
                    pass
            self.lg.gpiochip_close(h)
            self.report = rep

    def _watch(self, child, r, rep):
        armed = False
        last = None
        t_stop = None
        while True:
            now = self.clock()
            if t_stop is not None:
                left = self.stop_exit_max_ns - (now - t_stop)
                if left <= 0:
                    child.kill()
                    return "no exit after stop", now
                timeout = left / 1e9
            elif armed:
                left = self.hb_timeout_ns - (now - last)
                if left <= 0:
                    child.kill()  # hung: kill first, its lines are released on exit
                    return "heartbeat timeout", now
                timeout = left / 1e9
            else:
                timeout = 0.1
            ready, _, _ = select.select([r], [], [], timeout)
            if ready:
                try:
                    data = os.read(r, 4096)
                except BlockingIOError:
                    data = None
                if data:
                    t = self.clock()
                    rep["heartbeats"] += data.count(b"h")
                    if data[-1:] == b"s":  # last word: clean estop done
                        rep["stops"] = rep.get("stops", 0) + data.count(b"s")
                        if t_stop is None:  # a repeated estop (close()) keeps the first time
                            t_stop = t
                    elif b"h" in data:
                        armed, last, t_stop = True, t, None
                elif data == b"":  # EOF: the child closed the pipe, normally by exiting
                    t = self.clock()
                    limit = (self.hb_timeout_ns if t_stop is None
                             else max(0, self.stop_exit_max_ns - (t - t_stop)))
                    try:
                        child.wait(timeout=limit / 1e9)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        return "heartbeat pipe closed, child alive", t
                    self._stop_to_exit(rep, t_stop, t)
                    return "child exited", t
            if child.poll() is not None:
                t = self.clock()
                self._stop_to_exit(rep, t_stop, t)
                return "child exited", t

    @staticmethod
    def _stop_to_exit(rep, t_stop, t_exit):
        if t_stop is not None:
            rep["stop_to_exit_ms"] = (t_exit - t_stop) / 1e6

    def _all_low(self, h) -> dict:
        out = {}
        for pin in self.pins:
            deadline = self.clock() + int(CLAIM_RETRY_S * 1e9)
            while True:
                try:
                    self.lg.gpio_claim_output(h, pin, 0)
                    self.lg.gpio_write(h, pin, 0)
                    out[pin] = True
                    break
                except Exception as e:
                    if self.clock() >= deadline:
                        out[pin] = repr(e)
                        break
                    time.sleep(0.001)
        return out


def main(argv: list[str]) -> int:
    report_path = None
    if argv[:1] == ["--report"]:
        report_path, argv = argv[1], argv[2:]
    if argv[:1] != ["--"] or len(argv) < 2:
        print(__doc__)
        return 2
    sup = Supervisor()
    try:
        return sup.run(argv[1:])
    finally:
        if report_path:
            with open(report_path, "w") as f:
                json.dump(sup.report, f, indent=1, default=str)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
