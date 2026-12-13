"""Run from code/ with the main checkout's venv Python."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from orchestrate.contracts.obligations import Deliverable
from tests.test_p5_verify_evidence import SPAN, Case, _rec, verify_with
from tests.test_p5_verify_evidence import SegmentRow

durations = {"ad_13": 10005.0, "ad_12": 18000.0}
cases = [
    ("control", "ad_13 at 00:14; borrow the ad_12 opening", "ad_13", True, True),
    ("sentence", "Use the scene from ad_12 after the intro at 00:14! Cut ad_13 first.", "ad_13", True, True),
    ("sentence control", "Use the scene from ad_12 after the intro at 00:14. Cut ad_13 first.", "ad_13", False, False),
    ("adjacent", "ad_13 at 00:14, then use ad_12 at 00:03", "ad_13", False, False),
    ("range", "ad_13 at 00:08-00:14", "ad_13", False, False),
    ("new idea", "00:14 in ad_13 shows the presenter", None, False, False),
]

for name, reference, ad, expect_hard, expect_missing in cases:
    c = Case("case_01")
    if ad is not None:
        c.reg.add([Deliverable(kind="timestamp_citation", description="Cite the video timing", spans=SPAN)])
    seg = SegmentRow(
        segment_report_id="video-segment_99001", delivery_id="delivery_02", start_ms=10000,
        end_ms=18000, playbacks_at_start=10, playbacks_at_end=5, cta_clicks=0,
        reported_on=c.sb.request.as_of,
    )
    c.sb = c.sb.model_copy(update={"segments": [*c.sb.segments, seg]})
    draft = _rec(c, reference=reference, ad_variant_id=ad, source_ids=[seg.segment_report_id])
    verdict = verify_with(c, draft, durations)
    hard = any(x.code == "CITATION_UNKNOWN" and x.path == "creative_recommendations[0].reference"
               for x in verdict.violations)
    missing = any(x.code == "DELIVERABLE_MISSING" for x in verdict.violations)
    advisory = any(x.code == "CITATION_UNKNOWN" and x.observed == "00:14" for x in verdict.advisories)
    assert (hard, missing) == (expect_hard, expect_missing), (name, hard, missing)
    assert advisory == (name == "adjacent"), (name, advisory)
    print(name, "accepted", verdict.accepted, "hard", hard,
          "missing deliverable", missing, "specific advisory", advisory)
