"""Write code/tests/data/b0_dev_subset.json: the dev rows of b0_v1_subset.json that the v2.1 tests use.

Review finding (analysis/redteam_p5/review_freeze_prep/REVIEW.md): the v2.1 tests must not load or evaluate
a holdout record. Holdout ids are dropped by id before any row is read into the new file.

Phase 5.5 note: this script is a one-time record. Its input code/tests/data/b0_v1_subset.json was removed from
the repository (it held one holdout row). The output, code/tests/data/b0_dev_subset.json, has the 15 development
rows. The input stays in the git history (commit b72e6d3); do not put it back into the working tree.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
dev, hold = set(split["dev"]), set(split["holdout"])
snap = json.loads((ROOT / "code/tests/data/harness_v1_v2_snapshot.json").read_text(encoding="utf-8"))
want = sorted(set(snap["dev_cases"]) | {"case_323"})
assert set(want) <= dev and not set(want) & hold
src = json.loads((ROOT / "code/tests/data/b0_v1_subset.json").read_text(encoding="utf-8"))
out = {k: v for k, v in src.items() if k != "cases"}
out["cases"] = {cid: src["cases"][cid] for cid in want}
out["note"] = "dev rows only (no holdout record); made by analysis/harness_v21/make_dev_fixture.py"
(ROOT / "code/tests/data/b0_dev_subset.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
print(len(out["cases"]), "dev rows")
