"""Discriminability of the B34 rule (AGENTS.md 4-4) by resampling Kd 0 trials.

Each trial is given as R1:fall, R1 in deg from tools/catch_features.py, or
no_cross:fall; fall is 1 or 0. no_cross gets --no-cross deg in the mean.
Draws D0 and D2 groups of --n trials with replacement from the same pool, then
applies the B34 1-4 rule per direction (settle part 3 left out: no settle data):
  improve: falls(D2) <= falls(D0) and mean R1(D2) < mean R1(D0) and every
           R1(D2) < mean R1(D0)
  worsen:  falls(D2) > falls(D0) or (mean R1(D2) > mean R1(D0) and every
           R1(D2) > mean R1(D0))
Null: both from the pool. Shifted: D2 R1 - delta (clipped at 0) and + delta,
falls kept as drawn (the shift does not move falls: conservative for part 1).

usage: python3 tools/r1_discrim.py 0.96:0 1.77:1 no_cross:1 ... [--n 3] [--reps 20000]
       [--seed 34] [--no-cross 5.0] [--deltas 0.5,1.0]
"""
import argparse
import random


def rule(d0, d2):
    f0, f2 = sum(x[1] for x in d0), sum(x[1] for x in d2)
    m0 = sum(x[0] for x in d0) / len(d0)
    m2 = sum(x[0] for x in d2) / len(d2)
    if f2 <= f0 and m2 < m0 and all(x[0] < m0 for x in d2):
        return "improve"
    if f2 > f0 or (m2 > m0 and all(x[0] > m0 for x in d2)):
        return "worsen"
    return "undecided"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("trials", nargs="+")
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--reps", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=34)
    ap.add_argument("--no-cross", type=float, default=5.0)
    ap.add_argument("--deltas", default="0.5,1.0")
    a = ap.parse_args()
    pool = []
    for s in a.trials:
        v, fl = s.split(":")
        pool.append((a.no_cross if v == "no_cross" else float(v), int(fl)))
    print(f"pool n={len(pool)}  falls={sum(x[1] for x in pool)}  "
          f"R1={[round(x[0], 2) for x in pool]}  no_cross={a.no_cross}  "
          f"groups {a.n} vs {a.n}  reps {a.reps}  seed {a.seed}")
    rng = random.Random(a.seed)
    cases = [("null", 0.0)]
    for d in a.deltas.split(","):
        cases += [(f"D2 R1 -{d}", -float(d)), (f"D2 R1 +{d}", float(d))]
    for name, d in cases:
        cnt = {"improve": 0, "worsen": 0, "undecided": 0}
        for _ in range(a.reps):
            d0 = [rng.choice(pool) for _ in range(a.n)]
            d2 = [(max(0.0, v + d), fl) for v, fl in (rng.choice(pool) for _ in range(a.n))]
            cnt[rule(d0, d2)] += 1
        print(f"{name:12s} improve {100 * cnt['improve'] / a.reps:5.1f} %  "
              f"worsen {100 * cnt['worsen'] / a.reps:5.1f} %  "
              f"undecided {100 * cnt['undecided'] / a.reps:5.1f} %")


if __name__ == "__main__":
    main()
