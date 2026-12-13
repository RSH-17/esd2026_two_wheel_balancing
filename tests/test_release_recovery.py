"""tools/release_recovery.py on synthetic runs whose answers are known by hand.

  python3 -m unittest tests.test_release_recovery -v
"""

import csv
import json
import os
import tempfile
import unittest

from tools.release_recovery import analyse

RATE = 200.0


def write_run(d, es, armed=100, ref=-0.9, release=None, fault="", stop=None, e0=None, g0=0.0,
              u=None):
    """es: e per tick from the arm tick on; ticks before the arm hold es[0]."""
    path = os.path.join(d, "run.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tick", "theta_deg", "u_l"])
        for k in range(armed + len(es)):
            e = es[max(0, k - armed)]
            w.writerow([k, e + ref, (u or (lambda k: 0.0))(k)])
    meta = {"summary": {"armed_tick": armed, "stop_tick": stop, "final_fault": fault,
                        "events": [{"event": "arm", "tick": armed,
                                    "e": es[0] if e0 is None else e0, "gyro_dps": g0}]},
            "applied": {"controller": {"theta_ref": ref, "max_duty": 0.3}, "release": release,
                        "vbat": 11.5}}
    with open(path[:-4] + "-meta.json", "w") as f:
        json.dump(meta, f)
    return path


def ramp():
    # e = +3 for 0.5 s, straight down to 0 at 1.0 s (6 deg/s), then 0 for 5 s
    es = [3.0] * 100 + [3.0 - 6.0 * (k / RATE) for k in range(100)] + [0.0] * 1000
    return es


class ReleaseRecoveryTest(unittest.TestCase):
    def test_settle_times_match_the_hand_calculation(self):
        with tempfile.TemporaryDirectory() as d:
            r = analyse(write_run(d, ramp(), release={"deg": 3.0, "tol": 0.5, "gyro_max_dps": 10.0}))
        # |e| <= 2 first at 0.5 + 1/6 s -> tick 134 (e = 3 - 6 * 34/200 = 1.98) = 0.67 s
        self.assertEqual(r["settle_s_band2"], 0.67)
        # |e| <= 0.5 first at 0.5 + 2.5/6 s -> tick 184 (e = 3 - 6 * 84/200 = 0.48) = 0.92 s
        self.assertEqual(r["settle_s_band0.5"], 0.92)
        self.assertEqual((r["e0_deg"], r["valid_start"], r["fell"]), (3.0, True, False))
        self.assertEqual((r["peak_same_deg"], r["overshoot_deg"]), (3.0, 0.0))
        self.assertEqual((r["ss_mean_deg"], r["ss_sd_deg"]), (0.0, 0.0))

    def test_positive_controls_never_settles_and_falls(self):
        with tempfile.TemporaryDirectory() as d:
            r = analyse(write_run(d, [3.0] * 1200))          # stays at 3 deg: never inside
        self.assertIsNone(r["settle_s_band2"])
        self.assertIsNone(r["settle_s_band0.5"])
        # leaves the band again 0.5 s after entering: hold 1 s is not met there
        es = [3.0] * 100 + [1.0] * 100 + [3.0] * 100 + [0.0] * 400
        with tempfile.TemporaryDirectory() as d:
            r = analyse(write_run(d, es))
        self.assertEqual(r["settle_s_band2"], 1.5)
        es = [3.0 + 0.1 * k for k in range(300)]             # falls on: stop at arm + 300
        with tempfile.TemporaryDirectory() as d:
            r = analyse(write_run(d, es, fault="gyro_sat", stop=400,
                                  u=lambda k: 0.3 if k >= 150 else 0.0))
        self.assertTrue(r["fell"])
        self.assertIsNone(r["settle_s_band2"])
        self.assertEqual(r["sat_frac"], 0.833)               # 250 of 300 armed ticks at 0.3

    def test_overshoot_sign_and_invalid_start(self):
        es = [-3.0] * 50 + [1.5] * 50 + [0.0] * 400          # released backward, swings forward
        rel = {"deg": -3.0, "tol": 0.5, "gyro_max_dps": 10.0}
        with tempfile.TemporaryDirectory() as d:
            r = analyse(write_run(d, es, release=rel))
        self.assertEqual((r["peak_same_deg"], r["overshoot_deg"]), (-3.0, 1.5))
        self.assertTrue(r["valid_start"])
        with tempfile.TemporaryDirectory() as d:
            r = analyse(write_run(d, es, release=rel, g0=12.0))   # hand still moving
        self.assertFalse(r["valid_start"])
        with tempfile.TemporaryDirectory() as d:
            r = analyse(write_run(d, es, release=rel, e0=-2.4))   # outside the band
        self.assertFalse(r["valid_start"])
        with tempfile.TemporaryDirectory() as d:
            r = analyse(write_run(d, es))                          # no release in the meta
        self.assertIsNone(r["valid_start"])


if __name__ == "__main__":
    unittest.main()
