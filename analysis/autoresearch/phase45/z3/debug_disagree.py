"""Print the first solver/Z3 disagreement of the unit-test fixture generator, with the solver internals."""
import random, sys
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "code"))
from orchestrate import solver as S
from orchestrate.solver import OBJECTIVES, solve
from tests import z3_oracle
from tests.test_z3_oracle import _case
for cents in (False, True):
    rng = random.Random(20261213 + cents)
    done = False
    for i in range(12):
        sb, obs, budget = _case(rng, cents)
        for objective in OBJECTIVES:
            res = solve(sb, {}, obs, objective, Decimal(budget))
            chk = z3_oracle.cross_check(sb, {}, obs, objective, Decimal(budget), res, cents=False)
            if not chk.get("objective_agree") and chk["z3_status"] == "sat":
                an = S.analyse(sb, {}, obs)
                m = z3_oracle.build(sb, {}, obs, objective, Decimal(budget))
                z = z3_oracle.z3_solve(m)
                print("cents", cents, "i", i, objective, "budget", budget, "unit", chk["unit"], res["method"], res["status"], res["proved_optimal"])
                print(" solver x", {f"{a['scope_id']}|{a['ad_id']}": a["allocation_usd"] for a in res["allocations"]}, res["objective_exact"])
                print(" z3 x", {S._key(c): v for c, v in z["x"].items() if v}, z["objective"], "viol", z3_oracle.violations(m, z["x"]))
                print(" legal", {S._key(c): (b.ub_usd, b.block_price) for c, b in an.legal.items()}, "excluded", an.excluded)
                print(" cons", m.cons, "coef", m.coef, "blocks", an.blocks)
                print(" scope caps", an.scope_caps, "limits", an.ad_limits)
                done = True
                break
        if done:
            break
