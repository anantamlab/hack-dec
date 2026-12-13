"""Reproduce timestamp verifier behavior in memory with a worked-sample fixture."""
import sys

from scan import HOLD, ROOT

CASE_ID = "case_01"
assert CASE_ID not in HOLD
sys.path.insert(0, str(ROOT / "code"))

from tests.test_p5_verify_evidence import (  # noqa: E402
    SPAN, Case, Deliverable, SegmentRow, V, _rec, codes, verify_with,
)

case = Case(CASE_ID)
case.reg.add([Deliverable(kind="timestamp_citation", description="Cite the video timing", spans=SPAN)])
target = "ad_13"
source = "ad_12"
source_segment = SegmentRow(
    segment_report_id="video-segment_99001", delivery_id="delivery_02",
    start_ms=10000, end_ms=18000, playbacks_at_start=10, playbacks_at_end=5,
    cta_clicks=0, reported_on=case.sb.request.as_of,
)
case.sb = case.sb.model_copy(update={"segments": [*case.sb.segments, source_segment]})
durations = {target: 10005.0, source: 18000.0}
borrow = _rec(case, reference=f"Borrow the scene from {source} at 00:14",
              source_ids=[source_segment.segment_report_id])
result = verify_with(case, borrow, durations)
assert not result.accepted
assert {"CITATION_UNKNOWN", "DELIVERABLE_MISSING"} <= codes(result)
assert any(item.code == "CITATION_UNKNOWN" for item in result.advisories)
print("Valid 14 s reference to 18 s source rejected against 10.005 s target.")

for reference in ("00:61", "10:01 AM"):
    assert not V.parse_timestamps(reference)
    assert verify_with(case, _rec(case, reference=reference), durations).accepted
    print(f"{reference!r} parsed as no timestamp and passed timestamp_citation.")

assert verify_with(case, _rec(case, reference="99:59"), {}).accepted
print("With unknown duration, a parseable timestamp passes without a bounds check.")
