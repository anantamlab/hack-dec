"""Independent fixtures: existing code (pure-math wilson_interval) and SciPy/numpy formulas vs statsmodels.

Ground truth: published textbook values (Newcombe 1998a/b, Cohen 1988 via the arcsine formula),
exact binomial enumeration of coverage / type-I error, and Monte Carlo where enumeration is not exact.
Run with the phase-4.5 venv that has statsmodels installed. Prints JSON.
"""
import json, math, sys, time
from pathlib import Path
import numpy as np
from scipy import stats
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "code"))
from orchestrate.calc.stats import wilson_interval  # existing implementation (no SciPy inside)

t0 = time.perf_counter()
import statsmodels
from statsmodels.stats.proportion import proportion_confint, proportions_ztest, confint_proportions_2indep
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize
from statsmodels.stats.multitest import multipletests
IMPORT_S = time.perf_counter() - t0
Z = stats.norm.ppf(0.975)
out = {"statsmodels": statsmodels.__version__, "statsmodels_import_s": round(IMPORT_S, 3)}

# 1. Wilson single proportion -------------------------------------------------------------
# Newcombe (1998a) Table I, method 3 (score, no continuity correction).
book = {(81, 263): (0.2553, 0.3662), (15, 148): (0.0624, 0.1605), (0, 20): (0.0, 0.1611), (1, 29): (0.0061, 0.1718)}
w = {}
for (k, n), (lo, hi) in book.items():
    e = wilson_interval(k, n); s = proportion_confint(k, n, 0.05, "wilson")
    w[f"{k}/{n}"] = {"book": [lo, hi], "existing": [round(e[0], 4), round(e[1], 4)], "statsmodels": [round(s[0], 4), round(s[1], 4)],
                     "existing_matches_book_4dp": abs(round(e[0], 4) - lo) <= 1e-4 and abs(round(e[1], 4) - hi) <= 1e-4}
maxdiff = 0.0
for n in range(1, 401):
    for k in range(n + 1):
        e = wilson_interval(k, n, z=Z); s = proportion_confint(k, n, 0.05, "wilson")
        maxdiff = max(maxdiff, abs(e[0] - s[0]), abs(e[1] - s[1]))
def coverage(n, p, ci):
    ks = np.arange(n + 1); pmf = stats.binom.pmf(ks, n, p)
    return float(sum(pmf[k] for k in ks if ci(k, n)[0] <= p <= ci(k, n)[1]))
grid = [(n, p) for n in (10, 20, 50, 100) for p in (0.01, 0.05, 0.1, 0.3, 0.5)]
cov = {"wilson": [coverage(n, p, wilson_interval) for n, p in grid],
       "wald": [coverage(n, p, lambda k, n: (k / n - Z * math.sqrt(k / n * (1 - k / n) / n), k / n + Z * math.sqrt(k / n * (1 - k / n) / n))) for n, p in grid]}
out["wilson"] = {"textbook": w, "max_abs_diff_existing_vs_statsmodels_n<=400_same_z": maxdiff,
                 "existing_default_z": 1.96, "z_1.96_vs_1.959964_max_shift": max(abs(wilson_interval(k, n)[i] - wilson_interval(k, n, z=Z)[i]) for n in range(1, 201) for k in range(n + 1) for i in (0, 1)),
                 "exact_coverage_min": {k: round(min(v), 4) for k, v in cov.items()},
                 "exact_coverage_mean": {k: round(float(np.mean(v)), 4) for k, v in cov.items()}}

# 2. Two-proportion tests --------------------------------------------------------------------
def z_pooled(x1, n1, x2, n2):
    p = (x1 + x2) / (n1 + n2); se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    return (x1 / n1 - x2 / n2) / se if se > 0 else 0.0, (2 * stats.norm.sf(abs((x1 / n1 - x2 / n2) / se)) if se > 0 else 1.0)
cases = [(30, 200, 18, 210), (5, 12, 1, 14), (0, 20, 4, 18), (120, 2227, 95, 2100), (3, 6, 0, 9)]
zt = []
for x1, n1, x2, n2 in cases:
    zs, ps = proportions_ztest([x1, x2], [n1, n2])
    zz, pz = z_pooled(x1, n1, x2, n2)
    pf = stats.fisher_exact([[x1, n1 - x1], [x2, n2 - x2]]).pvalue
    pb = stats.boschloo_exact([[x1, x2], [n1 - x1, n2 - x2]]).pvalue if n1 + n2 <= 60 else None  # exact unconditional; too slow for large n
    zt.append({"x1/n1,x2/n2": f"{x1}/{n1},{x2}/{n2}", "z_scipy_formula": round(zz, 6), "z_statsmodels": round(float(zs), 6),
               "p_z": round(pz, 5), "p_fisher": round(pf, 5), "p_boschloo": None if pb is None else round(pb, 5)})
# exact type-I error of each test at alpha .05 under H0 p1=p2=p, small unequal arms
def size(n1, n2, p, test):
    tot = 0.0
    for x1 in range(n1 + 1):
        for x2 in range(n2 + 1):
            if test(x1, n1, x2, n2) < 0.05:
                tot += stats.binom.pmf(x1, n1, p) * stats.binom.pmf(x2, n2, p)
    return tot
tests = {"z_pooled": lambda a, b, c, d: z_pooled(a, b, c, d)[1],
         "fisher": lambda a, b, c, d: stats.fisher_exact([[a, b - a], [c, d - c]]).pvalue}
sz = {}
for n1, n2 in [(12, 14), (20, 9), (40, 40)]:
    for p in (0.05, 0.2, 0.5):
        sz[f"n={n1},{n2} p={p}"] = {k: round(size(n1, n2, p, f), 4) for k, f in tests.items()}
out["two_proportion"] = {"fixtures": zt, "max_abs_z_diff": max(abs(r["z_scipy_formula"] - r["z_statsmodels"]) for r in zt),
                         "exact_type1_at_0.05": sz,
                         "z_max_size": max(v["z_pooled"] for v in sz.values()), "fisher_max_size": max(v["fisher"] for v in sz.values())}

# 3. Newcombe hybrid score interval for p1 - p2 (method 10) -----------------------------------
def newcombe(x1, n1, x2, n2, z=Z):
    l1, u1 = wilson_interval(x1, n1, z); l2, u2 = wilson_interval(x2, n2, z)
    p1, p2 = x1 / n1, x2 / n2; d = p1 - p2
    return d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
nbook = {(56, 70, 48, 80): (0.0524, 0.3339), (9, 10, 3, 10): (0.1705, 0.8090)}  # Newcombe (1998b) Table II, method 10
nb = {}
for (a, b, c, d), (lo, hi) in nbook.items():
    mine = newcombe(a, b, c, d); sm = confint_proportions_2indep(a, b, c, d, method="newcomb")
    nb[f"{a}/{b}-{c}/{d}"] = {"book": [lo, hi], "numpy": [round(mine[0], 4), round(mine[1], 4)], "statsmodels": [round(float(sm[0]), 4), round(float(sm[1]), 4)]}
nd = 0.0
for n1, n2 in [(5, 7), (12, 30), (40, 41)]:
    for x1 in range(n1 + 1):
        for x2 in range(n2 + 1):
            m = newcombe(x1, n1, x2, n2); s = confint_proportions_2indep(x1, n1, x2, n2, method="newcomb")
            nd = max(nd, abs(m[0] - s[0]), abs(m[1] - s[1]))
# exact coverage of Newcombe vs Wald difference interval
def cov2(n1, n2, p1, p2, ci):
    tot = 0.0
    for x1 in range(n1 + 1):
        for x2 in range(n2 + 1):
            lo, hi = ci(x1, n1, x2, n2)
            if lo <= p1 - p2 <= hi:
                tot += stats.binom.pmf(x1, n1, p1) * stats.binom.pmf(x2, n2, p2)
    return tot
def wald2(x1, n1, x2, n2):
    p1, p2 = x1 / n1, x2 / n2; se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2); d = p1 - p2
    return d - Z * se, d + Z * se
cg = [(15, 20, 0.1, 0.05), (30, 30, 0.2, 0.1), (12, 40, 0.5, 0.3), (50, 50, 0.05, 0.05)]
out["newcombe_difference"] = {"textbook": nb, "max_abs_diff_numpy_vs_statsmodels": nd,
                              "exact_coverage": {f"{a},{b},{c},{d}": {"newcombe": round(cov2(a, b, c, d, newcombe), 4), "wald": round(cov2(a, b, c, d, wald2), 4)} for a, b, c, d in cg}}

# 4. Power / sample size per arm ---------------------------------------------------------------
def n_per_arm(p1, p2, alpha=0.05, power=0.8):
    h = 2 * math.asin(math.sqrt(p1)) - 2 * math.asin(math.sqrt(p2))
    # var(2 asin sqrt(p_hat)) ~ 1/n per arm, so the difference has variance 2/n (v1 of this script
    # omitted the factor 2; the statsmodels oracle and Monte Carlo power 0.51 exposed it).
    return 2 * ((stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)) / abs(h)) ** 2
pw = {}
for p1, p2 in [(0.65, 0.45), (0.10, 0.05), (0.03, 0.02)]:
    es = proportion_effectsize(p1, p2)
    sm = NormalIndPower().solve_power(effect_size=es, alpha=0.05, power=0.8, ratio=1.0)
    # Monte Carlo power of the pooled z-test at the formula's n (rounded up)
    n = math.ceil(n_per_arm(p1, p2)); rng = np.random.default_rng(7)
    x1 = rng.binomial(n, p1, 20000); x2 = rng.binomial(n, p2, 20000)
    pp = (x1 + x2) / (2 * n); se = np.sqrt(pp * (1 - pp) * 2 / n)
    with np.errstate(divide="ignore", invalid="ignore"):
        zz = np.where(se > 0, (x1 - x2) / n / se, 0.0)
    pw[f"{p1} vs {p2}"] = {"cohen_h": round(es, 4), "n_formula_v1_no_factor_2": round(n_per_arm(p1, p2) / 2, 2), "n_formula": round(n_per_arm(p1, p2), 2), "n_statsmodels": round(float(sm), 2),
                          "mc_power_at_ceil_n": round(float(np.mean(np.abs(zz) > Z)), 4)}
out["power"] = pw  # Cohen (1988) table: h=0.40 needs 98 per group at .05 two-sided / .80

# 5. Multiple comparisons ---------------------------------------------------------------------
pv = np.array([0.01, 0.04, 0.03, 0.005, 0.20])
holm = np.minimum(1, np.maximum.accumulate((len(pv) - np.arange(len(pv))) * np.sort(pv)))[np.argsort(np.argsort(pv))]
out["multiple_testing"] = {"holm_numpy": holm.round(4).tolist(), "holm_statsmodels": multipletests(pv, method="holm")[1].round(4).tolist(),
                           "bh_scipy": stats.false_discovery_control(pv).round(4).tolist(), "bh_statsmodels": multipletests(pv, method="fdr_bh")[1].round(4).tolist()}

# 6. Ratio metric with equal spend: outcome counts as Poisson, conditional exact binomial -------
from statsmodels.stats.rates import test_poisson_2indep
rr = []
for k1, k2 in [(9, 4), (30, 18), (3, 0)]:
    ps = stats.binomtest(k1, k1 + k2, 0.5).pvalue
    sm = test_poisson_2indep(k1, 1.0, k2, 1.0, method="exact-cond").pvalue
    rr.append({"k": [k1, k2], "scipy_binomtest": round(ps, 5), "statsmodels_exact_cond": round(float(sm), 5)})
out["count_ratio_equal_spend"] = rr
json.dump(out, sys.stdout, indent=1, default=float)
