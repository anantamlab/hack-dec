"""Find and dump the slow CP-SAT call of the first fixture family (same RNG stream as fixtures.py)."""
import sys, time
from decimal import Decimal
sys.argv = ["fixtures.py", "unused.json", "16"]
src = open("fixtures.py").read().split("def main():")[0]
exec(compile(src, "fixtures.py", "exec"))
from orchestrate import solver as S
for i in range(2):
    sb, obs, budget = random_case("mixed")
    for objective in OBJECTIVES:
        prio = []
        if objective == "priority_fill":
            prio = [f"{s.scope_id}|{a.ad_id}" for s in sb.scopes for a in sb.ads if (s.scope_id, a.ad_id) in set(sb.cells())]
            rng.shuffle(prio)
        t = time.perf_counter(); res = solve(sb, {}, obs, objective, Decimal(budget), priority=prio); dt = time.perf_counter() - t
        if dt > 5:
            an = S.analyse(sb, {}, obs)
            print(i, objective, round(dt, 1), res["status"], res["method"], res["proved_optimal"], res["objective_exact"], "budget", budget)
            print(" legal", {S._key(c): (b.ub_usd, b.block_price, b.rate) for c, b in an.legal.items()})
            print(" groups", an.groups, "atmost", an.at_most, "linear", an.linear, "blocks", an.blocks)
            print(" coef", {S._key(c): S._coefficient(an, c, objective) for c in an.legal})
