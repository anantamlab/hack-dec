"""Supplementary final verification layer (Phase 5.7, finding HIGH-2 / MEDIUM-2).

It runs beside the frozen harness (v1 / v2 / v2.1) and never changes the harness verdict.
It recomputes values straight from the dataset SQLite files (own loader; it imports nothing from
`orchestrate.calc`, `orchestrate.verify` or the harness) and emits, per case, a list of claims:

    {"claim": "...", "status": "verified" | "incorrect" | "unverified", "reason": "...", "steps": [...]}

`steps` names the trace lines (1-based line numbers of `traces/<case>.jsonl`) and the tool that
retrieved the evidence the claim depends on. `incorrect` is only used when a check is objective:
the reported value is not reachable from the visible records, a field is missing, or a date is
impossible. Prose (conclusion wording, creative quality) is `unverified`.

CLI (separate command; the harness CLI is unchanged):
    python -m evaluation.supplementary --requests ../dataset/marketing_requests.csv \
        --output-csv ../dataset/output.csv --run-dir ../runs/<id> --report supp.md [--json supp.json]
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import Any

VERIFIED, INCORRECT, UNVERIFIED = "verified", "incorrect", "unverified"
CENT = Fraction(1, 100)
TOL = Fraction(11, 1000)  # display rounding to 2 decimals plus LOW-1 rounded intermediates
ID_RE = re.compile(r"\b(?:case|campaign|scope|ad|delivery|outcome-report|secondary-report|ad-limit|"
                   r"ab-test|video-segment|arm)_\d+\b")
TS_RE = re.compile(r"^\s*\d{1,2}:\d{2}(?:[.,]\d+)?\s*(?:[-–—]|to)?\s*(?:\d{1,2}:\d{2}(?:[.,]\d+)?)?\s*$")
MAX_SET = 20000
SEG_RE = re.compile(r"\s+(?:/|\u2014|\u2013|-)\s+|\s*[|;]\s+|\n")
LABEL_QUOTED_RE = re.compile(r"\b(?:copy|caption)(?:\s+line)?(?:\s+as\s+served)?\s*:\s*['\"\u2018\u201c]([^'\"\u2019\u201d]{8,})"
                             r"['\"\u2019\u201d]", re.I)
COPY_LABEL_RE = re.compile(r"^(?:(?:exact|control|current|original|ad|body|served)\s+)*(?:copy|caption)(?:\s+line)?"
                           r"(?:\s+as\s+served)?\s*:\s*(.+)$", re.I | re.S)
QUOTED_WHOLE_RE = re.compile(r"^['\"\u2018\u201c]([^'\"\u2018\u2019\u201c\u201d]+)['\"\u2019\u201d]$")


def _frac(x: Any) -> Fraction | None:
    if isinstance(x, bool) or x is None:
        return None
    try:
        return Fraction(str(x))
    except (ValueError, ZeroDivisionError):
        return None


def _loads(text: Any) -> Any:
    try:
        return json.loads(text) if text not in (None, "") else []
    except (TypeError, ValueError):
        return None


def _norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[^\w%$']+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------------------------------
# dataset (own loader)
# ------------------------------------------------------------------------------------------

class Data:
    def __init__(self, root: Path) -> None:
        root = Path(root)

        def rows(db: str, table: str) -> list[dict]:
            con = sqlite3.connect(f"file:{(root / db).as_posix()}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            try:
                return [dict(r) for r in con.execute(f"SELECT * FROM {table}")]
            finally:
                con.close()

        self.ads = {r["ad_id"]: r for r in rows("ads.sqlite", "ads")}
        self.deliveries = {r["delivery_id"]: r for r in rows("delivery_report.sqlite", "delivery_report")}
        self.scopes = {r["scope_id"]: r for r in rows("case_scopes.sqlite", "case_scopes")}
        self.outcomes: dict[str, list[dict]] = defaultdict(list)
        for r in rows("outcome_reports.sqlite", "outcome_reports"):
            self.outcomes[r["delivery_id"]].append(r)
        self.secondaries: dict[str, list[dict]] = defaultdict(list)
        for r in rows("secondary_reports.sqlite", "secondary_reports"):
            self.secondaries[r["delivery_id"]].append(r)
        self.ab: dict[str, list[dict]] = defaultdict(list)
        for r in rows("ab_tests.sqlite", "ab_tests"):
            self.ab[r["comparison_id"]].append(r)
        self.by_cell: dict[tuple[str, str], list[str]] = defaultdict(list)
        for d in self.deliveries.values():
            self.by_cell[(d["scope_id"], d["ad_id"])].append(d["delivery_id"])

    def outcome_options(self, delivery_id: str, event: str, as_of: str) -> set[int]:
        return {r["count"] for r in self.outcomes.get(delivery_id, [])
                if r["event"] == event and r["reported_on"] <= as_of and r["count"] is not None}

    def secondary_options(self, delivery_id: str, metric: str, as_of: str) -> set[tuple[int, int]]:
        return {(r["numerator"], r["denominator"]) for r in self.secondaries.get(delivery_id, [])
                if r["metric"] == metric and r["reported_on"] <= as_of and r["numerator"] is not None}

    def cell_deliveries(self, scope_id: str, ad_id: str, as_of: str) -> list[str]:
        return [d for d in self.by_cell.get((scope_id, ad_id), []) if self.deliveries[d]["delivery_date"] <= as_of]


def _sums(options: list[set], optional: bool) -> set | None:
    """All totals reachable by picking one visible snapshot per delivery (or skipping it when
    `optional`). Values are ints or (num, den) pairs. None when the set grows too large."""
    acc: set = {0} if not options or not isinstance(next(iter(options[0]), 0), tuple) else {(0, 0)}
    zero = next(iter(acc))
    for opts in options:
        choices = set(opts) | ({zero} if optional else set())
        if not choices:
            return set() if not optional else acc
        if isinstance(zero, tuple):
            acc = {(a[0] + c[0], a[1] + c[1]) for a in acc for c in choices}
        else:
            acc = {a + c for a in acc for c in choices}
        if len(acc) > MAX_SET:
            return None
    return acc


# ------------------------------------------------------------------------------------------
# trace
# ------------------------------------------------------------------------------------------

class Trace:
    """Retrieval lines of one case trace: the user case packet and every non-submit tool result."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.present = bool(path and Path(path).is_file())
        self.lines: list[tuple[int, str, str]] = []  # (line_no, label, text)
        self.drafts = 0
        if not self.present:
            return
        for i, raw in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            kind = d.get("kind")
            if kind == "message" and d.get("role") == "user":
                self.lines.append((i, "case packet (user message)", json.dumps(d.get("content"), ensure_ascii=False)))
            elif kind == "tool" and d.get("name") != "submit_plan":
                self.lines.append((i, f"tool {d.get('name')}", json.dumps(d.get("result"), ensure_ascii=False)))
            elif kind == "tool":
                self.drafts += 1
        self.ids: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for n, label, text in self.lines:
            for m in set(ID_RE.findall(text)):
                self.ids[m].append((n, label))

    def steps(self, source_id: str, limit: int = 3) -> list[str]:
        if not self.present:
            return []
        return [f"trace line {n}: {label}" for n, label in self.ids.get(source_id, [])[:limit]]

    def text_steps(self, needle: str, limit: int = 2) -> list[str]:
        nn = _norm(needle)
        return [f"trace line {n}: {label}" for n, label, t in self.lines if nn and nn in _norm(t)][:limit]


# ------------------------------------------------------------------------------------------
# checks
# ------------------------------------------------------------------------------------------

class Case:
    def __init__(self, data: Data, request: dict, row: dict, trace: Trace | None) -> None:
        self.d, self.req, self.row, self.trace = data, request, row, trace
        self.as_of = request["as_of"]
        self.event = request.get("success_event") or ""
        self.metric = request.get("secondary_metric") or ""
        self.op = request.get("secondary_operator") or "<="
        self.limit = _frac(request.get("secondary_limit_pct"))
        self.claims: list[dict] = []
        self.parsed = {k: _loads(row.get(k)) for k in ("allocations_json", "decision_metrics_json",
                                                      "creative_recommendations_json", "comparisons_json",
                                                      "evidence_refs_json")}

    def add(self, claim: str, status: str, reason: str, steps: list[str] | None = None) -> None:
        self.claims.append({"claim": claim, "status": status, "reason": reason, "steps": steps or []})

    def steps_for(self, ids) -> list[str]:
        out: list[str] = []
        if self.trace is None:
            return out
        for i in ids:
            out += self.trace.steps(i, 1)
        return out

    # ---- trace and retrieval ----
    def check_trace(self) -> None:
        t = self.trace
        if t is None:
            self.add("trace", UNVERIFIED, "no run directory given; retrieval not checked")
            return
        if not t.present:
            self.add("trace", INCORRECT, f"no trace file for {self.req['case_id']}")
            return
        if not t.lines or not t.ids:
            self.add("trace", INCORRECT, "trace holds no retrieval step (no case packet and no tool result with a record id)")
            return
        self.add("trace", VERIFIED, f"{len(t.lines)} retrieval steps, {len(t.ids)} distinct record ids, "
                 f"{t.drafts} submit_plan drafts", [f"trace line {t.lines[0][0]}: {t.lines[0][1]}"])
        refs = self.parsed.get("evidence_refs_json") or []
        cited = []
        for r in refs if isinstance(refs, list) else []:
            sid = r.get("source_id") if isinstance(r, dict) else None
            if isinstance(sid, str) and sid not in cited:
                cited.append(sid)
        for sid in cited:
            st = t.steps(sid)
            if st:
                self.add(f"evidence {sid} retrieved", VERIFIED, f"{sid} is in the retrieved evidence before submission", st)
            elif ID_RE.fullmatch(sid):
                self.add(f"evidence {sid} retrieved", INCORRECT,
                         f"{sid} is cited in evidence_refs_json but no retrieval step of the trace returned it")
            else:
                self.add(f"evidence {sid} retrieved", UNVERIFIED, f"{sid!r} is not a record id")

    # ---- decision metrics ----
    def _pair_claims(self, label: str, sec: dict, opts: list[set], optional: bool, steps: list[str]) -> None:
        num, den = sec.get("numerator"), sec.get("denominator")
        if not isinstance(num, int) or not isinstance(den, int) or isinstance(num, bool):
            return
        reach = _sums(opts, optional)
        if reach is None:
            self.add(f"{label} secondary {num}/{den}", UNVERIFIED, "too many snapshot combinations to enumerate", steps)
        elif not any(opts):
            self.add(f"{label} secondary {num}/{den}", UNVERIFIED, f"no visible {self.metric} report", steps)
        elif (num, den) in reach:
            self.add(f"{label} secondary {num}/{den}", VERIFIED,
                     f"{num}/{den} {self.metric} equals the visible secondary reports of these deliveries", steps)
        else:
            near = sorted(reach - {(0, 0)}, key=lambda p: abs(p[1] - den) + abs(p[0] - num))[:3]
            self.add(f"{label} secondary {num}/{den}", INCORRECT,
                     f"{num}/{den} is not reachable from the visible {self.metric} reports; nearest {near}", steps)
        val = _frac(sec.get("value"))
        if den and val is not None:
            exact = Fraction(100 * num, den)
            ok = abs(val - exact) <= TOL
            self.add(f"{label} secondary value {sec.get('value')}", VERIFIED if ok else INCORRECT,
                     f"100*{num}/{den} = {float(exact):.4f}" + ("" if ok else f", reported {sec.get('value')}"), steps)
            if self.limit is not None and isinstance(sec.get("meets_limit"), bool):
                lhs, rhs = 100 * num, self.limit * den
                meets = lhs <= rhs if self.op == "<=" else lhs >= rhs
                self.add(f"{label} meets_limit", VERIFIED if meets == sec["meets_limit"] else INCORRECT,
                         f"{num}/{den} {self.op} {self.limit}% is {meets}; reported {sec['meets_limit']}", steps)

    def _count_claim(self, label: str, value: Any, opts: list[set], optional: bool, steps: list[str]) -> None:
        if not isinstance(value, int) or isinstance(value, bool):
            return
        reach = _sums(opts, optional)
        if reach is None:
            self.add(f"{label} outcomes {value}", UNVERIFIED, "too many snapshot combinations", steps)
        elif not any(opts):
            self.add(f"{label} outcomes {value}", UNVERIFIED, f"no visible settled {self.event} count", steps)
        elif value in reach:
            self.add(f"{label} outcomes {value}", VERIFIED, f"{value} {self.event} equals the visible outcome reports", steps)
        else:
            self.add(f"{label} outcomes {value}", INCORRECT,
                     f"{value} is not reachable from the visible {self.event} counts {sorted(reach)[:6]}", steps)

    def _spend_claim(self, label: str, value: Any, dels: list[str], optional: bool) -> None:
        v = _frac(value)
        if v is None:
            return
        cents = [round(Fraction(str(self.d.deliveries[x]["spend_usd"])) * 100) for x in dels]
        reach = _sums([{c} for c in cents], optional)
        if reach is None:
            self.add(f"{label} spend {value}", UNVERIFIED, "too many delivery subsets")
            return
        ok = any(abs(Fraction(c, 100) - v) <= CENT for c in reach)
        self.add(f"{label} spend {value}", VERIFIED if ok else INCORRECT,
                 f"delivery_report spend of {', '.join(dels[:6])}{'...' if len(dels) > 6 else ''}"
                 + ("" if ok else f" never sums to {value}"))

    def _primary_claim(self, label: str, m: dict, steps: list[str]) -> None:
        p = m.get("primary") or {}
        val, spend, q = _frac(p.get("value")), _frac(m.get("spend_usd")), m.get("qualifying_outcomes")
        if p.get("name") != "cost_per_outcome" or val is None:
            if p.get("value") is not None:
                self.add(f"{label} primary {p.get('name')}", UNVERIFIED,
                         f"{p.get('name')} needs request value terms; not recomputed here", steps)
            return
        if spend is None or not isinstance(q, int) or q <= 0:
            return
        exact = spend / q
        ok = abs(val - exact) <= TOL
        self.add(f"{label} cost_per_outcome {p.get('value')}", VERIFIED if ok else INCORRECT,
                 f"{m.get('spend_usd')}/{q} = {float(exact):.4f}" + ("" if ok else f", reported {p.get('value')}"), steps)

    def check_metrics(self) -> None:
        ms = self.parsed.get("decision_metrics_json")
        for i, m in enumerate(ms if isinstance(ms, list) else []):
            if not isinstance(m, dict):
                continue
            ad, sc = m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id")
            if not isinstance(ad, str) or not isinstance(sc, str):
                continue
            label = f"metrics[{i}] {ad}@{sc}"
            dels = self.d.cell_deliveries(sc, ad, self.as_of)
            if not dels:
                self.add(label, INCORRECT if (sc, ad) not in self.d.by_cell else UNVERIFIED,
                         f"no delivery of {ad} in {sc} on or before {self.as_of}")
                continue
            steps = self.steps_for(dels[:2])
            self._spend_claim(label, m.get("spend_usd"), dels, True)
            self._count_claim(label, m.get("qualifying_outcomes"),
                              [self.d.outcome_options(x, self.event, self.as_of) for x in dels], True, steps)
            self._primary_claim(label, m, steps)
            self._pair_claims(label, m.get("secondary") or {},
                              [self.d.secondary_options(x, self.metric, self.as_of) for x in dels], True, steps)
            self._forecasts(label, m, dels, steps)

    def _amounts(self) -> set[Fraction]:
        am = {Fraction(str(self.req["budget_usd"]))} if _frac(self.req.get("budget_usd")) else set()
        for a in self.parsed.get("allocations_json") or []:
            if isinstance(a, dict) and _frac(a.get("allocation_usd")) is not None:
                am.add(_frac(a["allocation_usd"]))
        for x in re.findall(r"\$\s?([\d,]+(?:\.\d+)?)", self.req.get("question") or ""):
            am.add(Fraction(x.replace(",", "")))
        return {a for a in am if a > 0}

    def _forecasts(self, label: str, m: dict, dels: list[str], steps: list[str]) -> None:
        fs = m.get("forecasts")
        if not isinstance(fs, list) or not fs:
            return
        spend = sum((Fraction(str(self.d.deliveries[x]["spend_usd"])) for x in dels), Fraction(0))
        counts = [max(o) for o in (self.d.outcome_options(x, self.event, self.as_of) for x in dels) if o]
        q = sum(counts)
        amounts = self._amounts()
        money = amounts | {_frac(m.get("spend_usd")) or Fraction(0)}
        per_unit = [Fraction(x.replace(",", "")) for x in re.findall(r"\$\s?([\d,]+(?:\.\d+)?)", self.req.get("question") or "")]
        per_unit += [v for v in (_frac(self.req.get("outcome_value_usd")),) if v]
        for j, f in enumerate(fs):
            if not isinstance(f, dict) or f.get("status") != "projected":
                continue
            v = _frac(f.get("value"))
            name = f"{label} forecast[{j}] {f.get('name')!r}"
            if v is None or spend <= 0 or q <= 0:
                self.add(name, UNVERIFIED, "no settled historical rate to project from", steps)
                continue
            rate = Fraction(q) / spend
            top = max(amounts | {spend}) if amounts else spend
            cand: set[Fraction] = set()
            for a in amounts:
                x = a * rate
                cand |= {Fraction(math.floor(x)), Fraction(math.ceil(x)), Fraction(round(x * 100), 100)}
            if f.get("unit") == "count":
                bound = math.ceil(top * rate) + 1
                if any(abs(v - c) <= TOL for c in cand):
                    self.add(name, VERIFIED, f"{f.get('value')} = spend amount x historical rate {q}/{float(spend):.2f}", steps)
                elif v > bound or v < 0:
                    self.add(name, INCORRECT, f"{f.get('value')} exceeds {bound}, the count reachable even at the largest "
                             f"amount ${float(top):.2f} and the historical rate {q}/{float(spend):.2f}", steps)
                else:
                    self.add(name, UNVERIFIED, "within the reachable range but the formula is not identified", steps)
            else:
                unit_max = max(per_unit + [Fraction(1)])
                bound = (math.ceil(top * rate) + 1) * unit_max + max(money)
                if abs(v) > bound:
                    self.add(name, INCORRECT, f"|{f.get('value')}| exceeds {float(bound):.2f}, the largest value reachable "
                             f"from the historical rate and the request amounts", steps)
                else:
                    self.add(name, UNVERIFIED, "monetary forecast within the reachable range; formula not identified", steps)

    # ---- comparisons ----
    def check_comparisons(self) -> None:
        cs = self.parsed.get("comparisons_json")
        for i, c in enumerate(cs if isinstance(cs, list) else []):
            if not isinstance(c, dict):
                continue
            if c.get("status") == "analyzed":
                self._analyzed(i, c)
            elif c.get("status") == "proposed":
                self._proposed(i, c)

    def _analyzed(self, i: int, c: dict) -> None:
        cid = c.get("comparison_id")
        rows = self.d.ab.get(cid or "", [])
        lab = f"comparisons[{i}] {cid}"
        if not rows:
            self.add(lab, INCORRECT, f"{cid} is not a recorded comparison")
            return
        steps = self.steps_for([cid])
        arm_dels: dict[str, set[str]] = defaultdict(set)
        for r in rows:
            arm_dels[r["arm_id"]].add(r["delivery_id"])
        results = c.get("arm_results")
        if not isinstance(results, list) or not results:
            self.add(f"{lab} arm results", UNVERIFIED, "no arm_results to recompute", steps)
            return
        recomputed: dict[str, dict] = {}
        for a in results:
            if not isinstance(a, dict):
                continue
            arm = a.get("arm_id")
            al = f"{lab} {arm}"
            if arm not in arm_dels:
                self.add(al, INCORRECT, f"{arm} is not an arm of {cid}", steps)
                continue
            dels = sorted(arm_dels[arm])
            got = a.get("delivery_ids")
            if isinstance(got, list) and set(got) != set(dels):
                self.add(f"{al} deliveries", INCORRECT, f"recorded deliveries of {arm} are {dels}, reported {got}", steps)
            self._spend_claim(al, a.get("spend_usd"), dels, False)
            self._count_claim(al, a.get("qualifying_outcomes"),
                              [self.d.outcome_options(x, self.event, self.as_of) for x in dels], False, steps)
            self._primary_claim(al, a, steps)
            self._pair_claims(al, a.get("secondary") or {},
                              [self.d.secondary_options(x, self.metric, self.as_of) for x in dels], False, steps)
            rec = self._arm_truth(dels)
            if rec:
                recomputed[arm] = rec
        # conclusion direction: which arm is cheaper among arms meeting the limit (cost_per_outcome only)
        names = {(a.get("primary") or {}).get("name") for a in results if isinstance(a, dict)}
        if names != {"cost_per_outcome"} and len(recomputed) >= 2:
            self.add(f"{lab} direction", UNVERIFIED, f"primary {sorted(map(str, names))} needs request value terms; "
                     "arm counts are checked above", steps)
        elif len(recomputed) >= 2 and all(r["cpo"] is not None for r in recomputed.values()):
            legal = {k: r for k, r in recomputed.items() if r["meets"]}
            pool = legal or recomputed
            best = min(pool, key=lambda k: pool[k]["cpo"])
            rep = {a.get("arm_id"): _frac((a.get("primary") or {}).get("value")) for a in results if isinstance(a, dict)}
            rep_meets = {a.get("arm_id"): (a.get("secondary") or {}).get("meets_limit") for a in results if isinstance(a, dict)}
            rep_pool = [k for k in rep if rep[k] is not None and (rep_meets.get(k) is True or not legal)]
            rep_best = min(rep_pool, key=lambda k: rep[k]) if rep_pool else None
            desc = ", ".join("%s: $%.2f, meets=%s" % (k, float(r["cpo"]), r["meets"]) for k, r in recomputed.items())
            if rep_best is None:
                self.add(f"{lab} direction", UNVERIFIED, f"recomputed preferred arm is {best}; reported arm values incomplete", steps)
            elif rep_best == best:
                self.add(f"{lab} direction", VERIFIED, f"reported arm values rank {best} first, as recomputed "
                         f"({desc})", steps)
            else:
                self.add(f"{lab} direction", INCORRECT, f"reported arm values favour {rep_best} but recomputed records favour {best} "
                         f"({desc})", steps)
        if c.get("finding"):
            self.add(f"{lab} finding prose", UNVERIFIED, "the wording of the finding is not checked deterministically", steps)

    def _arm_truth(self, dels: list[str]) -> dict | None:
        """Unambiguous recomputation: only when every delivery has exactly one visible value."""
        outs = [self.d.outcome_options(x, self.event, self.as_of) for x in dels]
        secs = [self.d.secondary_options(x, self.metric, self.as_of) for x in dels]
        if any(len(o) != 1 for o in outs):
            return None
        spend = sum((Fraction(str(self.d.deliveries[x]["spend_usd"])) for x in dels), Fraction(0))
        q = sum(next(iter(o)) for o in outs)
        meets = None
        if self.limit is not None and all(len(s) == 1 for s in secs):
            n = sum(next(iter(s))[0] for s in secs)
            dd = sum(next(iter(s))[1] for s in secs)
            meets = (100 * n <= self.limit * dd) if self.op == "<=" else (100 * n >= self.limit * dd)
        return {"cpo": spend / q if q else None, "meets": bool(meets)}

    def _proposed(self, i: int, c: dict) -> None:
        lab = f"comparisons[{i}] proposed test"
        if "fits_deadline" in c:
            missing = [k for k in ("result_date", "delivery_days") if c.get(k) in (None, "")]
            self.add(f"{lab} timing fields", INCORRECT if missing else VERIFIED,
                     f"fits_deadline is given without {missing}" if missing else
                     f"fits_deadline is backed by result_date {c.get('result_date')} and delivery_days {c.get('delivery_days')}")
        rd = c.get("result_date")
        if rd not in (None, ""):
            try:
                day = _dt.date.fromisoformat(str(rd))
            except ValueError:
                self.add(f"{lab} result_date", INCORRECT, f"result_date {rd!r} is not a calendar date")
                return
            start = _dt.date.fromisoformat(self.as_of)
            dd = c.get("delivery_days")
            need = start + _dt.timedelta(days=dd if isinstance(dd, int) and not isinstance(dd, bool) and dd >= 0 else 0)
            if day < need:
                self.add(f"{lab} result_date", INCORRECT,
                         f"result_date {rd} is before as_of {self.as_of} + delivery_days {dd} = {need.isoformat()}")
            else:
                self.add(f"{lab} result_date", VERIFIED, f"result_date {rd} >= as_of {self.as_of} + delivery_days {dd}")
        dl = c.get("delivery_days")
        if dl is not None and (not isinstance(dl, int) or isinstance(dl, bool) or dl < 1):
            self.add(f"{lab} delivery_days", INCORRECT, f"delivery_days {dl!r} is not a positive whole number")
        self._consistency(i, c)

    def _consistency(self, i: int, c: dict) -> None:
        """MEDIUM-2: objective control/treatment base flags; reported as unverified warnings."""
        arms_text = " ".join(str(a) for a in c.get("arms") or [])
        control_ads = set(re.findall(r"\bad_\d+\b", arms_text))
        recs = [r for r in self.parsed.get("creative_recommendations_json") or [] if isinstance(r, dict)]
        edited = {r.get("ad_variant_id") for r in recs if isinstance(r.get("ad_variant_id"), str)
                  and not str(r.get("proposed_change") or "").strip().lower().startswith("keep")}
        if control_ads and edited and not (edited & control_ads):
            self.add(f"comparisons[{i}] experimental consistency", UNVERIFIED,
                     f"WARNING: the test arms name {sorted(control_ads)} but the creative edit is recorded on "
                     f"{sorted(edited)}; the control and the treatment may start from different ads")

    # ---- requested test ----
    def check_requested_test(self) -> None:
        terms = self._test_terms_visible()
        if not terms:
            return
        cs = self.parsed.get("comparisons_json")
        props = [c for c in cs if isinstance(c, dict) and c.get("status") == "proposed"] if isinstance(cs, list) else []
        if props:
            self.add("requested test present", VERIFIED, f"a proposed comparison answers the test priced in {terms}",
                     self.steps_for([t for t in terms if ID_RE.fullmatch(t)]))
        else:
            self.add("requested test present", INCORRECT,
                     f"the question asks for a test and {terms} prices it, but comparisons_json has no proposed test",
                     self.steps_for([t for t in terms if ID_RE.fullmatch(t)]))

    def _test_terms_visible(self) -> list[str]:
        """Sources that price a test: a per-arm price in the question, or a visible limit row of the
        case whose reason text quotes a per-arm test price. Only when the question names a test."""
        q = self.req.get("question") or ""
        if not re.search(r"\btest\b", q, re.I):
            return []
        out = []
        if re.search(r"\$[\d,.]+\s+per\s+arm|per[- ]arm", q, re.I):
            out.append(self.req["case_id"])
        for lim in self._limits():
            if re.search(r"per[- ]arm", lim["reason"] or "", re.I):
                out.append(lim["limit_id"])
        return out

    def _limits(self) -> list[dict]:
        scopes = [s for s, r in self.d.scopes.items() if r.get("case_id") == self.req["case_id"]]
        out = []
        for lim in self.d.limits:
            if lim["scope_id"] in scopes and lim["reported_on"] <= self.as_of:
                out.append(lim)
        return out

    # ---- creative references ----
    def check_creative(self) -> None:
        recs = self.parsed.get("creative_recommendations_json")
        for i, r in enumerate(recs if isinstance(recs, list) else []):
            if not isinstance(r, dict):
                continue
            ref, ad = r.get("reference"), r.get("ad_variant_id")
            lab = f"creative[{i}] {ad} reference"
            if not isinstance(ref, str) or not ref.strip() or not isinstance(ad, str):
                continue
            if TS_RE.match(ref):
                self.add(lab, UNVERIFIED, f"timestamp {ref!r}: needs media review", self.steps_for([ad]))
                continue
            row = self.d.ads.get(ad)
            if row is None:
                self.add(lab, INCORRECT, f"{ad} is not an ad")
                continue
            copy = _norm(f"{row.get('ad_copy') or ''} {row.get('cta') or ''}")
            segs = [x.strip() for x in SEG_RE.split(ref) if x and x.strip()]
            claimed = [m.group(1) for m in LABEL_QUOTED_RE.finditer(ref)]  # labelled and quoted copy
            if not claimed:
                for sg in segs:  # labelled, unquoted: only the leading sentence is a firm claim
                    m = COPY_LABEL_RE.match(sg)
                    if m:
                        claimed.append(re.split(r"(?<=[.?!])\s+", m.group(1).strip())[0])
            whole = QUOTED_WHOLE_RE.match(ref.strip())
            if whole and self._copy_element(r):
                claimed.append(whole.group(1))
            pieces = [p.strip().strip("'\"‘’“”") for p in claimed if _norm(p)]
            if not pieces and all(_norm(x) in copy for x in segs):
                self.add(lab, VERIFIED, f"{ref[:60]!r} is in the copy or CTA of {ad}", self.steps_for([ad]))
                continue
            if not pieces:
                self.add(lab, UNVERIFIED, f"{ref[:60]!r} is not presented as copy text (image, video or paraphrase); "
                         f"media review needed", self.steps_for([ad]))
                continue
            bad = [p for p in pieces if _norm(p) not in copy]
            if not bad:
                self.add(lab, VERIFIED, f"quoted copy {pieces[0][:60]!r} is in the copy of {ad}", self.steps_for([ad]))
                continue
            steps = [s for p in bad for s in (self.trace.text_steps(p) if self.trace else [])]
            if steps:
                self.add(lab, VERIFIED, f"{bad[0][:60]!r} is not in the copy of {ad} but a retrieval step returned it", steps)
            else:
                self.add(lab, INCORRECT, f"{bad[0][:60]!r} is quoted as copy of {ad} but is not in its copy or CTA "
                         f"and no retrieval step returned it", self.steps_for([ad]))

    @staticmethod
    def _copy_element(r: dict) -> bool:
        return bool(re.search(r"\b(?:copy|caption|body text|cta)\b", str(r.get("element") or ""), re.I))


def _load_limits(data: Data, root: Path) -> None:
    con = sqlite3.connect(f"file:{(Path(root) / 'ad_limits.sqlite').as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        data.limits = [dict(r) for r in con.execute("SELECT * FROM ad_limits")]
    finally:
        con.close()


def load_data(root: Path) -> Data:
    d = Data(root)
    _load_limits(d, root)
    return d


def verify_case(data: Data, request: dict, row: dict | None, trace_path: Path | None = None,
                run_dir_given: bool = False) -> dict:
    """Supplementary claims for one case. `trace_path` None with run_dir_given=False skips trace checks."""
    cid = request["case_id"]
    if row is None:
        return {"case_id": cid, "verdict": "missing", "claims": [], "counts": {}}
    trace = Trace(trace_path) if run_dir_given else None
    c = Case(data, request, row, trace)
    c.check_trace()
    c.check_metrics()
    c.check_comparisons()
    c.check_requested_test()
    c.check_creative()
    counts = Counter(x["status"] for x in c.claims)
    verdict = "fail" if counts[INCORRECT] else ("pass_with_unverified" if counts[UNVERIFIED] else "pass")
    return {"case_id": cid, "verdict": verdict, "claims": c.claims, "counts": dict(counts)}


def verify_rows(dataset: Path, requests_csv: Path, output_csv: Path, run_dir: Path | None = None,
                case_ids: set[str] | None = None, data: Data | None = None) -> list[dict]:
    csv.field_size_limit(10 ** 8)
    data = data or load_data(dataset)
    with open(requests_csv, encoding="utf-8", newline="") as fh:
        reqs = list(csv.DictReader(fh))
    with open(output_csv, encoding="utf-8", newline="") as fh:
        rows = {r["case_id"]: r for r in csv.DictReader(fh)}
    out = []
    for req in reqs:
        if case_ids is not None and req["case_id"] not in case_ids:
            continue
        tp = Path(run_dir) / "traces" / f"{req['case_id']}.jsonl" if run_dir else None
        out.append(verify_case(data, req, rows.get(req["case_id"]), tp, run_dir is not None))
    return out


def report_section(results: list[dict]) -> str:
    tot = Counter()
    verdicts = Counter(r["verdict"] for r in results)
    for r in results:
        tot.update(r["counts"])
    lines = ["## Supplementary verification (separate from the harness verdict)", "",
             "Claims are recomputed from `dataset/` by `evaluation.supplementary`. `incorrect` = objective "
             "mismatch; `unverified` = not checkable deterministically (prose, media, unidentified formula). "
             "The harness verdict above is unchanged.", "",
             f"- cases: {len(results)}; supplementary verdicts: " + ", ".join(f"{k} {v}" for k, v in sorted(verdicts.items())),
             f"- claims: verified {tot[VERIFIED]}, incorrect {tot[INCORRECT]}, unverified {tot[UNVERIFIED]}", "",
             "| case_id | Supplementary verdict | Verified | Incorrect | Unverified | Main reasons |",
             "| --- | --- | ---: | ---: | ---: | --- |"]
    for r in results:
        bad = [x for x in r["claims"] if x["status"] == INCORRECT]
        warn = [x for x in r["claims"] if x["status"] == UNVERIFIED and x["reason"].startswith("WARNING")]
        ok = [x for x in r["claims"] if x["status"] == VERIFIED]
        pick = (bad or warn or ok)[:2]
        why = "; ".join(f"{x['claim']}: {x['reason']}" for x in pick).replace("|", "/").replace("\n", " ")
        c = r["counts"]
        lines.append(f"| {r['case_id']} | {r['verdict']} | {c.get(VERIFIED, 0)} | {c.get(INCORRECT, 0)} | "
                     f"{c.get(UNVERIFIED, 0)} | {why[:400]} |")
    detail = [r for r in results if r["counts"].get(INCORRECT)]
    if detail:
        lines += ["", "### Supplementary incorrect claims", ""]
        for r in detail:
            for x in r["claims"]:
                if x["status"] == INCORRECT:
                    st = f" (steps: {'; '.join(x['steps'])})" if x["steps"] else ""
                    lines.append(f"- {r['case_id']} `{x['claim']}`: {x['reason']}{st}".replace("|", "/"))
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evaluation.supplementary", description=__doc__.split("\n")[0])
    ap.add_argument("--requests", required=True, type=Path)
    ap.add_argument("--output-csv", required=True, type=Path)
    ap.add_argument("--dataset", type=Path, default=None)
    ap.add_argument("--run-dir", type=Path, default=None)
    ap.add_argument("--cases", default=None, help="comma-separated case ids (default: all)")
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--report", type=Path, default=None, help="write the supplementary section here")
    ap.add_argument("--append-report", type=Path, default=None,
                    help="append the supplementary section to an existing evaluation.md (harness verdicts untouched)")
    a = ap.parse_args(argv)
    ids = set(a.cases.split(",")) if a.cases else None
    res = verify_rows(a.dataset or a.requests.parent, a.requests, a.output_csv, a.run_dir, ids)
    if a.json:
        a.json.write_text(json.dumps(res, indent=1), encoding="utf-8")
    sec = report_section(res)
    if a.report:
        a.report.write_text(sec, encoding="utf-8", newline="\n")
    if a.append_report:
        old = a.append_report.read_text(encoding="utf-8") if a.append_report.is_file() else ""
        a.append_report.write_text(old.rstrip() + "\n\n" + sec, encoding="utf-8", newline="\n")
    tot = Counter()
    for r in res:
        tot.update(r["counts"])
    print(json.dumps({"cases": len(res), "verdicts": dict(Counter(r["verdict"] for r in res)), "claims": dict(tot)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
