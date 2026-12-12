"""Evidence gateway (Track A): read-only dataset access, the `as_of` cutoff and snapshot resolution.

`Dataset(root)` loads the 8 SQLite files (URI `mode=ro`), the campaign briefs and the request CSVs once.
`Dataset.sandbox(request)` builds the immutable, visible-only `Sandbox` of one case
(final_architecture.md section 4.1). Nothing here writes to `dataset/`.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
import threading
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from orchestrate.contracts.sandbox import (
    ABArmRow,
    Ad,
    Brief,
    Delivery,
    LimitRow,
    MediaRef,
    OutcomeRow,
    RequestRow,
    Sandbox,
    Scope,
    SecondaryRow,
    SegmentRow,
)

__all__ = ["Dataset", "split_sentences", "canonical_digest"]

_DBS = ("ab_tests", "ad_limits", "ads", "case_scopes", "delivery_report", "outcome_reports",
        "secondary_reports", "video_segment_metrics")
_VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm"}


# --------------------------------------------------------------------------- sentences

_ABBREV = {"e.g", "i.e", "etc", "vs", "approx", "no", "dr", "mr", "mrs", "ms", "st", "inc", "ltd", "co",
           "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "fig", "cf"}
_CLOSERS = "\"')]”’"


def split_sentences(question: str) -> list[str]:
    """Split a request question into sentences (units Q1..Qn). Deterministic.

    A boundary is `.`, `?` or `!`, optionally followed by closing quotes or brackets, then whitespace.
    No boundary after a listed abbreviation (`e.g.`, `vs.`, `Jan.`) or a dotted initialism (`U.S.`).
    Decimals (`$9.20`) and ISO dates never contain whitespace after the dot, so they never split.
    """
    text = " ".join((question or "").split())
    out: list[str] = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in ".?!":
            j = i + 1
            while j < n and text[j] in _CLOSERS:
                j += 1
            if j < n and text[j] == " " and not (ch == "." and _is_abbrev(text, start, i)):
                piece = text[start:j].strip()
                if piece:
                    out.append(piece)
                start = j + 1
                i = j + 1
                continue
            i = j
            continue
        i += 1
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def _is_abbrev(text: str, start: int, dot: int) -> bool:
    k = dot
    while k > start and not text[k - 1].isspace():
        k -= 1
    token = text[k:dot].lstrip("(\"'“‘")
    if token.lower() in _ABBREV:
        return True
    return bool(re.fullmatch(r"(?:[A-Za-z]\.)+[A-Za-z]", token))  # U.S / e.g / a.m


# --------------------------------------------------------------------------- helpers

def _dec(x: Any) -> Decimal | None:
    if x is None or x == "":
        return None
    if isinstance(x, float):
        return Decimal(repr(x))
    return Decimal(str(x).strip())


def _date(x: Any) -> date | None:
    if x is None or str(x).strip() == "":
        return None
    return date.fromisoformat(str(x).strip()[:10])


def _media(path_field: str | None) -> list[MediaRef]:
    paths = [p.strip() for p in (path_field or "").replace("\r", "\n").split("\n") if p.strip()]
    refs = []
    for i, p in enumerate(paths):
        kind = "video" if Path(p).suffix.lower() in _VIDEO_EXT else "image"
        refs.append(MediaRef(path=p, panel=i, kind=kind))
    return refs


def canonical_digest(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# A count whose own measurement definition says it is an operational export (a dashboard refresh or a
# rolling raw tally that still includes duplicates or unchecked events) is not a settled report of the
# success event. It never displaces a settled row of the same series, whatever its date.
_OPERATIONAL_RE = re.compile(r"\b(?:operational|dashboard)\b[^.]*\bexport\b|\bat refresh time\b", re.I)


def is_operational_export(definition: str | None) -> bool:
    return bool(definition) and bool(_OPERATIONAL_RE.search(definition))


def _snapshot_roles(rows: list[dict], key_fields: tuple[str, ...], value_fields: tuple[str, ...],
                    authority_field: str | None = None) -> dict[str, str]:
    """Role per report_id: latest `reported_on` per key is current; earlier is superseded; several rows
    on the latest date with different values are all contested. Never ordered by report_id.
    With `authority_field`, operational-export rows rank below settled rows: when a key has a settled
    row, its operational rows are superseded and the latest settled row is current."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in key_fields)].append(r)
    roles: dict[str, str] = {}
    for grp in groups.values():
        if authority_field:
            settled = [r for r in grp if not is_operational_export(r.get(authority_field))]
            if settled and len(settled) < len(grp):
                for r in grp:
                    if r not in settled:
                        roles[r["report_id"]] = "superseded"
                grp = settled
        last = max(r["reported_on"] for r in grp)
        latest = [r for r in grp if r["reported_on"] == last]
        distinct = {tuple(r[v] for v in value_fields) for r in latest}
        for r in grp:
            if r["reported_on"] != last:
                roles[r["report_id"]] = "superseded"
            elif len(distinct) > 1:
                roles[r["report_id"]] = "contested"
            else:
                roles[r["report_id"]] = "current"
    return roles


def limit_classes(rows: list[dict], as_of: date) -> dict[str, str]:
    """Class per limit_id for rows already filtered to `reported_on <= as_of`."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["scope_id"], r["ad_id"])].append(r)
    out: dict[str, str] = {}
    for grp in groups.values():
        effective = [r for r in grp if r["effective_on"] <= as_of]
        winner = max(effective, key=lambda r: (r["effective_on"], r["reported_on"]), default=None)
        for r in grp:
            if r["effective_on"] > as_of:
                out[r["limit_id"]] = "announced_not_effective"
            elif winner is not None and r["limit_id"] == winner["limit_id"]:
                out[r["limit_id"]] = "in_force"
            else:
                out[r["limit_id"]] = "superseded"
    return out


# --------------------------------------------------------------------------- dataset

class Dataset:
    """Loads every table once (read-only). Reads after construction are thread-safe (no mutation)."""

    def __init__(self, root: Path | str):
        root = Path(root)
        if not (root / "ads.sqlite").is_file() and (root / "dataset" / "ads.sqlite").is_file():
            root = root / "dataset"
        self.root = root
        self._lock = threading.Lock()
        t = {name: self._load(name) for name in _DBS}
        self.scopes = {r["scope_id"]: r for r in t["case_scopes"]}
        self.ads = {r["ad_id"]: r for r in t["ads"]}
        self.deliveries = {r["delivery_id"]: r for r in t["delivery_report"]}
        for r in t["delivery_report"]:
            r["delivery_date"] = _date(r["delivery_date"])
        for name in ("outcome_reports", "secondary_reports", "ab_tests", "video_segment_metrics", "ad_limits"):
            for r in t[name]:
                for k in ("reported_on", "settles_on", "effective_on"):
                    if k in r:
                        r[k] = _date(r[k])
        self.scopes_by_case: dict[str, list[dict]] = defaultdict(list)
        for r in t["case_scopes"]:
            if r["case_id"] is not None:
                self.scopes_by_case[r["case_id"]].append(r)
        self.del_by_scope: dict[str, list[dict]] = defaultdict(list)
        self.del_by_ad: dict[str, list[dict]] = defaultdict(list)
        for r in t["delivery_report"]:
            self.del_by_scope[r["scope_id"]].append(r)
            self.del_by_ad[r["ad_id"]].append(r)
        self.peer_ads_by_campaign: dict[str, list[dict]] = defaultdict(list)
        for r in t["ads"]:
            if r["ad_source"] == "peer":
                self.peer_ads_by_campaign[r["campaign_id"]].append(r)
        self.out_by_del = self._group(t["outcome_reports"], "delivery_id")
        self.sec_by_del = self._group(t["secondary_reports"], "delivery_id")
        self.ab_by_del = self._group(t["ab_tests"], "delivery_id")
        self.seg_by_del = self._group(t["video_segment_metrics"], "delivery_id")
        self.lim_by_scope = self._group(t["ad_limits"], "scope_id")
        self.briefs = self._load_briefs()

    # ---- loading
    def _load(self, name: str) -> list[dict]:
        path = (self.root / f"{name}.sqlite").resolve().as_posix()
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        try:
            con.row_factory = sqlite3.Row
            table = con.execute("select name from sqlite_master where type='table'").fetchone()[0]
            return [dict(r) for r in con.execute(f'select * from "{table}"')]
        finally:
            con.close()

    @staticmethod
    def _group(rows: Iterable[dict], key: str) -> dict[str, list[dict]]:
        g: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            g[r[key]].append(r)
        return g

    def _load_briefs(self) -> dict[str, Brief]:
        out: dict[str, Brief] = {}
        for f in sorted((self.root / "campaign_briefs").glob("*.md")):
            text = f.read_text(encoding="utf-8").replace("\r\n", "\n")
            m = re.search(r"Campaign ID\*\*\s*`?(campaign_\d+)`?", text)
            if not m:
                continue
            title = text.splitlines()[0].lstrip("# ").strip() if text else ""
            brand = re.split(r"\s+[·|:\-–—]\s+", title, maxsplit=1)[0].strip() if title else f.stem
            out[m.group(1)] = Brief(
                campaign_id=m.group(1), brand=brand, path=f.relative_to(self.root).as_posix(), text=text,
                total_budget_usd=self._money_field(text, "Total budget"),
                testing_allowance_usd=self._money_field(text, "Testing allowance"))
        return out

    @staticmethod
    def _money_field(text: str, label: str) -> Decimal | None:
        m = re.search(rf"\*\*{re.escape(label)}\*\*([^\n]*)", text)
        if not m:
            return None
        n = re.search(r"(?:USD|\$)\s*([\d,]+(?:\.\d+)?)", m.group(1))
        return Decimal(n.group(1).replace(",", "")) if n else None

    # ---- requests
    def requests(self, csv_path: Path | str) -> list[RequestRow]:
        rows = []
        with open(csv_path, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                r = {k: (v.strip() if isinstance(v, str) and k != "question" else v) for k, v in r.items()}
                rows.append(RequestRow(
                    case_id=r["case_id"], campaign_id=r["campaign_id"], question=r["question"],
                    as_of=_date(r["as_of"]), decision_deadline=_date(r.get("decision_deadline")),
                    budget_usd=_dec(r["budget_usd"]), objective=r["objective"], success_event=r["success_event"],
                    outcome_value_usd=_dec(r.get("outcome_value_usd")),
                    incentive_cost_usd=_dec(r.get("incentive_cost_usd")),
                    secondary_metric=r["secondary_metric"], secondary_operator=r["secondary_operator"],
                    secondary_limit_pct=_dec(r["secondary_limit_pct"]),
                    sentences=split_sentences(r["question"])))
        return rows

    def brief(self, campaign_id: str) -> Brief:
        b = self.briefs.get(campaign_id)
        if b is None:
            return Brief(campaign_id=campaign_id, brand="", path="", text="", total_budget_usd=None,
                         testing_allowance_usd=None)
        return b

    # ---- sandbox
    def sandbox(self, request: RequestRow) -> Sandbox:
        as_of = request.as_of
        withheld = 0
        client_scopes = sorted(self.scopes_by_case.get(request.case_id, []), key=lambda s: s["scope_id"])
        client_scope_ids = {s["scope_id"] for s in client_scopes}

        deliveries: list[dict] = []
        for sid in sorted(client_scope_ids):
            for d in self.del_by_scope.get(sid, []):
                if d["delivery_date"] <= as_of:
                    deliveries.append(d)
                else:
                    withheld += 1
        client_ad_ids = {d["ad_id"] for d in deliveries}
        peer_ads = [a for a in self.peer_ads_by_campaign.get(request.campaign_id, [])]
        peer_scope_ids: set[str] = set()
        for a in peer_ads:
            for d in self.del_by_ad.get(a["ad_id"], []):
                s = self.scopes.get(d["scope_id"])
                if s is None or s["case_id"] is not None:
                    continue
                if d["delivery_date"] <= as_of:
                    deliveries.append(d)
                    peer_scope_ids.add(d["scope_id"])
                else:
                    withheld += 1
        deliveries.sort(key=lambda d: (d["delivery_date"], d["delivery_id"]))
        del_ids = {d["delivery_id"] for d in deliveries}
        peer_ad_ids = {a["ad_id"] for a in peer_ads}

        def visible(rows_by_del: dict[str, list[dict]]) -> list[dict]:
            nonlocal withheld
            out = []
            for did in sorted(del_ids):
                for r in rows_by_del.get(did, []):
                    if r["reported_on"] <= as_of:
                        out.append(r)
                    else:
                        withheld += 1
            return out

        outs = visible(self.out_by_del)
        secs = visible(self.sec_by_del)
        abs_ = visible(self.ab_by_del)
        segs = visible(self.seg_by_del)
        out_roles = _snapshot_roles(outs, ("delivery_id", "event"), ("count", "settles_on", "stage", "measurement_definition"),
                                   authority_field="measurement_definition")
        sec_roles = _snapshot_roles(secs, ("delivery_id", "metric"), ("numerator", "denominator", "window_days", "settles_on"))

        lims = []
        for sid in sorted(client_scope_ids):
            for r in self.lim_by_scope.get(sid, []):
                if r["reported_on"] <= as_of:
                    lims.append(r)
                else:
                    withheld += 1
        classes = limit_classes(lims, as_of)

        scope_recs = [self._scope(s) for s in client_scopes]
        scope_recs += [self._scope(self.scopes[sid]) for sid in sorted(peer_scope_ids)]
        ad_recs = [self._ad(self.ads[aid]) for aid in sorted(client_ad_ids - peer_ad_ids)]
        ad_recs += [self._ad(self.ads[aid]) for aid in sorted(peer_ad_ids)]
        del_recs = [Delivery(delivery_id=d["delivery_id"], scope_id=d["scope_id"], ad_id=d["ad_id"],
                             delivery_date=d["delivery_date"], impressions=d["impressions"], clicks=d["clicks"],
                             interactions=d["interactions"] if d["interactions"] is not None else 0,
                             video_starts=d["video_starts"], spend_usd=_dec(d["spend_usd"]),
                             is_peer=d["scope_id"] not in client_scope_ids) for d in deliveries]
        out_recs = [OutcomeRow(report_id=r["report_id"], delivery_id=r["delivery_id"], event=r["event"],
                               stage=r["stage"], count=r["count"], reported_on=r["reported_on"],
                               settles_on=r["settles_on"], measurement_definition=r["measurement_definition"],
                               snapshot=out_roles[r["report_id"]])
                    for r in sorted(outs, key=lambda r: (r["delivery_id"], r["event"], r["reported_on"], r["report_id"]))]
        sec_recs = [SecondaryRow(report_id=r["report_id"], delivery_id=r["delivery_id"], metric=r["metric"],
                                 numerator=r["numerator"], denominator=r["denominator"], window_days=r["window_days"],
                                 reported_on=r["reported_on"], settles_on=r["settles_on"],
                                 snapshot=sec_roles[r["report_id"]])
                    for r in sorted(secs, key=lambda r: (r["delivery_id"], r["metric"], r["reported_on"], r["report_id"]))]
        lim_recs = [LimitRow(limit_id=r["limit_id"], scope_id=r["scope_id"], ad_id=r["ad_id"],
                             max_spend_usd=_dec(r["max_spend_usd"]), remaining_capacity=r["remaining_capacity"],
                             effective_on=r["effective_on"], reported_on=r["reported_on"], reason=r["reason"],
                             limit_class=classes[r["limit_id"]])
                    for r in sorted(lims, key=lambda r: (r["scope_id"], r["ad_id"], r["effective_on"], r["reported_on"], r["limit_id"]))]
        ab_recs = [ABArmRow(comparison_id=r["comparison_id"], arm_id=r["arm_id"], delivery_id=r["delivery_id"],
                            assignment_method=r["assignment_method"], changed_element=r["changed_element"],
                            held_fixed=r["held_fixed"], reported_on=r["reported_on"])
                   for r in sorted(abs_, key=lambda r: (r["comparison_id"], r["arm_id"], r["delivery_id"]))]
        seg_recs = [SegmentRow(segment_report_id=r["segment_report_id"], delivery_id=r["delivery_id"],
                               start_ms=r["segment_start_ms"], end_ms=r["segment_end_ms"],
                               playbacks_at_start=r["playbacks_at_start"], playbacks_at_end=r["playbacks_at_end"],
                               cta_clicks=r["cta_clicks"] if r["cta_clicks"] is not None else 0,
                               reported_on=r["reported_on"])
                    for r in sorted(segs, key=lambda r: (r["delivery_id"], r["segment_start_ms"], r["segment_report_id"]))]

        body = dict(request=request, brief=self.brief(request.campaign_id), scopes=scope_recs, ads=ad_recs,
                    deliveries=del_recs, outcomes=out_recs, secondaries=sec_recs, limits=lim_recs,
                    ab_rows=ab_recs, segments=seg_recs)
        payload = {k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else [x.model_dump(mode="json") for x in v])
                   for k, v in body.items()}
        return Sandbox(**body, digest=canonical_digest(payload), withheld_rows=withheld)

    @staticmethod
    def _scope(s: dict) -> Scope:
        peer = s["case_id"] is None
        return Scope(scope_id=s["scope_id"], case_id=s["case_id"], country=s["country"], region=s["region"],
                     audience=s["audience"], platform=s["platform"], channel=s["channel"], device=s["device"],
                     os=s["os"], language=s["language"], age_band=s["age_band"],
                     eligible=None if peer else bool(s["eligible"]),
                     max_spend_usd=_dec(s["max_spend_usd"]), is_peer=peer)

    @staticmethod
    def _ad(a: dict) -> Ad:
        return Ad(ad_id=a["ad_id"], campaign_id=a["campaign_id"], ad_copy=a["ad_copy"], cta=a["cta"],
                  media=_media(a["media_path"]), ad_source=a["ad_source"], brand=a["brand"],
                  is_peer=a["ad_source"] == "peer")
