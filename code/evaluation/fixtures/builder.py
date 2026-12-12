"""Small builder for synthetic datasets with the exact schema of `dataset/` (8 SQLite files,
a requests CSV and a campaign_briefs folder). Used by build_fixtures.py and probes tests.
"""
from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

DDL = {
    "ab_tests": """CREATE TABLE "ab_tests" (
        comparison_id TEXT NOT NULL, arm_id TEXT NOT NULL, delivery_id TEXT NOT NULL,
        assignment_method TEXT NOT NULL, changed_element TEXT NOT NULL, held_fixed TEXT NOT NULL,
        reported_on TEXT NOT NULL, PRIMARY KEY (comparison_id,arm_id,delivery_id))""",
    "ad_limits": """CREATE TABLE ad_limits (
        limit_id TEXT PRIMARY KEY NOT NULL, scope_id TEXT NOT NULL, ad_id TEXT NOT NULL,
        max_spend_usd REAL CHECK (max_spend_usd >= 0), remaining_capacity INTEGER CHECK (remaining_capacity >= 0),
        effective_on TEXT NOT NULL, reported_on TEXT NOT NULL, reason TEXT NOT NULL,
        CHECK (max_spend_usd IS NOT NULL OR remaining_capacity IS NOT NULL))""",
    "ads": """CREATE TABLE "ads" (
        ad_id TEXT PRIMARY KEY NOT NULL, campaign_id TEXT NOT NULL, ad_copy TEXT, cta TEXT,
        media_path TEXT NOT NULL DEFAULT '', ad_source TEXT NOT NULL CHECK (ad_source IN ('campaign','peer')),
        brand TEXT NOT NULL, UNIQUE (campaign_id, ad_id))""",
    "case_scopes": """CREATE TABLE case_scopes (
        scope_id TEXT PRIMARY KEY NOT NULL, case_id TEXT, country TEXT NOT NULL, region TEXT,
        audience TEXT NOT NULL, platform TEXT NOT NULL, channel TEXT NOT NULL, device TEXT, os TEXT,
        language TEXT, age_band TEXT, eligible INTEGER CHECK (eligible IN (0,1)),
        max_spend_usd REAL CHECK (max_spend_usd >= 0),
        CHECK (case_id IS NOT NULL AND eligible IS NOT NULL
            OR case_id IS NULL AND eligible IS NULL AND max_spend_usd IS NULL))""",
    "delivery_report": """CREATE TABLE delivery_report (
        delivery_id TEXT PRIMARY KEY NOT NULL, scope_id TEXT NOT NULL, delivery_date TEXT NOT NULL,
        impressions INTEGER NOT NULL CHECK (impressions >= 0), clicks INTEGER NOT NULL CHECK (clicks >= 0),
        interactions INTEGER CHECK (interactions >= 0), video_starts INTEGER CHECK (video_starts >= 0),
        spend_usd REAL NOT NULL CHECK (spend_usd >= 0), ad_id TEXT NOT NULL)""",
    "outcome_reports": """CREATE TABLE outcome_reports (
        report_id TEXT PRIMARY KEY NOT NULL, delivery_id TEXT NOT NULL, event TEXT NOT NULL,
        stage TEXT NOT NULL CHECK (stage IN ('funnel','outcome')), count INTEGER CHECK (count >= 0),
        reported_on TEXT NOT NULL, settles_on TEXT, measurement_definition TEXT,
        CHECK (settles_on IS NULL OR (count IS NULL AND settles_on >= reported_on)),
        UNIQUE (delivery_id,event,reported_on))""",
    "secondary_reports": """CREATE TABLE secondary_reports (
        report_id TEXT PRIMARY KEY NOT NULL, delivery_id TEXT NOT NULL, metric TEXT NOT NULL,
        numerator INTEGER CHECK (numerator BETWEEN 0 AND denominator), denominator INTEGER CHECK (denominator >= 0),
        window_days INTEGER NOT NULL CHECK (window_days >= 0), reported_on TEXT NOT NULL, settles_on TEXT,
        CHECK (numerator IS NULL OR denominator IS NOT NULL),
        CHECK (settles_on IS NULL OR (numerator IS NULL AND settles_on >= reported_on)),
        UNIQUE (delivery_id,metric,reported_on))""",
    "video_segment_metrics": """CREATE TABLE video_segment_metrics (
        segment_report_id TEXT PRIMARY KEY NOT NULL, delivery_id TEXT NOT NULL,
        segment_start_ms INTEGER NOT NULL CHECK (segment_start_ms >= 0),
        segment_end_ms INTEGER NOT NULL CHECK (segment_end_ms > segment_start_ms),
        playbacks_at_start INTEGER NOT NULL CHECK (playbacks_at_start >= 0),
        playbacks_at_end INTEGER NOT NULL CHECK (playbacks_at_end BETWEEN 0 AND playbacks_at_start),
        cta_clicks INTEGER CHECK (cta_clicks >= 0), reported_on TEXT NOT NULL)""",
}
COLUMNS = {
    "ab_tests": ["comparison_id", "arm_id", "delivery_id", "assignment_method", "changed_element", "held_fixed",
                 "reported_on"],
    "ad_limits": ["limit_id", "scope_id", "ad_id", "max_spend_usd", "remaining_capacity", "effective_on",
                  "reported_on", "reason"],
    "ads": ["ad_id", "campaign_id", "ad_copy", "cta", "media_path", "ad_source", "brand"],
    "case_scopes": ["scope_id", "case_id", "country", "region", "audience", "platform", "channel", "device", "os",
                    "language", "age_band", "eligible", "max_spend_usd"],
    "delivery_report": ["delivery_id", "scope_id", "delivery_date", "impressions", "clicks", "interactions",
                        "video_starts", "spend_usd", "ad_id"],
    "outcome_reports": ["report_id", "delivery_id", "event", "stage", "count", "reported_on", "settles_on",
                        "measurement_definition"],
    "secondary_reports": ["report_id", "delivery_id", "metric", "numerator", "denominator", "window_days",
                          "reported_on", "settles_on"],
    "video_segment_metrics": ["segment_report_id", "delivery_id", "segment_start_ms", "segment_end_ms",
                              "playbacks_at_start", "playbacks_at_end", "cta_clicks", "reported_on"],
}
REQUEST_COLUMNS = ["case_id", "campaign_id", "question", "as_of", "decision_deadline", "budget_usd", "objective",
                   "success_event", "outcome_value_usd", "incentive_cost_usd", "secondary_metric",
                   "secondary_operator", "secondary_limit_pct"]


def write_tables(root: Path, tables: dict[str, list[dict]]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name, ddl in DDL.items():
        path = root / f"{name}.sqlite"
        if path.exists():
            path.unlink()
        con = sqlite3.connect(path)
        try:
            con.execute(ddl)
            cols = COLUMNS[name]
            con.executemany(f"insert into {name} ({','.join(cols)}) values ({','.join('?' * len(cols))})",
                            [tuple(r.get(c) for c in cols) for r in tables.get(name, [])])
            con.commit()
        finally:
            con.close()


def write_requests(path: Path, requests: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REQUEST_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in requests:
            w.writerow({k: r.get(k, "") for k in REQUEST_COLUMNS})


class Builder:
    """Deterministic ids: <kind>_<base + n>."""

    def __init__(self, base: int):
        self.base = base
        self.n: dict[str, int] = {}
        self.tables: dict[str, list[dict]] = {k: [] for k in DDL}
        self.requests: list[dict] = []
        self.briefs: dict[str, str] = {}

    def _id(self, kind: str) -> str:
        self.n[kind] = self.n.get(kind, 0) + 1
        return f"{kind}_{self.base + self.n[kind]}"

    def ad(self, campaign: str, brand: str, copy: str | None, cta: str | None, source: str = "campaign",
           media_path: str = "") -> str:
        aid = self._id("ad")
        self.tables["ads"].append({"ad_id": aid, "campaign_id": campaign, "ad_copy": copy, "cta": cta,
                                   "media_path": media_path, "ad_source": source, "brand": brand})
        return aid

    def scope(self, case_id: str | None, region: str, eligible: int | None, cap: float | None, *, country="US",
              audience="adults 25-44", platform="Meta", channel="Instagram Feed", device="mobile", os="iOS",
              language="en-US", age_band="25-44") -> str:
        sid = self._id("scope")
        self.tables["case_scopes"].append({
            "scope_id": sid, "case_id": case_id, "country": country, "region": region, "audience": audience,
            "platform": platform, "channel": channel, "device": device, "os": os, "language": language,
            "age_band": age_band, "eligible": eligible, "max_spend_usd": cap})
        return sid

    def delivery(self, scope: str, ad: str, date: str, spend: float, video: bool = False) -> str:
        did = self._id("delivery")
        imp = int(spend * 400)
        clicks = int(spend * 11)
        self.tables["delivery_report"].append({
            "delivery_id": did, "scope_id": scope, "delivery_date": date, "impressions": imp, "clicks": clicks,
            "interactions": int(clicks * 1.25), "video_starts": int(imp * 0.22) if video else None,
            "spend_usd": spend, "ad_id": ad})
        return did

    def outcome(self, delivery: str, event: str, count: int | None, reported_on: str, *, stage: str = "outcome",
                settles_on: str | None = None, definition: str | None = None) -> str:
        rid = self._id("outcome-report")
        self.tables["outcome_reports"].append({
            "report_id": rid, "delivery_id": delivery, "event": event, "stage": stage, "count": count,
            "reported_on": reported_on, "settles_on": settles_on, "measurement_definition": definition})
        return rid

    def secondary(self, delivery: str, metric: str, num: int | None, den: int, reported_on: str, *,
                  window_days: int = 7, settles_on: str | None = None) -> str:
        rid = self._id("secondary-report")
        self.tables["secondary_reports"].append({
            "report_id": rid, "delivery_id": delivery, "metric": metric, "numerator": num, "denominator": den,
            "window_days": window_days, "reported_on": reported_on, "settles_on": settles_on})
        return rid

    def limit(self, scope: str, ad: str, max_spend: float | None, effective_on: str, reported_on: str, reason: str,
              remaining_capacity: int | None = None) -> str:
        lid = self._id("ad-limit")
        self.tables["ad_limits"].append({
            "limit_id": lid, "scope_id": scope, "ad_id": ad, "max_spend_usd": max_spend,
            "remaining_capacity": remaining_capacity, "effective_on": effective_on, "reported_on": reported_on,
            "reason": reason})
        return lid

    def comparison(self, arms: dict[str, list[str]], changed: str, held_fixed: str, reported_on: str,
                   assignment: str = "Randomized at the user level with equal spend per arm.") -> str:
        cid = self._id("ab-test")
        for arm, dels in arms.items():
            for d in dels:
                self.tables["ab_tests"].append({
                    "comparison_id": cid, "arm_id": arm, "delivery_id": d, "assignment_method": assignment,
                    "changed_element": changed, "held_fixed": held_fixed, "reported_on": reported_on})
        return cid

    def segment(self, delivery: str, start_ms: int, end_ms: int, at_start: int, at_end: int, cta: int | None,
                reported_on: str) -> str:
        sid = self._id("video-segment")
        self.tables["video_segment_metrics"].append({
            "segment_report_id": sid, "delivery_id": delivery, "segment_start_ms": start_ms,
            "segment_end_ms": end_ms, "playbacks_at_start": at_start, "playbacks_at_end": at_end,
            "cta_clicks": cta, "reported_on": reported_on})
        return sid

    def request(self, **kw) -> dict:
        r = {k: "" for k in REQUEST_COLUMNS}
        r.update({k: ("" if v is None else str(v)) for k, v in kw.items()})
        self.requests.append(r)
        return r

    def brief(self, slug: str, text: str) -> None:
        self.briefs[slug] = text

    def write(self, root: Path, expected: dict | None = None) -> None:
        write_tables(root, self.tables)
        write_requests(root / "requests.csv", self.requests)
        briefs = root / "campaign_briefs"
        briefs.mkdir(parents=True, exist_ok=True)
        for slug, text in self.briefs.items():
            (briefs / f"{slug}.md").write_text(text.strip() + "\n", encoding="utf-8", newline="\n")
        (root / "media").mkdir(exist_ok=True)
        (root / "media" / ".keep").write_text("", encoding="utf-8")
        if expected is not None:
            (root / "expected.json").write_text(json.dumps(expected, indent=1, ensure_ascii=False) + "\n",
                                                encoding="utf-8", newline="\n")
