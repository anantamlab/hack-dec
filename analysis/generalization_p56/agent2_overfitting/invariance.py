"""Offline invariance tests (no LLM). Run from repo root:
    python analysis/generalization_p56/agent2_overfitting/invariance.py
Builds transformed copies of dataset/ in a temp dir and compares gateway sandbox + calc metrics + solver
output (obligations=[]) against the original, after mapping ids back.
Variants: shuffle (row order only), perm (consistent id renumbering, same prefix_N form),
perm_shuffle (both), opaque (ids renamed to a non prefix_N form, e.g. ad_09 -> ad-Qx09)."""
import json, random, re, shutil, sqlite3, sys, tempfile, csv
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "code"))
from orchestrate.gateway import Dataset  # noqa: E402
from orchestrate.calc import metrics as M  # noqa: E402
from orchestrate import solver as S  # noqa: E402

ID_RE = re.compile(r"\b(case|campaign|scope|ad|delivery|outcome-report|secondary-report|ad-limit|ab-test|video-segment|arm)_(\d+)\b")
SRC = ROOT / "dataset"
OBJS = ("min_blended_cost", "max_projected_outcomes", "max_total_spend")
SEED = 5601


def collect_ids():
    ids = set()
    for f in SRC.glob("*.sqlite"):
        c = sqlite3.connect(f); t = c.execute("select name from sqlite_master where type='table'").fetchone()[0]
        for r in c.execute(f'select * from "{t}"'):
            for v in r:
                if isinstance(v, str):
                    ids.update(m.group(0) for m in ID_RE.finditer(v))
        c.close()
    for f in list((SRC / "campaign_briefs").glob("*.md")) + [SRC / "marketing_requests.csv"]:
        ids.update(m.group(0) for m in ID_RE.finditer(f.read_text(encoding="utf-8")))
    return sorted(ids)


def make_map(ids, kind, rng):
    by = {}
    for i in ids:
        p, n = i.rsplit("_", 1); by.setdefault(p, []).append(i)
    out = {}
    for p, lst in by.items():
        nums = rng.sample(range(100, 100 + 20 * len(lst)), len(lst))  # 3+ digits: changes lexicographic order
        for i, n in zip(lst, nums):
            out[i] = f"{p}_{n}" if kind == "perm" else f"{p}-Qx{n}"
    return out


def build(dst, idmap, shuffle, rng):
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("media"))
    (dst / "media").mkdir(exist_ok=True)
    sub = (lambda s: ID_RE.sub(lambda m: idmap.get(m.group(0), m.group(0)), s)) if idmap else (lambda s: s)
    for f in dst.glob("*.sqlite"):
        c = sqlite3.connect(f); t = c.execute("select name from sqlite_master where type='table'").fetchone()[0]
        cur = c.execute(f'select * from "{t}"'); cols = [d[0] for d in cur.description]; rows = [list(r) for r in cur]
        for r in rows:
            for k, v in enumerate(r):
                if isinstance(v, str) and cols[k] != "media_path":
                    r[k] = sub(v)
        if shuffle:
            rng.shuffle(rows)
        c.execute(f'delete from "{t}"')
        c.executemany(f'insert into "{t}" values ({",".join("?" * len(cols))})', rows); c.commit(); c.close()
    for f in list((dst / "campaign_briefs").glob("*.md")) + [dst / "marketing_requests.csv"]:
        f.write_text(sub(f.read_text(encoding="utf-8")), encoding="utf-8")
    if shuffle:
        lines = (dst / "marketing_requests.csv").read_text(encoding="utf-8").splitlines(True)
        rows = list(csv.reader(lines)); hdr, body = rows[0], rows[1:]; rng.shuffle(body)
        with open(dst / "marketing_requests.csv", "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows([hdr] + body)


def jsonable(x):
    return json.loads(json.dumps(x, default=lambda o: o.model_dump(mode="json") if hasattr(o, "model_dump") else str(o)))


def summarize(ds, back):
    unsub = (lambda s: ID_RE.sub(lambda m: back.get(m.group(0), m.group(0)), s)) if back else (lambda s: s)
    out, errs = {}, {}
    for req in ds.requests(ds.root / "marketing_requests.csv"):
        cid = unsub(req.case_id)
        try:
            sb = ds.sandbox(req)
            cells = sorted({(d.scope_id, d.ad_id) for d in sb.deliveries if not d.is_peer})
            mets = {c: M.cell_metrics(sb, *c) for c in cells}
            res = {"brief_budget": str(sb.brief.total_budget_usd) if getattr(sb, "brief", None) else None,
                   "n_deliveries": len(sb.deliveries),
                   "metrics": {f"{a}|{b}": jsonable(m) for (a, b), m in mets.items()},
                   "priority": [f"{c.scope_id}|{c.ad_id}" for c in S.default_priority(sb, S.analyse(sb, mets, []))]}
            for o in OBJS:
                r = S.solve(sb, mets, [], o, req.budget_usd)
                res[o] = jsonable({k: r[k] for k in ("allocations", "total_usd", "objective_value", "status", "excluded")})
            s = json.dumps(res, sort_keys=True)
            out[cid] = json.loads(unsub(s))
        except Exception as e:  # noqa: BLE001
            errs[cid] = f"{type(e).__name__}: {e}"[:200]
    return out, errs


def norm(x):
    """Order-insensitive form: lists sorted (id renaming changes lexicographic list order only)."""
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items() if k != "priority"}
    if isinstance(x, list):
        return sorted((norm(v) for v in x), key=lambda v: json.dumps(v, sort_keys=True))
    return x


def diff_keys(a, b, path=""):
    if type(a) != type(b):
        return [path]
    if isinstance(a, dict):
        return [p for k in set(a) | set(b) for p in (diff_keys(a.get(k), b.get(k), f"{path}/{k}") if k in a and k in b else [f"{path}/{k}"])]
    if isinstance(a, list):
        if len(a) != len(b):
            return [path]
        return [p for i, (x, y) in enumerate(zip(a, b)) for p in diff_keys(x, y, f"{path}[{i}]")]
    return [] if a == b else [path]


def main():
    rng = random.Random(SEED)
    ids = collect_ids()
    base, base_err = summarize(Dataset(SRC), None)
    report = {"n_cases": len(base), "base_errors": base_err, "variants": {}}
    tmp = Path(tempfile.mkdtemp(prefix="p56a2_"))
    for name, kind, shuffle in (("shuffle", None, True), ("perm", "perm", False), ("perm_shuffle", "perm", True), ("opaque", "opaque", False)):
        idmap = make_map(ids, kind, rng) if kind else {}
        back = {v: k for k, v in idmap.items()}
        d = tmp / name; build(d, idmap, shuffle, rng)
        if kind == "opaque":  # opaque ids are not matched by ID_RE; map back with a dedicated regex
            orx = re.compile(r"\b(case|campaign|scope|ad|delivery|outcome-report|secondary-report|ad-limit|ab-test|video-segment|arm)-Qx\d+\b")
            global ID_RE
            saved = ID_RE; ID_RE = orx
            try:
                ds = Dataset(d); got, err = summarize(ds, back)
                report["variants"][name + "_briefs_loaded"] = f"{len(ds.briefs)} of {len(list((d / 'campaign_briefs').glob('*.md')))}"
            finally:
                ID_RE = saved
        else:
            got, err = summarize(Dataset(d), back)
        changed = {c: diff_keys(base[c], got[c])[:6] for c in base if c in got and base[c] != got[c]}
        report["variants"][name] = {"unchanged": sum(1 for c in base if c in got and base[c] == got[c]),
                                    "changed": len(changed), "errors": len(err), "error_samples": dict(list(err.items())[:3]),
                                    "changed_samples": dict(list(changed.items())[:5]),
                                    "changed_by_top_key": dict(__import__("collections").Counter(k for c in base if c in got for k in base[c] if base[c].get(k) != got[c].get(k))),
                                    "metric_field_diffs": dict(__import__("collections").Counter(f for c in base if c in got for cell in base[c]["metrics"] for f in base[c]["metrics"][cell] if cell in got[c]["metrics"] and base[c]["metrics"][cell][f] != got[c]["metrics"][cell][f]).most_common(8)),
                                    "unchanged_order_insensitive": sum(1 for c in base if c in got and norm(base[c]) == norm(got[c])),
                                    "order_insensitive_changed_by_key": dict(__import__("collections").Counter(k for c in base if c in got for k in norm(base[c]) if norm(base[c]).get(k) != norm(got[c]).get(k))),
                                    "alloc_changed_cases": sorted(c for c in base if c in got and any(base[c][o]["allocations"] != got[c][o]["allocations"] for o in OBJS))[:40]}
        print(name, report["variants"][name]["unchanged"], len(changed), len(err))
    shutil.rmtree(tmp, ignore_errors=True)
    (Path(__file__).parent / "invariance_results.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
