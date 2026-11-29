"""Judge pi_loop logs against the preregistered rules (does not replace check_log.py).

  judge.py startup <csv>...   wake-up transient was seen AND never marked valid
  judge.py run <csv>...       armed 60 s run: no errors, armed to the end; prints statistics
  judge.py inject <csv> TICK  from TICK on: FAULT, no valid reading, no tilt, command 0
  judge.py selftest           known-answer check with fake logs
Run from the repo root.
"""
import csv, json, statistics as st, sys

GYRO = ("gx", "gy", "gz")
RAW = ("ax", "ay", "az", "temp", *GYRO)
SWING = 500        # LSB from the median of the valid samples; existing controls stay within 46
EARLIEST_S = 0.69  # 0.2 s wait + 100 samples at 200 Hz, minus one tick
SKIP_S = 10.0      # theta statistics start this long after the first row


def load(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    with open(path[:-4] + "-meta.json") as f:
        return rows, json.load(f)


def common(rows, meta):
    s, bad = meta["summary"], []
    if not rows or not len(rows) == s["ticks"] == s["rows_written"]:
        bad.append(f"rows {len(rows)}, ticks {s['ticks']}, rows_written {s['rows_written']}")
    if any(r["i2c_err"] != "0" for r in rows):
        bad.append("i2c_err is not 0")
    return bad


def startup(rows, meta):
    bad = common(rows, meta)
    valid = [r for r in rows if r["imu_valid"] == "1"]
    if len(valid) < 400:
        return bad + [f"only {len(valid)} valid rows (need 400)"], {}
    base = [st.median(int(r[g]) for r in valid) for g in GYRO]
    zero = lambda r: not any(int(r[k]) for k in RAW)
    swing = lambda r: not zero(r) and max(abs(int(r[g]) - b) for g, b in zip(GYRO, base)) > SWING
    if any(r[k] == "" for r in rows for k in RAW):
        return bad + ["missing raw values"], {}
    first = rows.index(valid[0])
    before, after = rows[:first], rows[first:]
    zeros, swings = sum(map(zero, before)), [r for r in before if swing(r)]
    if not swings:
        bad.append("no gyro swing before ready: the wake-up was not tested")
    if float(valid[0]["t"]) < EARLIEST_S:
        bad.append(f"valid too early: t={valid[0]['t']}")
    if any(zero(r) or swing(r) for r in valid):
        bad.append("an all-zero or swinging sample was marked valid")
    if len(after) != len(valid):
        bad.append("readings became invalid again after ready")
    return bad, {"zero_rows": zeros, "swing_rows": len(swings),
                 "last_swing_t": swings[-1]["t"] if swings else None, "first_valid_t": valid[0]["t"]}


def run60(rows, meta):
    bad, s, info = common(rows, meta), meta["summary"], {}
    armed = [i for i, r in enumerate(rows) if r["state"] == "ARMED"]
    if not armed or armed != list(range(armed[0], len(rows))):
        bad.append("not ARMED without a break until the end")
    if any(s["imu_fault_counts"].values()):
        bad.append(f"IMU faults {s['imu_fault_counts']}")
    if len(rows) != 12000:
        bad.append(f"{len(rows)} rows, expected 12000")
    th = [float(r["theta_deg"]) for r in rows if r["theta_deg"] and float(r["t"]) >= SKIP_S]
    if len(th) < 2:
        bad.append("no theta values")
    else:
        info = {"theta_mean": round(st.mean(th), 4), "theta_sd": round(st.stdev(th), 4), "theta_n": len(th)}
    info.update({k: s[k] for k in ("dt_ms", "work_us", "overruns", "first_ready_tick", "armed_tick")})
    return bad, info


def inject(rows, meta, tick):
    bad, s = [], meta["summary"]
    if not len(rows) == s["ticks"] == s["rows_written"]:
        bad.append("row count differs from ticks")
    if len(rows) <= tick or rows[tick - 1]["state"] != "ARMED" or rows[tick - 1]["imu_valid"] != "1":
        return bad + ["not armed and valid just before the injection"], {}
    tail = rows[tick:]
    want = {"state": "FAULT", "fault": "i2c", "imu_valid": "0", "theta_deg": "", "i2c_err": "1"}
    for key, value in want.items():
        n = sum(r[key] != value for r in tail)
        if n:
            bad.append(f"{key} differs from {value!r} in {n} rows")
    if any(float(r[u]) != 0 for r in tail for u in ("u_l", "u_r")):
        bad.append("non-zero command")
    if any(tail[0][k] != "" for k in RAW):
        bad.append("raw values were filled in on the failed tick")
    return bad, {"rows_checked": len(tail)}


def fake(n=1000, ready=140, zeros=1, swings=4):
    rows = []
    for i in range(n):
        g = [100, -20, -130]
        raw = [400, 0, -17800, 1000, *g]
        if i < zeros:
            raw = [0] * 7
        elif i < zeros + swings:
            raw[5] += 2000
        rows.append({"t": f"{i / 200:.6f}", "tick": str(i), "i2c_err": "0", "imu_valid": str(int(i >= ready)),
                     "state": "ARMED" if i > ready else "DISARMED", "fault": "", "u_l": "0.0", "u_r": "0.0",
                     "theta_deg": "0.1" if i >= ready else "", **dict(zip(RAW, map(str, raw)))})
    meta = {"summary": {"ticks": n, "rows_written": n, "dt_ms": None, "work_us": None, "overruns": 0,
                        "first_ready_tick": ready, "armed_tick": ready, "imu_fault_counts": {"i2c": 0}}}
    return rows, meta


def selftest():
    out = []

    def check(name, func, want_ok, edit=None, args=(), **kw):
        rows, meta = fake(**kw)
        if edit:
            edit(rows, meta)
        bad, _ = func(rows, meta, *args)
        ok = (not bad) == want_ok
        out.append(ok)
        print("OK " if ok else "BAD", name, "" if ok else bad)

    def put(i, **kv):
        return lambda rows, meta: rows[i].update(kv)

    def fault(rows, meta, valid="0", state="FAULT"):
        for r in rows[500:]:
            r.update(state="FAULT", fault="i2c", imu_valid="0", theta_deg="", i2c_err="1")
        rows[500].update({k: "" for k in RAW})
        rows[700].update(imu_valid=valid, state=state)

    check("startup: normal wake-up passes", startup, True)
    check("startup: swing without any all-zero row still passes", startup, True, zeros=0)
    check("startup: no swing is not a pass", startup, False, swings=0)
    check("startup: valid too early fails", startup, False, ready=100)
    check("startup: swing marked valid fails", startup, False, put(600, gy="3000"))
    check("startup: all-zero marked valid fails", startup, False, put(600, **{k: "0" for k in RAW}))
    check("startup: invalid again after ready fails", startup, False, put(600, imu_valid="0"))
    check("startup: never valid fails", startup, False, ready=1000)
    check("startup: I2C error fails", startup, False, put(600, i2c_err="1"))
    check("startup: lost row fails", startup, False, lambda rows, meta: rows.pop(600))
    check("run: normal 60 s passes", run60, True, n=12000)
    check("run: short run fails", run60, False, n=6000)
    check("run: state drop fails", run60, False, put(9000, state="FAULT"), n=12000)
    check("run: IMU fault count fails", run60, False,
          lambda rows, meta: meta["summary"]["imu_fault_counts"].update(i2c=1), n=12000)
    check("inject: latched fault passes", inject, True, fault, (500,))
    check("inject: no reaction fails", inject, False, None, (500,))
    check("inject: one valid row later fails", inject, False, lambda r, m: fault(r, m, valid="1"), (500,))
    check("inject: re-armed by itself fails", inject, False, lambda r, m: fault(r, m, state="ARMED"), (500,))
    print(f"{sum(out)}/{len(out)} OK")
    return 0 if all(out) else 1


def main():
    if sys.argv[1:] == ["selftest"]:
        return selftest()
    mode, paths = sys.argv[1], sys.argv[2:]
    func = {"startup": startup, "run": run60}.get(mode)
    if mode == "inject":
        tick = int(paths.pop())
        func = lambda rows, meta: inject(rows, meta, tick)
    if func is None or not paths:
        print(__doc__)
        return 2
    failed = 0
    for path in paths:
        bad, info = func(*load(path))
        failed += bool(bad)
        print("FAIL " if bad else "PASS ", path, json.dumps(info))
        for msg in bad:
            print("      -", msg)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
