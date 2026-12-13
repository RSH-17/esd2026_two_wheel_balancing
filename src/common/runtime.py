"""Run helpers shared by the loops and tools: CSV log thread, sysfs readers, percentile.

Moved unchanged from src/control/loop_bench.py so that pi_loop and
tools/motor_open_loop.py no longer import the stage-1 bench (and through it
src/comm/serial_link.py). The log thread keeps disk writes out of the
control loop (AGENTS.md 8-B).
"""

from __future__ import annotations

import csv
import queue
import threading
import time


def read_text(path: str) -> str | None:
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def i2c_clock_hz(bus: int) -> int | None:
    try:
        with open(f"/sys/class/i2c-adapter/i2c-{bus}/of_node/clock-frequency", "rb") as f:
            return int.from_bytes(f.read(4), "big")
    except OSError:
        return None


class LogThread(threading.Thread):
    def __init__(self, path: str, fields: list[str]):
        super().__init__(name="log", daemon=True)
        self.q: queue.Queue = queue.Queue()
        self.path = path
        self.fields = fields
        self.rows_written = 0
        self.events: list[tuple] = []  # ("log_flush", t0, t1, rows)

    def run(self):
        with open(self.path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(self.fields)
            while True:
                row = self.q.get()
                if row is None:
                    break
                w.writerow(row)
                self.rows_written += 1
                if self.rows_written % 200 == 0:
                    t0 = time.monotonic_ns()
                    f.flush()
                    self.events.append(("log_flush", t0, time.monotonic_ns(), self.rows_written))

    def stop(self):
        self.q.put(None)
        self.join()


def pct(xs: list[float], p: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(p * len(s)))]
