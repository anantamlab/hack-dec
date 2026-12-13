"""Follow-up to agent2_overfitting: why opaque ids change results; is renumbering safe? Offline, no LLM.
Run from repo root:  code/.venv/Scripts/python.exe analysis/generalization_p56/followup_agent1_ids/ids_followup.py
Scope: ONLY dev case_ids (analysis/audit_b0/split.json "dev") + the 37 samples. Holdout rows are removed
from the copied CSV before any transform. code/ is not modified; one variant monkeypatches the brief
loader regex inside this process only.
Variants:
  opaque_all       every id prefix_N -> prefix-QxN (as agent2)
  opaque_keep_camp same, but campaign_N kept (brief loader still matches)
  opaque_patched   opaque_all + in-process patch of Dataset._load_briefs to accept any campaign id token
  perm             prefix_N -> prefix_M (consistent renumbering)
Per case and objective a primary cause is assigned (first that applies):
  brief_parse (brief budget differs) > metrics (cell metrics differ) > eligibility (excluded set differs)
  > wrong_allocation (objective_exact differs) > tie (same objective, different allocations) > list_order."""
import csv, json, random, re, shutil, sqlite3, sys, tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "code"))
from orchestrate import gateway as G  # noqa: E402
from orchestrate.gateway import Dataset  # noqa: E402
from orchestrate.calc import metrics as M  # noqa: E402
from orchestrate import solver as S  # noqa: E402

PFX = r"(case|campaign|scope|ad|delivery|outcome-report|secondary-report|ad-limit|ab-test|video-segment|arm)"
ID_RE = re.compile(rf"\b{PFX}_(\d+)\b")
OPQ_RE = re.compile(rf"\b{PFX}-Qx\d+\b")
SRC = ROOT / "dataset"
OBJS = ("min_blended_cost", "max_projected_outcomes", "max_total_spend")
SEED = 5602
DEV = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))["dev"])
CSVS = ("marketing_requests.csv", "sample_marketing_requests.csv")


def filter_dev(dst):
    p = dst / "marketing_requests.csv"
    with open(p, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    keep = [rows[0]] + [r for r in rows[1:] if r[0] in DEV]
    with open(p, "w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(keep)
    return len(keep) - 1


def collect_ids(d):
    ids = set()
    for f in d.glob("*.sqlite"):
        c = sqlite3.connect(f); t = c.execute("select name from sqlite_master where type='table'").fetchone()[0]
        for r in c.execute(f'select * from "{t}"'):
            ids.update(m.group(0) for v in r if isinstance(v, str) for m in ID_RE.finditer(v))
        c.close()
    for f in list((d / "campaign_briefs").glob("*.md")) + [d / x for x in CSVS]:
        ids.update(m.group(0) for m in ID_RE.finditer(f.read_text(encoding="utf-8")))
    return sorted(ids)


def make_map(ids, kind, rng, keep=()):
    by = {}
    for i in ids:
        by.setdefault(i.rsplit("_", 1)[0], []).append(i)
    out = {}
    for p, lst in by.items():
        if p in keep:
            continue
        nums = rng.sample(range(100, 100 + 20 * len(lst)), len(lst))
        for i, n in zip(lst, nums):
            out[i] = f"{p}_{n}" if kind == "perm" else f"{p}-Qx{n}"
    return out


def apply_map(d, idmap):
    sub = lambda s: ID_RE.sub(lambda m: idmap.get(m.group(0), m.group(0)), s)  # noqa: E731
    for f in d.glob("*.sqlite"):
        c = sqlite3.connect(f); t = c.execute("select name from sqlite_master where type='table'").fetchone()[0]
        cur = c.execute(f'select * from "{t}"'); cols = [x[0] for x in cur.description]; rows = [list(r) for r in cur]
        for r in rows:
            for k, v in enumerate(r):
                if isinstance(v, str) and cols[k] != "media_path":
                    r[k] = sub(v)
        c.execute(f'delete from "{t}"')
        c.executemany(f'insert into "{t}" values ({",".join("?" * len(cols))})', rows); c.commit(); c.close()
    for f in list((d / "campaign_briefs").glob("*.md")) + [d / x for x in CSVS]:
        f.write_text(sub(f.read_text(encoding="utf-8")), encoding="utf-8")


def js(x):
    return json.loads(json.dumps(x, default=lambda o: o.model_dump(mode="json") if hasattr(o, "model_dump") else str(o)))


def summarize(ds, unsub):
    out, errs = {}, {}
    for csvname in CSVS:
        for req in ds.requests(ds.root / csvname):
            key = ("dev:" if csvname.startswith("marketing") else "sample:") + unsub(req.case_id)
            try:
                sb = ds.sandbox(req)
                cells = sorted({(d.scope_id, d.ad_id) for d in sb.deliveries if not d.is_peer})
                mets = {c: M.cell_metrics(sb, *c) for c in cells}
                res = {"brief_budget": str(sb.brief.total_budget_usd) if getattr(sb, "brief", None) else None,
                       "budget": str(req.budget_usd),
                       "metrics": {f"{a}|{b}": js(m) for (a, b), m in mets.items()}}
                for o in OBJS:
                    r = S.solve(sb, mets, [], o, req.budget_usd)
                    res[o] = js({k: r[k] for k in ("allocations", "total_usd", "objective_exact", "status",
                                                    "excluded", "headroom")})
                out[key] = json.loads(unsub(json.dumps(res, sort_keys=True)))
            except Exception as e:  # noqa: BLE001
                errs[key] = f"{type(e).__name__}: {e}"[:200]
    return out, errs


def allocs(r):
    return {f'{a["scope_id"]}|{a["ad_id"]}': Decimal(str(a["allocation_usd"])) for a in r["allocations"]}


def cause(b, g, o):
    if b["brief_budget"] != g["brief_budget"]:
        return "brief_parse"
    if b["metrics"] != g["metrics"]:
        return "metrics"
    if b[o]["excluded"] != g[o]["excluded"]:
        return "eligibility"
    if b[o]["objective_exact"] != g[o]["objective_exact"]:
        return "wrong_allocation"
    if allocs(b[o]) != allocs(g[o]):
        return "tie"
    return "list_order" if b[o] != g[o] else None


def legality(b, g, o, ctx):
    """Checks a variant allocation (ids mapped back) against the BASE run's solver constraints:
    every cell legal in the base analysis, and base _State.headroom >= 0 for every cell after loading
    the variant allocation (covers budget, scope caps, ad limits, groups, at-most-k, linear rules)."""
    an, u, budget = ctx[o]
    ga = allocs(g[o])
    st = S._State(an, budget, u, sorted(an.legal, key=lambda c: (c.scope_id, c.ad_id)))
    by = {S._key(c): c for c in an.legal}
    unknown = [k for k in ga if k not in by]
    for k, v in ga.items():
        if k in by:
            st.x[by[k]] = int(v * u)
    neg = [k for k, c in by.items() if st.headroom(c) < 0]
    return {"legal_cells_only": not unknown, "no_negative_headroom": not neg,
            "within_budget": sum(ga.values()) <= budget, "unknown_cells_vs_base_metrics": sum(k not in b["metrics"] for k in ga) == 0,
            "objective_equal": b[o]["objective_exact"] == g[o]["objective_exact"],
            "total_equal": b[o]["total_usd"] == g[o]["total_usd"]}


def base_ctx(ds, key):
    csvname = CSVS[0] if key.startswith("dev:") else CSVS[1]
    req = next(r for r in ds.requests(ds.root / csvname) if r.case_id == key.split(":", 1)[1])
    sb = ds.sandbox(req)
    cells = sorted({(d.scope_id, d.ad_id) for d in sb.deliveries if not d.is_peer})
    mets = {c: M.cell_metrics(sb, *c) for c in cells}
    an = S.analyse(sb, mets, [])
    return {o: (an, S._unit(req.budget_usd, an), req.budget_usd) for o in OBJS}


def main():
    tmp = Path(tempfile.mkdtemp(prefix="p56ids_"))
    base_dir = tmp / "base"; shutil.copytree(SRC, base_dir, ignore=shutil.ignore_patterns("media")); (base_dir / "media").mkdir()
    n_dev = filter_dev(base_dir)
    ids = collect_ids(base_dir)
    base_ds = Dataset(base_dir)
    base, base_err = summarize(base_ds, lambda s: s)
    report = {"scope": {"dev_rows": n_dev, "cases_run": len(base), "base_errors": base_err}, "variants": {}}
    orig_load = Dataset._load_briefs

    def patched(self):  # accept any campaign id token after the label; test-only
        saved = G.re.search
        def rs(p, s, *a, **k):
            if p == r"Campaign ID\*\*\s*`?(campaign_\d+)`?":
                p = r"Campaign ID\*\*\s*`?(campaign[-_][A-Za-z0-9_-]+)`?"
            return saved(p, s, *a, **k)
        G.re.search = rs
        try:
            return orig_load(self)
        finally:
            G.re.search = saved

    for name, kind, keep, patch in (("opaque_all", "opaque", (), False), ("opaque_keep_camp", "opaque", ("campaign",), False),
                                    ("opaque_patched", "opaque", (), True), ("perm", "perm", (), False)):
        rng = random.Random(SEED)
        idmap = make_map(ids, kind, rng, keep)
        back = {v: k for k, v in idmap.items()}
        rx = ID_RE if kind == "perm" else OPQ_RE
        unsub = lambda s, rx=rx, back=back: rx.sub(lambda m: back.get(m.group(0), m.group(0)), s)  # noqa: E731
        d = tmp / name; shutil.copytree(base_dir, d); apply_map(d, idmap)
        if patch:
            Dataset._load_briefs = patched
        try:
            ds = Dataset(d)
            got, err = summarize(ds, unsub)
            briefs = len(ds.briefs)
        finally:
            Dataset._load_briefs = orig_load
        per_case, per_obj, legal = Counter(), Counter(), Counter()
        examples = {}
        rank = ["brief_parse", "metrics", "eligibility", "wrong_allocation", "tie", "list_order"]
        for c in base:
            if c not in got:
                per_case["error"] += 1; continue
            cs = [x for x in (cause(base[c], got[c], o) for o in OBJS) if x]
            for o in OBJS:
                x = cause(base[c], got[c], o)
                if x:
                    per_obj[f"{o}:{x}"] += 1
                    if x in ("tie", "wrong_allocation", "eligibility"):
                        for k, v in legality(base[c], got[c], o, base_ctx(base_ds, c)).items():
                            legal[f"{k}={v}"] += 1
            top = min(cs, key=rank.index) if cs else "unchanged"
            per_case[top] += 1
            examples.setdefault(top, c)
            if top == "metrics":
                report.setdefault("metrics_diff_detail", {}).setdefault(name, {})[c] = sorted(
                    {f"{cell}/{f}" for cell in base[c]["metrics"] for f in base[c]["metrics"][cell]
                     if base[c]["metrics"][cell][f] != got[c]["metrics"].get(cell, {}).get(f)})[:8]
        report["variants"][name] = {"briefs_loaded": briefs, "errors": len(err), "error_samples": dict(list(err.items())[:3]),
                                    "per_case_primary_cause": dict(per_case), "per_objective_cause": dict(per_obj),
                                    "legality_of_alloc_diffs": dict(legal), "example_case": examples}
        print(name, briefs, dict(per_case))
    shutil.rmtree(tmp, ignore_errors=True)
    (Path(__file__).parent / "results.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
