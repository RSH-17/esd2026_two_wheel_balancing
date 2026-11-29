"""Fit ax/az offset and scale from static poses, and the gy bias.

Model: ((ax-ox)/sx)^2 + ((az-oz)/sz)^2 + (ay/16384)^2 = 1 (|a| = 1 g at rest).
Nominal 16384 LSB/g for ay, its offset ignored (side tilt is limited to 3 deg).
Run from the repo root:  python3 <this file>            real data
                         python3 <this file> selftest   known-answer check
"""
import csv, json, math, os, random, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
G = 16384.0
SD_OFFSET, SD_SCALE, SD_BIAS = 50.0, 0.5, 5.0  # LSB, %, LSB (preregistered)


def solve(A, b):
    n = len(b)
    M = [r[:] + [v] for r, v in zip(A, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(M[k][i]))
        M[i], M[p] = M[p], M[i]
        if abs(M[i][i]) < 1e-12:
            raise ArithmeticError("poses do not determine the parameters")
        for k in range(n):
            if k != i:
                f = M[k][i] / M[i][i]
                M[k] = [x - f * y for x, y in zip(M[k], M[i])]
    return [M[i][n] / M[i][i] for i in range(n)]


def fit(P):
    """P: list of (ax, ay, az) means in LSB -> (ox, oz, sx, sz) in LSB, LSB/g."""
    Q = [(x / G, y / G, z / G) for x, y, z in P]
    c = [0.0, 0.0, 1.0, 1.0]
    for _ in range(100):
        J, r = [], []
        for x, y, z in Q:
            u, w = (x - c[0]) / c[2], (z - c[1]) / c[3]
            r.append(1 - y * y - u * u - w * w)
            J.append([-2 * u / c[2], -2 * w / c[3], -2 * u * u / c[2], -2 * w * w / c[3]])
        A = [[sum(j[a] * j[b] for j in J) for b in range(4)] for a in range(4)]
        d = solve(A, [sum(j[a] * v for j, v in zip(J, r)) for a in range(4)])
        c = [p + q for p, q in zip(c, d)]
        if max(map(abs, d)) < 1e-12:
            return [v * G for v in c]
    raise ArithmeticError("fit did not converge")


def residuals(P, c):
    """|a| - 1 in g for each pose."""
    return [math.sqrt(((x - c[0]) / c[2]) ** 2 + ((z - c[1]) / c[3]) ** 2 + (y / G) ** 2) - 1
            for x, y, z in P]


def verdict(C):
    """C: three fits. Returns (ok, mean, sd) with scale sd in percent of the mean."""
    mean = [st.mean(c[i] for c in C) for i in range(4)]
    sd = [st.stdev(c[i] for c in C) for i in range(4)]
    sd[2], sd[3] = 100 * sd[2] / mean[2], 100 * sd[3] / mean[3]
    return (sd[0] <= SD_OFFSET and sd[1] <= SD_OFFSET and sd[2] <= SD_SCALE and sd[3] <= SD_SCALE), mean, sd


def synth(c, rng, oy=-150.0, noise=10.0):
    P = []
    for p in (0, 15, 30, -45, -90, -135, 180):
        a, ro = math.radians(p + rng.gauss(0, 3)), math.radians(rng.gauss(0, 1.5))
        P.append((c[0] - c[2] * math.cos(ro) * math.sin(a) + rng.gauss(0, noise),
                  oy + G * math.sin(ro) + rng.gauss(0, noise),
                  c[1] - c[3] * math.cos(ro) * math.cos(a) + rng.gauss(0, noise)))
    return P


def selftest():
    rng, ok = random.Random(1), True
    for true in ((0, 0, G, G), (300, -1400, 16300, 16450), (-250, 900, 16800, 15900)):
        C = [fit(synth(true, rng)) for _ in range(3)]
        good, mean, sd = verdict(C)
        err = [mean[0] - true[0], mean[1] - true[1],
               100 * (mean[2] / true[2] - 1), 100 * (mean[3] / true[3] - 1)]
        hit = good and abs(err[0]) <= 100 and abs(err[1]) <= 100 and abs(err[2]) <= 1 and abs(err[3]) <= 1
        ok &= hit
        print("known answer", true, "error", [round(e, 2) for e in err], "OK" if hit else "BAD")
    # Positive control: an unrepeatable sensor must be rejected
    C = [fit(synth((300 + k, -1400, 16300, 16450), rng)) for k in (-200, 0, 200)]
    rejected = not verdict(C)[0]
    print("offset changing by 200 LSB between reps rejected:", rejected)
    # Positive control: without spread in the poses the fit must not succeed quietly
    try:
        c = fit([(0.0, 0.0, -G)] * 7)
        degenerate = False
        print("identical poses gave", c)
    except (ArithmeticError, OverflowError):
        degenerate = True
    print("identical poses refused:", degenerate)
    return 0 if ok and rejected and degenerate else 1


def main():
    if sys.argv[1:] == ["selftest"]:
        return selftest()
    with open(os.path.join(HERE, "attempts.jsonl")) as f:
        E = [json.loads(x) for x in f]
    code = 0
    B = {}
    for e in E:
        if e["kind"] == "static" and e["valid"]:
            if e["run"] in B:
                print("STOP: more than one valid recording of static run", e["run"])
                return 1
            with open(os.path.join(HERE, e["file"])) as f:
                B[e["run"]] = st.mean(int(r["gy"]) for r in csv.DictReader(f))
    print("static void attempts:", sum(e["kind"] == "static" and not e["valid"] for e in E))
    if sorted(B) == [1, 2, 3]:
        b = [B[k] for k in (1, 2, 3)]
        ok = st.stdev(b) <= SD_BIAS
        print(f"gy bias runs={[round(v, 2) for v in b]} mean={st.mean(b):.2f} sd={st.stdev(b):.2f} LSB "
              f"-> {'PASS' if ok else 'FAIL'}")
        code |= not ok
    else:
        print("gy bias: need 3 valid runs, have", sorted(B))
        code = 1
    V = {}
    for e in E:
        if e["kind"] == "pose" and e["valid"]:
            key = (e["rep"], e["pose"])
            if key in V:
                print("STOP: more than one valid recording of", key)
                return 1
            V[key] = e["mean"]
    print("pose void attempts:", sum(e["kind"] == "pose" and not e["valid"] for e in E))
    if sorted(V) != [(r, p) for r in (1, 2, 3) for p in range(1, 8)]:
        print(f"accel: need 21 valid poses, have {len(V)}")
        return 1
    C = []
    for rep in (1, 2, 3):
        P = [tuple(V[(rep, p)][k] for k in ("ax", "ay", "az")) for p in range(1, 8)]
        c = fit(P)
        C.append(c)
        print(f"rep{rep} ox={c[0]:.1f} oz={c[1]:.1f} LSB sx={c[2]:.1f} sz={c[3]:.1f} LSB/g "
              f"| |a|-1 [mg] {[round(1000 * r, 1) for r in residuals(P, c)]}")
    ok, mean, sd = verdict(C)
    print(f"mean ox={mean[0]:.1f} oz={mean[1]:.1f} sx={mean[2]:.1f} sz={mean[3]:.1f} | "
          f"sd ox={sd[0]:.1f} oz={sd[1]:.1f} LSB sx={sd[2]:.2f} sz={sd[3]:.2f} % -> {'PASS' if ok else 'FAIL'}")
    return int(code or not ok)


if __name__ == "__main__":
    sys.exit(main())
