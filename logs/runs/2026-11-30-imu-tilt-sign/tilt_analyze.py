import csv, math, sys, statistics as st
R = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(open(sys.argv[1]))]
win = lambda a, b: [r for r in R if a <= r["t"] < b]
mean = lambda v, c: st.mean(r[c] for r in v)
th = lambda v: math.degrees(math.atan2(-mean(v, "ax"), -mean(v, "az")))
B = win(1, 18)
bias = mean(B, "gy")
print(f"gy bias={bias:.2f} LSB ({bias/131:.3f} dps), sd={st.stdev(r['gy'] for r in B):.1f} LSB, n={len(B)}; az max={max(r['az'] for r in R):.0f}")
def integ(a, b):
    v = win(a, b)
    return sum(-((p["gy"] + q["gy"]) / 2 - bias) / 131 * (q["t"] - p["t"]) for p, q in zip(v, v[1:]))
# Windows picked by eye from the 1 s means: upright before, hold, upright after
reps = [((10, 18), (29, 32), (41, 44)), ((41, 44), (51, 52.8), (59, 60)), ((59, 60), (67, 69.8), (76, 80))]
d1, d2 = [], []
for i, (u, h, e) in enumerate(reps, 1):
    U, H, E = win(*u), win(*h), win(*e)
    mid = lambda w: (w[0] + w[1]) / 2
    fa, fg = th(H) - th(U), integ(mid(u), mid(h))
    ra, rg = th(E) - th(H), integ(mid(h), mid(e))
    gf, gr = mean(win(u[1], h[0]), "gy") - bias, mean(win(h[1], e[0]), "gy") - bias
    d1.append(fg - fa); d2.append(rg - ra)
    print(f"rep{i} ax {mean(U,'ax'):.0f}->{mean(H,'ax'):.0f}->{mean(E,'ax'):.0f} | theta_acc {th(U):.2f}->{th(H):.2f}->{th(E):.2f} | "
          f"mean gy-bias fwd={gf:.0f} ret={gr:.0f} LSB | fwd acc={fa:+.2f} gyro={fg:+.2f} | ret acc={ra:+.2f} gyro={rg:+.2f}")
print(f"gyro-acc fwd mean={st.mean(d1):+.2f} sd={st.stdev(d1):.2f}; ret mean={st.mean(d2):+.2f} sd={st.stdev(d2):.2f} deg (n=3 each)")
