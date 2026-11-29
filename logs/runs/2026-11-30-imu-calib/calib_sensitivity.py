"""Addendum check: do the fitted values depend on pose 6 (backward 135 deg)?

Compares the mean of three 7-pose fits with the mean of three fits without
pose 6. The limits were fixed before any fit of the real data.
Run:  python3 <this file>            real data
      python3 <this file> selftest   known-answer check
"""
import json, os, random, statistics as st, sys

import calib_fit as cf

HERE = os.path.dirname(os.path.abspath(__file__))
DROP = 6
LIM_OFFSET, LIM_SCALE = 50.0, 0.5  # LSB, %


def compare(reps):
    """reps: three lists of seven (ax, ay, az) means, in pose order."""
    full = [cf.fit(P) for P in reps]
    cut = [cf.fit([p for k, p in enumerate(P, 1) if k != DROP]) for P in reps]
    mf = [st.mean(c[i] for c in full) for i in range(4)]
    mc = [st.mean(c[i] for c in cut) for i in range(4)]
    diff = [mc[0] - mf[0], mc[1] - mf[1], 100 * (mc[2] / mf[2] - 1), 100 * (mc[3] / mf[3] - 1)]
    ok = all(abs(d) <= lim for d, lim in zip(diff, (LIM_OFFSET, LIM_OFFSET, LIM_SCALE, LIM_SCALE)))
    return ok, mf, mc, diff, cut


def selftest():
    rng, true = random.Random(2), (300, -1400, 16300, 16450)
    clean = [cf.synth(true, rng) for _ in range(3)]
    ok_clean, _, _, d1, _ = compare(clean)
    print("clean data accepted:", ok_clean, [round(d, 2) for d in d1])
    bad = [[(x * 1.05, y, z * 1.05) if k == DROP else (x, y, z) for k, (x, y, z) in enumerate(P, 1)]
           for P in clean]
    ok_bad, _, _, d2, _ = compare(bad)
    print("pose 6 made 5 % too large rejected:", not ok_bad, [round(d, 2) for d in d2])
    return 0 if ok_clean and not ok_bad else 1


def main():
    if sys.argv[1:] == ["selftest"]:
        return selftest()
    with open(os.path.join(HERE, "attempts.jsonl")) as f:
        rows = [json.loads(x) for x in f]
    V = {(e["rep"], e["pose"]): e["mean"] for e in rows if e["kind"] == "pose" and e["valid"]}
    if len(V) != 21:
        print(f"need 21 valid poses, have {len(V)}")
        return 1
    reps = [[tuple(V[(r, p)][k] for k in ("ax", "ay", "az")) for p in range(1, 8)] for r in (1, 2, 3)]
    ok, mf, mc, diff, cut = compare(reps)
    for r, c in enumerate(cut, 1):
        print(f"rep{r} without pose 6: ox={c[0]:.1f} oz={c[1]:.1f} sx={c[2]:.1f} sz={c[3]:.1f}")
    print(f"mean with pose 6:    ox={mf[0]:.1f} oz={mf[1]:.1f} sx={mf[2]:.1f} sz={mf[3]:.1f}")
    print(f"mean without pose 6: ox={mc[0]:.1f} oz={mc[1]:.1f} sx={mc[2]:.1f} sz={mc[3]:.1f}")
    print(f"difference: ox={diff[0]:+.1f} oz={diff[1]:+.1f} LSB sx={diff[2]:+.2f} sz={diff[3]:+.2f} % "
          f"-> {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
