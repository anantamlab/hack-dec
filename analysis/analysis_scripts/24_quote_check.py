"""Print short evidence for named cases cited in the docs. Read-only."""
import os, sys, csv, re
sys.path.insert(0, os.path.dirname(__file__))
from common import requests, DS
req = {r["case_id"]: r for r in requests() + requests(True)}
out = {r["case_id"]: r for r in csv.DictReader(open(os.path.join(DS, "sample_output.csv"), encoding="utf-8", newline=""))} if os.path.exists(os.path.join(DS, "sample_output.csv")) else {}
for cid in sys.argv[1:]:
    r = req[cid]
    print("==", cid, "budget", r["budget_usd"], r["objective"], r.get("secondary_metric"), r.get("secondary_operator"), r.get("secondary_limit"))
    print(r["question"][:int(os.environ.get("W", "700"))])
    if cid in out:
        print("ALLOC", out[cid]["allocations_json"][:300], "UNALLOC", out[cid]["unallocated_budget_usd"])
