"""Pre-registered stats for rigorous batch (2026-12-09).
usage: python3 stats.py scores.json
scores.json: {"strata": {"<scene>": {"a": [scores...], "b": [scores...]}}, "binary": {"<name>": {"a": [0/1...], "b": [0/1...]}}}
- strata: per-run integer scores. Statistic = sum over strata of (mean_a - mean_b).
  Two-sided permutation test, labels shuffled within each stratum, 20000 draws, seed 1209.
  Effect sizes per stratum: mean diff with percentile bootstrap 95% CI (20000, seed 1209), Cliff's delta.
- binary: Fisher exact two-sided on 2x2 table.
"""
import json, random, sys
from math import comb

def mean(x): return sum(x) / len(x)

def perm_test(strata, draws=20000, seed=1209):
    rng = random.Random(seed)
    obs = sum(mean(s["a"]) - mean(s["b"]) for s in strata.values())
    hits = 0
    for _ in range(draws):
        tot = 0.0
        for s in strata.values():
            pool = s["a"] + s["b"]; rng.shuffle(pool)
            na = len(s["a"]); tot += mean(pool[:na]) - mean(pool[na:])
        if abs(tot) >= abs(obs) - 1e-12: hits += 1
    return obs, (hits + 1) / (draws + 1)

def boot_ci(a, b, draws=20000, seed=1209):
    rng = random.Random(seed); ds = []
    for _ in range(draws):
        ra = [rng.choice(a) for _ in a]; rb = [rng.choice(b) for _ in b]
        ds.append(mean(ra) - mean(rb))
    ds.sort(); return ds[int(0.025 * draws)], ds[int(0.975 * draws) - 1]

def cliffs(a, b):
    gt = sum(1 for x in a for y in b if x > y); lt = sum(1 for x in a for y in b if x < y)
    return (gt - lt) / (len(a) * len(b))

def fisher(a, b):
    k1, n1, k2, n2 = sum(a), len(a), sum(b), len(b); K = k1 + k2; N = n1 + n2
    def p(k): return comb(n1, k) * comb(n2, K - k) / comb(N, K)
    p0 = p(k1); lo, hi = max(0, K - n2), min(K, n1)
    return k1, n1, k2, n2, sum(p(k) for k in range(lo, hi + 1) if p(k) <= p0 * (1 + 1e-9))

if __name__ == "__main__":
    d = json.load(open(sys.argv[1]))
    if d.get("strata"):
        obs, pv = perm_test(d["strata"])
        print(f"PERM sum_of_mean_diffs={obs:.3f} p_two_sided={pv:.5f}")
        for k, s in d["strata"].items():
            lo, hi = boot_ci(s["a"], s["b"])
            print(f"  {k}: mean_a={mean(s['a']):.2f} mean_b={mean(s['b']):.2f} diff={mean(s['a'])-mean(s['b']):.2f} CI95=[{lo:.2f},{hi:.2f}] cliffs_delta={cliffs(s['a'], s['b']):.2f} n={len(s['a'])}/{len(s['b'])}")
    for k, s in d.get("binary", {}).items():
        k1, n1, k2, n2, pv = fisher(s["a"], s["b"])
        print(f"FISHER {k}: a={k1}/{n1} b={k2}/{n2} p_two_sided={pv:.5f}")
