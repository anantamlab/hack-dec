"""Track A: evidence gateway (cutoff, snapshot roles, limit classes, peers, sentences, briefs)."""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import date
from pathlib import Path

import pytest

from orchestrate.contracts.sandbox import Delivery
from orchestrate.gateway import DASHBOARD_PREFIX, Dataset, _snapshot_roles, limit_classes, split_sentences

DS = Path(__file__).resolve().parents[2] / "dataset"


@pytest.fixture(scope="module")
def ds():
    return Dataset(DS)


@pytest.fixture(scope="module")
def samples(ds):
    return ds.requests(DS / "sample_marketing_requests.csv")


@pytest.fixture(scope="module")
def all_requests(ds, samples):
    # Structural leakage check only; the scored file is never used for tuning.
    return samples + ds.requests(DS / "marketing_requests.csv")


def _raw(name, sql, args=()):
    con = sqlite3.connect(f"file:{(DS / (name + '.sqlite')).as_posix()}?mode=ro", uri=True)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def test_loads_read_only_and_counts(ds, samples):
    assert len(samples) == 37
    assert len(ds.briefs) == 30
    assert len(ds.scopes) == 1239 and len(ds.deliveries) == 2155 and len(ds.ads) == 221


def test_no_leakage_over_all_537_requests(ds, all_requests):
    assert len(all_requests) == 537
    bad = 0
    withheld = 0
    for rq in all_requests:
        sb = ds.sandbox(rq)
        a = rq.as_of
        bad += sum(r.reported_on > a for r in sb.outcomes + sb.secondaries + sb.limits + sb.ab_rows + sb.segments)
        bad += sum(d.delivery_date > a for d in sb.deliveries)
        # limits: in force only when effective by as_of; announced rows are exactly those effective later
        for lim in sb.limits:
            assert (lim.limit_class == "announced_not_effective") == (lim.effective_on > a)
        withheld += sb.withheld_rows
    assert bad == 0
    assert withheld > 0  # the cutoff actually removes rows


def test_snapshot_roles_follow_reported_on_not_report_id(ds, all_requests):
    """Latest visible reported_on per (delivery, event|metric) is current, the rest superseded."""
    for rq in all_requests:
        sb = ds.sandbox(rq)
        for rows, key in ((sb.outcomes, lambda r: (r.delivery_id, r.event)), (sb.secondaries, lambda r: (r.delivery_id, r.metric))):
            groups = defaultdict(list)
            for r in rows:
                groups[key(r)].append(r)
            for grp in groups.values():
                # a dashboard export never replaces a settled count (harness-v2.1 / oracle rule)
                dash = [r for r in grp if (getattr(r, "measurement_definition", None) or "").startswith(DASHBOARD_PREFIX)]
                if dash and len(dash) < len(grp):
                    assert all(r.snapshot == "superseded" for r in dash)
                    grp = [r for r in grp if r not in dash]
                last = max(r.reported_on for r in grp)
                assert [r for r in grp if r.snapshot == "current"] == [r for r in grp if r.reported_on == last]
                assert all(r.snapshot == "superseded" for r in grp if r.reported_on != last)


def test_pending_then_settled_after_cutoff_stays_pending(ds, samples):
    """Pattern VP + FS: the visible pending row is current; the future settled number is withheld."""
    found = 0
    for rq in samples:
        sb = ds.sandbox(rq)
        for r in sb.secondaries:
            if r.snapshot == "current" and r.numerator is None:
                fut = _raw("secondary_reports", "select numerator from secondary_reports where delivery_id=? and metric=? "
                           "and reported_on>? and numerator is not null", (r.delivery_id, r.metric, rq.as_of.isoformat()))
                found += bool(fut)
                assert sb.current_secondary(r.delivery_id, r.metric) == r
    assert found > 0


def test_snapshot_role_function_contested_and_unordered_ids():
    rows = [
        {"report_id": "r9", "delivery_id": "d", "event": "e", "count": 216, "reported_on": date(2026, 1, 1)},
        {"report_id": "r1", "delivery_id": "d", "event": "e", "count": 96, "reported_on": date(2026, 1, 5)},
        {"report_id": "r5", "delivery_id": "x", "event": "e", "count": 3, "reported_on": date(2026, 1, 5)},
        {"report_id": "r6", "delivery_id": "x", "event": "e", "count": 4, "reported_on": date(2026, 1, 5)},
        {"report_id": "r7", "delivery_id": "y", "event": "e", "count": 4, "reported_on": date(2026, 1, 5)},
    ]
    roles = _snapshot_roles(rows, ("delivery_id", "event"), ("count",))
    assert roles == {"r9": "superseded", "r1": "current", "r5": "contested", "r6": "contested", "r7": "current"}



def test_dashboard_export_is_not_the_current_count_when_a_settled_row_exists(ds, all_requests):
    """harness-v2.1 / oracle rule: an "Operational dashboard export" row never replaces a settled count."""
    dash = "Operational dashboard export: rolling count, includes duplicates"
    rows = [
        {"report_id": "s1", "delivery_id": "d", "event": "e", "count": 13, "reported_on": date(2026, 1, 5),
         "measurement_definition": "Signed settled count"},
        {"report_id": "x1", "delivery_id": "d", "event": "e", "count": 27, "reported_on": date(2026, 1, 9),
         "measurement_definition": dash},
        {"report_id": "x2", "delivery_id": "o", "event": "e", "count": 5, "reported_on": date(2026, 1, 9),
         "measurement_definition": dash},  # dashboard rows only: the plain rule
    ]
    roles = _snapshot_roles(rows, ("delivery_id", "event"), ("count", "measurement_definition"))
    assert roles == {"s1": "current", "x1": "superseded", "x2": "current"}
    # dev case_323: the signed 13 (outcome-report_2200) is current, the dashboard 27 (5211) is not
    q = next(r for r in all_requests if r.case_id == "case_323")
    by_id = {o.report_id: o for o in ds.sandbox(q).outcomes}
    assert by_id["outcome-report_2200"].snapshot == "current" and by_id["outcome-report_2200"].count == 13
    assert by_id["outcome-report_5211"].snapshot == "superseded"

def test_limit_classes_dated_family():
    """Provisional 125 (eff 10-01), current 0 (eff 10-06), next 125 (eff 10-11, reported 10-07); as_of 10-07."""
    rows = [
        {"limit_id": "l3", "scope_id": "s", "ad_id": "a", "effective_on": date(2026, 10, 11), "reported_on": date(2026, 10, 7)},
        {"limit_id": "l1", "scope_id": "s", "ad_id": "a", "effective_on": date(2026, 10, 1), "reported_on": date(2026, 10, 1)},
        {"limit_id": "l2", "scope_id": "s", "ad_id": "a", "effective_on": date(2026, 10, 6), "reported_on": date(2026, 10, 6)},
        {"limit_id": "m1", "scope_id": "s", "ad_id": "b", "effective_on": date(2026, 10, 9), "reported_on": date(2026, 10, 5)},
    ]
    assert limit_classes(rows, date(2026, 10, 7)) == {
        "l1": "superseded", "l2": "in_force", "l3": "announced_not_effective", "m1": "announced_not_effective"}


def test_limit_in_force_matches_raw_rule(ds, samples):
    for rq in samples:
        sb = ds.sandbox(rq)
        for scope_id, ad_id in sb.cells():
            raw = _raw("ad_limits", "select limit_id from ad_limits where scope_id=? and ad_id=? and reported_on<=? and "
                       "effective_on<=? order by effective_on desc, reported_on desc limit 1",
                       (scope_id, ad_id, rq.as_of.isoformat(), rq.as_of.isoformat()))
            lim = sb.in_force_limit(scope_id, ad_id)
            assert (lim.limit_id if lim else None) == (raw[0][0] if raw else None)


def test_sandbox_contents_case_01(ds, samples):
    rq = samples[0]
    sb = ds.sandbox(rq)
    client = {s.scope_id for s in sb.scopes if not s.is_peer}
    assert client == {r[0] for r in _raw("case_scopes", "select scope_id from case_scopes where case_id=?", (rq.case_id,))}
    assert all(isinstance(sb.record(d), Delivery) for d in (x.delivery_id for x in sb.deliveries))
    assert sb.record(rq.case_id) is sb.request and sb.record(rq.campaign_id) is sb.brief
    assert sb.record("no_such_id") is None
    assert rq.case_id in sb.visible_ids()
    for (scope_id, ad_id) in sb.cells():
        assert scope_id in client
        assert all(d.scope_id == scope_id and d.ad_id == ad_id for d in sb.deliveries_of(scope_id, ad_id))
    for cid, rows in sb.comparisons().items():
        assert rows and all(r.comparison_id == cid for r in rows)
    # deterministic digest
    assert ds.sandbox(rq).digest == sb.digest
    with pytest.raises(Exception):
        sb.request = rq  # frozen


def test_peers_included_for_campaign(ds, samples):
    total_peer = 0
    for rq in samples:
        sb = ds.sandbox(rq)
        peer_ads = {a.ad_id for a in sb.ads if a.is_peer}
        expected = {r[0] for r in _raw("ads", "select ad_id from ads where ad_source='peer' and campaign_id=?", (rq.campaign_id,))}
        assert peer_ads == expected
        for d in sb.deliveries:
            if d.is_peer:
                total_peer += 1
                assert d.ad_id in peer_ads and sb.scope(d.scope_id).is_peer and sb.scope(d.scope_id).case_id is None
        assert all(c[0] in {s.scope_id for s in sb.scopes if not s.is_peer} for c in sb.cells())
    assert total_peer > 0


def test_media_refs(ds, samples):
    seen = 0
    for rq in samples:
        for ad in ds.sandbox(rq).ads:
            for i, m in enumerate(ad.media):
                seen += 1
                assert m.panel == i and (DS / m.path).is_file()
                assert m.kind == ("video" if m.path.endswith(".mp4") else "image")
    assert seen > 0


def test_briefs_parsed(ds):
    for b in ds.briefs.values():
        assert b.campaign_id.startswith("campaign_") and b.brand and b.text
        assert b.total_budget_usd and b.testing_allowance_usd and b.testing_allowance_usd < b.total_budget_usd
    amul = next(b for b in ds.briefs.values() if b.path.endswith("amul.md"))
    assert (amul.campaign_id, amul.brand, amul.total_budget_usd, amul.testing_allowance_usd) == ("campaign_16", "Amul", 450, 220)


def test_split_sentences_samples(samples):
    for rq in samples:
        s = rq.sentences
        assert s and " ".join(s) == " ".join(rq.question.split())
        for piece in s[:-1]:
            assert piece[-1] in ".?!\"')”"
    q = "Spend $9.20 per order, e.g. on ad_12 vs. ad_13 in the U.S. market. Use 2026-12-15. Area B. A note? Yes!"
    assert split_sentences(q) == ["Spend $9.20 per order, e.g. on ad_12 vs. ad_13 in the U.S. market.",
                                  "Use 2026-12-15.", "Area B.", "A note?", "Yes!"]
    assert split_sentences("") == []
    assert split_sentences('He said "stop." Then left.') == ['He said "stop."', "Then left."]
