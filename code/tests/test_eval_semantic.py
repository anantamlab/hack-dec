"""Track E: semantic rubric client. Unit tests use a mock transport; one live test is marked."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from evaluation import semantic
from evaluation.data import DatasetView, read_requests
from evaluation.harness import evaluate_rows, read_output
from orchestrate.contracts.verdict import CaseEvaluation

DS = Path(__file__).resolve().parents[2] / "dataset"
REQ = DS / "sample_marketing_requests.csv"
SECRET = "sk-test-not-a-real-key"


@pytest.fixture(scope="module")
def data():
    view = DatasetView(DS)
    reqs = {r["case_id"]: r for r in read_requests(REQ)}
    _, rows, _ = read_output(DS / "sample_output.csv")
    return view, reqs, {r["case_id"]: r for r in rows}


def _answer(fail: str | None = None) -> dict:
    return {k: {"verdict": "fail" if k == fail else "pass", "reason": f"ok {k}"} for k in semantic.CRITERIA}


def _client(handler) -> semantic.SemanticClient:
    return semantic.SemanticClient(key=SECRET, transport=httpx.MockTransport(handler))


def _reply(answer, status=200, usage=None):
    body = {"choices": [{"message": {"content": json.dumps(answer)}}],
            "usage": usage or {"prompt_tokens": 1200, "completion_tokens": 3000, "total_tokens": 4200}}
    return httpx.Response(status, json=body)


def test_payload_rules(data):
    view, reqs, rows = data
    seen = {}

    def handler(request: httpx.Request):
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["authorization"]
        seen["url"] = str(request.url)
        return _reply(_answer())

    out = semantic.grade_case(view, reqs["case_01"], rows["case_01"], _client(handler))
    body = seen["body"]
    assert seen["url"] == semantic.API_URL and body["model"] == "subq-savant-1.4"
    assert "temperature" not in body and body["max_tokens"] >= 4000
    rf = body["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert set(rf["json_schema"]["schema"]["required"]) == set(semantic.CRITERIA)
    assert seen["auth"] == f"Bearer {SECRET}"
    assert SECRET not in json.dumps(body) and SECRET not in json.dumps(out)
    assert out["kind"] == "semantic" and out["rubric"] == "pass" and out["failed"] is None
    assert out["total_tokens"] == 4200.0
    assert all(isinstance(v, (str, float)) or v is None for v in out.values())  # contract value types
    CaseEvaluation(case_id="case_01", verdict="pass", semantic=out)  # validates against the contract


def test_retry_on_rate_limit(data):
    view, reqs, rows = data
    calls = []

    def handler(request):
        calls.append(1)
        return _reply(_answer()) if len(calls) == 3 else httpx.Response(429, json={"error": "limit"})

    client = semantic.SemanticClient(key=SECRET, transport=httpx.MockTransport(handler), backoff_s=0)
    assert semantic.grade_case(view, reqs["case_01"], rows["case_01"], client)["rubric"] == "pass"
    assert len(calls) == 3
    calls.clear()
    client = semantic.SemanticClient(key=SECRET, transport=httpx.MockTransport(lambda r: (calls.append(1), httpx.Response(429))[1]),
                                     retries=2, backoff_s=0)
    assert semantic.grade_case(view, reqs["case_01"], rows["case_01"], client)["rubric"] == "error"
    assert len(calls) == 3


def test_small_max_tokens_rejected():
    with pytest.raises(ValueError):
        semantic.SemanticClient(key=SECRET, max_tokens=1000)


def test_fail_and_error_paths(data):
    view, reqs, rows = data
    out = semantic.grade_case(view, reqs["case_01"], rows["case_01"],
                              _client(lambda r: _reply(_answer("rationale_grounded"))))
    assert out["rubric"] == "fail" and out["failed"] == "rationale_grounded"
    assert out["rationale_grounded"] == "fail" and out["rationale_grounded.reason"]
    bad = _answer()
    del bad["comparison_interpretation"]
    for handler in (lambda r: _reply(bad), lambda r: _reply(_answer(), status=400),
                    lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})):
        out = semantic.grade_case(view, reqs["case_01"], rows["case_01"], _client(handler))
        assert out["rubric"] == "error" and SECRET not in out["error"]


def test_evidence_is_visible_and_cited(data):
    view, reqs, rows = data
    for cid in ("case_01", "case_04", "case_18"):
        req, row = reqs[cid], rows[cid]
        ev = semantic.evidence_rows(view, req, row)
        assert ev
        for sid in ev:
            date = view.source_date(sid)
            assert date is None or date <= req["as_of"]
        cited = json.dumps([row["evidence_refs_json"], row["creative_recommendations_json"], row["comparisons_json"]])
        assert all(sid in cited for sid in ev)


def test_future_rows_hidden(data, tmp_path):
    view, reqs, rows = data
    req = reqs["case_04"]
    late = sorted(view.rows_after(req, view.case_delivery_ids(req)))
    assert late
    row = dict(rows["case_04"], evidence_refs_json=json.dumps(late))
    assert all(sid not in semantic.evidence_rows(view, req, row) for sid in late)


def test_env_file_and_key(tmp_path):
    p = tmp_path / "secrets.env"
    p.write_text("# comment\n\nexport OTHER=1\nSUBQ_API_KEY=\"abc=def\"\n", encoding="utf-8")
    assert semantic.read_env_file(p) == {"OTHER": "1", "SUBQ_API_KEY": "abc=def"}
    assert semantic.api_key({"ORCH_ENV_FILE": str(p)}) == "abc=def"
    assert semantic.api_key({"SUBQ_API_KEY": "direct", "ORCH_ENV_FILE": str(p)}) == "direct"
    assert semantic.api_key({}) is None
    assert "abc" not in repr(semantic.SemanticClient(key="abc=def"))


def test_grade_evaluations_keeps_mechanical(data):
    view, reqs, rows = data
    results = evaluate_rows(DS, REQ, DS / "sample_output.csv", oracle=False, view=view)
    before = [(r.verdict, len(r.mechanical_failures)) for r in results]
    semantic.grade_evaluations(view, list(reqs.values()), list(rows.values()), results,
                               _client(lambda r: _reply(_answer("test_design_answers_question"))),
                               case_ids={"case_01", "case_02"})
    assert [(r.verdict, len(r.mechanical_failures)) for r in results] == before
    graded = {r.case_id for r in results if r.semantic.get("kind") == "semantic"}
    assert graded == {"case_01", "case_02"}
    assert all(r.semantic == {"rubric": "unverified"} for r in results if r.case_id not in graded)


@pytest.mark.live
def test_live_one_worked_plan(data):
    key = semantic.api_key()
    if key is None:
        pytest.skip("set SUBQ_API_KEY or ORCH_ENV_FILE")
    view, reqs, rows = data
    out = semantic.grade_case(view, reqs["case_01"], rows["case_01"], semantic.SemanticClient(key=key))
    assert out["rubric"] in ("pass", "fail"), out.get("error")
    assert all(out[k] in semantic.VERDICTS for k in semantic.CRITERIA)
    assert key not in json.dumps(out)
