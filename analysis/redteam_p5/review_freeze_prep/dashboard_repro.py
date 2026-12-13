"""Run with the review venv Python. Compare dev and sample sandboxes offline."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
GATEWAY = Path.home() / ".hack-dec/p5/wt-dash/code"
HARNESS = ROOT / ".claude/worktrees/agent-a80fa653a52440f9c/code"


def digests():
    helper = HERE.parents[1] / "dashboard_rows/digests.py"
    with TemporaryDirectory() as directory:
        paths = [Path(directory) / (str(i) + ".json") for i in range(2)]
        for code, path in zip((ROOT / "code", GATEWAY), paths):
            subprocess.run([sys.executable, "-B", helper, code, path], cwd=code, check=True)
        old, new = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    assert len(old) == 337 and old.keys() == new.keys()
    assert [case for case in old if old[case] != new[case]] == ["market:case_323"]


def stages_and_count():
    sys.path.insert(0, str(HARNESS))
    from collections import defaultdict
    from types import SimpleNamespace
    from evaluation.data import DatasetView
    from evaluation.oracle_v2.evidence import delivery_evidence
    sys.path.insert(0, str(GATEWAY))
    from orchestrate.calc.metrics import pooled_metrics
    from orchestrate.gateway import Dataset, _snapshot_roles
    from orchestrate.verify._index import Index

    split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
    assert "case_323" in split["dev"] and "case_323" not in split["holdout"]
    data = ROOT / "dataset"
    ds = Dataset(data)
    q = next(req for req in ds.requests(data / "marketing_requests.csv") if req.case_id == "case_323")
    sb = ds.sandbox(q)
    metrics = pooled_metrics(sb, ["delivery_1061"])
    index = Index(sb)
    count = sum(row.count for row in index.current_outcomes("delivery_1061", q.success_event))
    assert count == 13 and metrics.qualifying_outcomes.display == 13
    print("case_323", count, metrics.qualifying_outcomes.source_ids)

    dash = dict(report_id="outcome-report_2", delivery_id="d", event="e", stage="outcome", count=27,
                reported_on="2026-01-09", measurement_definition="Operational dashboard export")
    funnel = dict(dash, report_id="outcome-report_1", stage="funnel", count=13,
                  reported_on="2026-01-05", measurement_definition="Signed reconciliation")
    roles = _snapshot_roles([dash, funnel], ("delivery_id", "event"), ("count", "stage"))
    view = DatasetView.__new__(DatasetView)
    view.outcomes_of = {"d": [dash, funnel]}
    current, _ = view.current_outcome("d", "e", "2026-01-09", settled=True)
    oracle = SimpleNamespace(out_by_del={"d": [dash, funnel]}, sec_by_del=defaultdict(list))
    req = dict(as_of="2026-01-09", success_event="e", secondary_metric="x", secondary_limit_pct=None)
    oracle_row = delivery_evidence(oracle, {"delivery_id": "d", "spend_usd": 1}, req)
    assert roles == {dash["report_id"]: "superseded", funnel["report_id"]: "current"}
    assert current["count"] == 27 and oracle_row["outcomes"] == 13
    print("mixed stage: gateway has no current outcome, harness 27, oracle 13")
    oracle.out_by_del["d"] = [dash]
    assert delivery_evidence(oracle, {"delivery_id": "d", "spend_usd": 1}, req)["o_status"] == "unavailable"


if __name__ == "__main__":
    digests()
    stages_and_count()
