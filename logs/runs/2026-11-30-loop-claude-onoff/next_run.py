"""Run the next 60 s loop of the Claude Code on/off comparison (no motors, NullDrive).

  python3 next_run.py           run the next one in order, then say what comes next
  python3 next_run.py status    what is done and what comes next (touches nothing)
  python3 next_run.py summary   table of all finished runs
  python3 next_run.py selftest  known-answer check, never reads the sensor

Every run uses the same loop command. Only the presence of Claude Code differs,
and it is checked before and after each run, not assumed.
"""
import json, os, statistics as st, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
JUDGE = ROOT / "logs/runs/2026-11-30-imu-loop-200hz/judge.py"
ORDER = ["scout-off", "off-1", "on-1", "off-2", "on-2", "off-3", "on-3"]
SETTLE_S = 30  # same quiet wait before every run
QUESTIONS = [
    "Robot is held upright by the bookends; nobody touches it or its cable",
    "Front (sensor +X) is marked on the robot",
    "No other program reads the sensor",
    "Motor power is NOT connected",
    "If Claude Code is on: it is idle, and no prompt will be sent during the run",
]


def claude_processes():
    """pid -> CPU seconds used so far, for every running Claude Code process."""
    found = {}
    for d in Path("/proc").glob("[0-9]*"):
        try:
            comm = (d / "comm").read_text().strip()
            try:
                exe = os.readlink(d / "exe")
            except OSError:
                exe = ""
            if comm == "claude" or "claude-code" in exe:
                f = (d / "stat").read_text().rsplit(")", 1)[1].split()
                found[int(d.name)] = (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
        except OSError:
            continue  # the process ended while we were looking
    return found


def i2c_users():
    """Own processes that have /dev/i2c-1 open."""
    users = []
    for fd in Path("/proc").glob("[0-9]*/fd/*"):
        try:
            if os.readlink(fd) == "/dev/i2c-1":
                users.append(fd.parts[2])
        except OSError:
            continue
    return sorted(set(users))


def condition(name):
    return "off" if "off" in name else "on"


def condition_ok(cond, before, after):
    """off: none at either end. on: at least one, and the same ones at both ends."""
    if cond == "off":
        return not before and not after
    return bool(before) and set(before) == set(after)


def may_continue(r):
    """off: everything must pass. on: only a check_log VOID may be kept as a result."""
    if not r["condition_ok"] or r["pi_loop"] != 0 or r["judge"] != 0:
        return False
    if r["check_log"] == 0:
        return True
    # A Python crash also exits with 1, so the output must really say VOID
    return condition(r["name"]) == "on" and r["check_log"] == 1 and r["check_log_output"].startswith("VOID")


def decide(results, started):
    """Return (next run or None, reason). `started` = runs that left any output file."""
    for name in ORDER:
        if name in results:
            if not may_continue(results[name]):
                return None, f"STOP: {name} did not meet the rules. Do not run anything else; report it."
        elif name in started:
            return None, f"STOP: {name} was interrupted. Do not delete its files; report it."
        else:
            return name, f"next run: {name} (Claude Code must be {condition(name).upper()})"
    return None, "ALL RUNS ARE DONE. Open Claude Code and report it."


def load_state():
    results = {n: json.loads((HERE / f"{n}-result.json").read_text())
               for n in ORDER if (HERE / f"{n}-result.json").exists()}
    started = {n for n in ORDER if any(HERE.glob(f"{n}[.-]*"))}
    return results, started


def call(cmd):
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, *map(str, cmd)], cwd=ROOT, env=env, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(p.stdout, end="")
    return p.returncode, p.stdout


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True).stdout.strip()


def run_next():
    name, why = decide(*load_state())
    print(why)
    if name is None:
        return 1 if why.startswith("STOP") else 0
    cond, out = condition(name), HERE.relative_to(ROOT) / name
    if bool(claude_processes()) != (cond == "on"):
        print(f"NOT STARTED: Claude Code is {'ON' if cond == 'off' else 'OFF'}, but this run needs it "
              f"{cond.upper()}. Nothing was recorded; change it and run this command again.")
        return 2
    if i2c_users():
        print(f"NOT STARTED: /dev/i2c-1 is open in process {i2c_users()}")
        return 2
    print("Answer y only if it is true right now:")
    for q in QUESTIONS:
        if input(f"  {q} [y/n]: ").strip().lower() != "y":
            print("NOT STARTED: a condition was not confirmed. Nothing was recorded.")
            return 2
    confirmed = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    print(f"Waiting {SETTLE_S} s, then measuring for 60 s. Do not type anything or touch the robot.", flush=True)
    time.sleep(SETTLE_S)

    before, load_before = claude_processes(), os.getloadavg()
    if not condition_ok(cond, before, before) or i2c_users():
        print("NOT STARTED: Claude Code or the sensor use changed while waiting. Nothing was recorded.")
        return 2
    started = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    loop, _ = call(["-m", "src.control.pi_loop", "--duration", "60", "--arm", "--out", out])
    after, load_after = claude_processes(), os.getloadavg()
    check, check_out = call(["tools/check_log.py", f"{out}.csv", "--rate", "200"])
    judge, judge_out = call([JUDGE, "run", f"{out}.csv"])
    r = {
        "name": name, "condition": cond, "confirmed": confirmed, "questions": QUESTIONS,
        "started": started, "settle_s": SETTLE_S,
        "pi_loop": loop, "check_log": check, "judge": judge,
        "check_log_output": check_out, "judge_output": judge_out,
        "condition_ok": condition_ok(cond, before, after),
        "claude_pids_before": sorted(before), "claude_pids_after": sorted(after),
        "claude_cpu_s": round(sum(after[p] - before[p] for p in before if p in after), 2),
        "load_before": load_before, "load_after": load_after,
        "git_head": git("rev-parse", "--short", "HEAD"),
        "git_changes_in_code": git("status", "--porcelain", "--", "src", "hw", "tools"),
    }
    with open(HERE / f"{name}-result.json", "x") as f:
        json.dump(r, f, indent=2, ensure_ascii=False)
    print(f"\n{name}: check_log={'PASS' if check == 0 else 'VOID'} pi_loop={loop} judge={judge} "
          f"condition_ok={r['condition_ok']} claude_cpu={r['claude_cpu_s']} s")
    print(decide(*load_state())[1])
    return 0 if may_continue(r) else 1


def summary():
    results, _ = load_state()
    cols = {"dt_max": ("dt_ms", "max"), "dt_p99": ("dt_ms", "p99"),
            "work_p99": ("work_us", "p99"), "work_max": ("work_us", "max")}
    table = {}
    print("run        check_log  " + "  ".join(f"{c:>9}" for c in cols) + "  overruns  claude_cpu_s   (ms)")
    for name, r in results.items():
        if not (HERE / f"{name}-meta.json").exists():
            print(f"{name}: no meta file")
            continue
        s = json.loads((HERE / f"{name}-meta.json").read_text())["summary"]
        v = {c: s[k][m] / (1000 if k == "work_us" else 1) for c, (k, m) in cols.items()}
        v["overruns"] = s["overruns"]
        table[name] = v
        print(f"{name:10s} {'PASS' if r['check_log'] == 0 else 'VOID':9s}  "
              + "  ".join(f"{v[c]:9.3f}" for c in cols) + f"  {v['overruns']:8d}  {r['claude_cpu_s']:12.2f}")
    for cond in ("off", "on"):
        names = [n for n in table if n.startswith(cond + "-")]  # the scout is left out
        if len(names) == 3:
            print(f"{cond} (n=3, VOID {sum(results[n]['check_log'] != 0 for n in names)}): " + ", ".join(
                f"{c} {st.mean(table[n][c] for n in names):.3f} +/- {st.stdev(table[n][c] for n in names):.3f}"
                for c in (*cols, "overruns")))
    return 0


def selftest():
    def res(name, **kw):
        return {"name": name, "condition_ok": True, "pi_loop": 0, "check_log": 0, "check_log_output": "PASS", "judge": 0, **kw}

    def upto(n, **last):
        done = {x: res(x) for x in ORDER[:n]}
        if last:
            done[ORDER[n - 1]].update(last)
        return decide(done, set(done))[0]

    checks = [
        ("starts with scout-off", decide({}, set())[0] == "scout-off"),
        ("after the scout comes off-1", upto(1) == "off-1"),
        ("then on-1", upto(2) == "on-1"),
        ("nothing is left after seven runs", upto(7) is None),
        ("VOID scout-off stops", upto(1, check_log=1, check_log_output="VOID ...") is None),
        ("VOID off-1 stops", upto(2, check_log=1, check_log_output="VOID ...") is None),
        ("VOID on-1 is kept and continues", upto(3, check_log=1, check_log_output="VOID ...") == "off-2"),
        ("on-1 with a check_log crash stops", upto(3, check_log=1, check_log_output="Traceback ...") is None),
        ("on-1 with a pi_loop failure stops", upto(3, pi_loop=1) is None),
        ("on-1 with a judge failure stops", upto(3, judge=1) is None),
        ("on-1 with a wrong condition stops", upto(3, condition_ok=False) is None),
        ("interrupted run stops", decide({}, {"scout-off"})[0] is None),
        ("off accepts no Claude Code", condition_ok("off", {}, {})),
        ("off rejects Claude Code opened midway", not condition_ok("off", {}, {1: 0.0})),
        ("on accepts the same process", condition_ok("on", {1: 0.0}, {1: 1.0})),
        ("on rejects none", not condition_ok("on", {}, {})),
        ("on rejects a restart", not condition_ok("on", {1: 0.0}, {2: 0.0})),
    ]
    for label, ok in checks:
        print("OK " if ok else "BAD", label)
    print(f"{sum(ok for _, ok in checks)}/{len(checks)} OK")
    print(f"Claude Code processes seen right now: {sorted(claude_processes())}")
    return 0 if all(ok for _, ok in checks) else 1


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    if mode == "status":
        print(decide(*load_state())[1])
        print(f"Claude Code is {'ON' if claude_processes() else 'OFF'} now")
        return 0
    actions = {"run": run_next, "summary": summary, "selftest": selftest}
    if mode not in actions or len(sys.argv) > 2:
        print(__doc__)
        return 2
    return actions[mode]()


if __name__ == "__main__":
    sys.exit(main())
