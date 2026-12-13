"""Evaluator v2 / v2.1: `SECONDARY_PROOF_UNVERIFIED` on a synthetic dataset.

A request that has no hand-review annotation must not fail on `S7_SECONDARY_NOT_PROVED` when its
text may authorize a bounded check of pending secondary evidence, or when the oracle cannot read
its text. The harness-v1 failure becomes the warning `SECONDARY_PROOF_UNVERIFIED` together with
`ORACLE_UNVERIFIED`. A request that the oracle reads in full, without such wording, keeps the failure.

The dataset is built here from invented records (a bike rental campaign). It is not derived from a
challenge request. It replaces the coverage that a holdout row gave before Phase 5.5.
"""
from __future__ import annotations

import csv

import pytest

from evaluation.fixtures.build_fixtures import M, brief, row
from evaluation.fixtures.builder import Builder
from evaluation.harness import evaluate_rows
from evaluation.v2 import BOUNDED_RE
from orchestrate.contracts.plan import OUTPUT_COLUMNS

EVENT, METRIC = "completed_bike_rental", "damage_claim_rate"
BOUNDED, UNREAD, PLAIN = "case_9551", "case_9552", "case_9553"
S7 = "S7_SECONDARY_NOT_PROVED"
# The oracle reads "Can we commit the last $N today?" and ignores "The client asks whether ...".
# So BOUNDED and PLAIN parse in full. UNREAD has sentences that the oracle cannot read.
ASK = "Can we commit the last $120 today? The client asks whether the ad with the open inspection can go live now"
QUESTIONS = {
    BOUNDED: ASK + ", because its claim rate stays inside the limit even if all 3 open rentals become claims.",
    UNREAD: ("The inspection of {report} has cleared 77 of its 80 rentals and found 1 damage claim. Fund that ad "
             "when the remaining 3 rentals cannot push the claim rate above the limit. Budget $120."),
    PLAIN: ASK + ".",
}
REGIONS = ((BOUNDED, "Boise"), (UNREAD, "Fresno"), (PLAIN, "Tucson"))


@pytest.fixture(scope="module")
def synthetic(tmp_path_factory):
    """Three requests with equal evidence. Each output row funds the ad whose secondary report is pending."""
    root = tmp_path_factory.mktemp("secondary_unverified")
    b = Builder(4200)
    camp, brand = "campaign_955", "Juniper Bikes"
    b.brief("juniper-bikes", brief(brand, camp, "Grow weekend rentals", "Completed bike rental", 120))
    pending_ad = b.ad(camp, brand, "Ride the river path this weekend.", "Book a bike")
    settled_ad = b.ad(camp, brand, "Two hours, one flat price.", "See prices")
    rows = []
    for case_id, region in REGIONS:
        s = b.scope(case_id, region, 1, 120.0)
        d1 = b.delivery(s, pending_ad, "2026-10-03", 40.0)
        o1 = b.outcome(d1, EVENT, 16, "2026-10-09")
        r1 = b.secondary(d1, METRIC, None, 80, "2026-10-09", settles_on="2026-10-20")
        d2 = b.delivery(s, settled_ad, "2026-10-03", 45.0)
        o2, r2 = b.outcome(d2, EVENT, 9, "2026-10-09"), b.secondary(d2, METRIC, 2, 80, "2026-10-09")
        req = b.request(
            case_id=case_id, campaign_id=camp, as_of="2026-10-12", decision_deadline="2026-10-14", budget_usd="120",
            objective="cost_per_outcome", success_event=EVENT, secondary_metric=METRIC, secondary_operator="<=",
            secondary_limit_pct="5", question=QUESTIONS[case_id].format(report=r1))
        metrics = [M(pending_ad, s, 40.0, 16, 2.5, "confirmed", None, "pending", None),
                   M(settled_ad, s, 45.0, 9, 5.0, "confirmed", 2.5, "confirmed", True)]
        refs = [(o1, "16 rentals"), (r1, "pending report, denominator 80"), (o2, "9 rentals"), (r2, "2 claims in 80")]
        rows.append(row(req, [(pending_ad, s, 120)], metrics, refs))
    b.write(root)
    out = root / "output.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return root, out


def _run(synthetic, version):
    root, out = synthetic
    return {r.case_id: r for r in evaluate_rows(root, root / "requests.csv", out, harness_version=version)}


def _codes(violations):
    return {v.code for v in violations}


def test_wording_of_the_requests():
    assert BOUNDED_RE.search(QUESTIONS[BOUNDED])
    assert not BOUNDED_RE.search(QUESTIONS[UNREAD]) and not BOUNDED_RE.search(QUESTIONS[PLAIN])
    for text in ("only if the worst case stays inside the limit", "a worst-case rate", "2 fills are unresolved",
                 "even if every open order is returned", "if each of the pending orders fails",
                 "if all the remaining rentals become claims"):
        assert BOUNDED_RE.search(text), text


def test_v1_fails_every_request(synthetic):
    got = _run(synthetic, 1)
    for cid, _ in REGIONS:
        assert got[cid].verdict == "fail" and S7 in _codes(got[cid].mechanical_failures), cid


@pytest.mark.parametrize("version", ["2", "2.1"])
@pytest.mark.parametrize("cid,parse_status", [(BOUNDED, "full"), (UNREAD, "partial")])
def test_unverified_request_text_gives_a_warning(synthetic, version, cid, parse_status):
    ev = _run(synthetic, version)[cid]
    assert ev.verdict == "pass_with_warnings", [(v.code, v.message) for v in ev.mechanical_failures]
    assert ev.mechanical_failures == []
    assert {"SECONDARY_PROOF_UNVERIFIED", "ORACLE_UNVERIFIED"} <= _codes(ev.mechanical_warnings)
    assert not ev.metrics["v2_annotated"] and ev.metrics["v2_verified"] == "no"
    assert ev.metrics["v2_parse_status"] == parse_status
    assert ev.metrics.get("v2_bounded_check_text") == ("yes" if cid == BOUNDED else None)


@pytest.mark.parametrize("version", ["2", "2.1"])
def test_plain_request_keeps_the_failure(synthetic, version):
    ev = _run(synthetic, version)[PLAIN]
    assert ev.verdict == "fail" and S7 in _codes(ev.mechanical_failures)
    assert ev.metrics["v2_parse_status"] == "full" and "v2_verified" not in ev.metrics
    assert not {"SECONDARY_PROOF_UNVERIFIED", "ORACLE_UNVERIFIED"} & _codes(ev.mechanical_warnings)
