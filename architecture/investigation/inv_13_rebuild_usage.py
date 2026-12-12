"""Rebuild usage.json of a run whose earlier sessions were overwritten by a resume (runner defect fixed
in Phase 3: usage now merges sessions through usage_records.jsonl).

Primary-model usage is exact: every agent call is an `assistant` event with its usage in the case traces.
ScaleDown usage was not traced before the fix; it is estimated per case start from the last session's
measured advisor usage (`usage.json` of that session) and marked `purpose = advisor_estimated`.

Usage: python inv_13_rebuild_usage.py <run_dir> <advisor_starts_in_last_session>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code"))
from orchestrate.llm.usage import UsageMeter  # noqa: E402


def main(run_dir: Path, last_session_starts: int) -> None:
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    last = json.loads((run_dir / "usage.json").read_text(encoding="utf-8"))
    (run_dir / "usage.last_session.json").write_text(json.dumps(last, indent=1), encoding="utf-8")
    records, starts = [], 0
    for tf in sorted((run_dir / "traces").glob("*.jsonl")):
        case_id = tf.stem
        for line in tf.read_text(encoding="utf-8").splitlines():
            ev = json.loads(line)
            if ev.get("kind") == "assistant":
                records.append({"provider": "openai_compatible", "model": run["model"], "purpose": "agent",
                                "case_id": case_id, "usage": ev["usage"], "latency_s": float(ev.get("latency_s") or 0),
                                "cached": bool(ev.get("cached")), "error": None})
            elif ev.get("kind") == "start":
                starts += 1
                adv = ev.get("advisor") or {}
                if isinstance(adv.get("usage"), dict):  # traced after the fix: exact
                    records.append({"provider": "scaledown", "model": "advisor", "purpose": "advisor",
                                    "case_id": case_id, "usage": adv["usage"], "latency_s": float(adv.get("latency_s") or 0),
                                    "cached": False, "error": None})
                    continue
                for model, agg in last.get("per_model", {}).items():
                    if not model.startswith("scaledown"):
                        continue
                    calls = max(int(agg.get("calls", 1)), 1)
                    per_start = max(round(calls / max(last_session_starts, 1)), 1)
                    u = {f: int(round(agg.get(f, 0) / calls)) for f in ("input_tokens", "cached_input_tokens",
                                                                         "output_tokens", "reasoning_tokens", "image_tokens")}
                    u["cost_usd"] = agg.get("cost_usd", 0.0) / calls
                    for _ in range(per_start):
                        records.append({"provider": "scaledown", "model": model.split("/", 1)[-1],
                                        "purpose": "advisor_estimated", "case_id": case_id, "usage": u,
                                        "latency_s": 0.0, "cached": False, "error": None})
    with open(run_dir / "usage_records.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    usage = UsageMeter.from_records(records).to_json()
    usage["note"] = (f"Rebuilt from traces: agent calls exact; ScaleDown usage of {starts} case starts estimated "
                     f"from the last session ({last_session_starts} starts).")
    (run_dir / "usage.json").write_text(json.dumps(usage, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps({"records": len(records), "starts": starts, "overall": usage["overall"]}, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]))
