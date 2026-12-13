"""Build sandbox request files for synthetic E2E cases and run the production CLI concurrently."""
import csv, json, os, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
CODE = ROOT / "code"
SB = Path("C:/Users/arsat/.hack-dec/p56_e2e")
RUNS = SB / "runs"
PY = str(CODE / ".venv/Scripts/python.exe")
assert not os.environ.get("AUDIT_SEALED_DIR")
holdout = set(json.load(open(ROOT / "analysis/audit_b0/split.json"))["holdout"])
with open(ROOT / "dataset/sample_marketing_requests.csv", encoding="utf-8-sig", newline="") as fp:
    rd = csv.DictReader(fp); FIELDS = rd.fieldnames; SAMPLE = {r["case_id"]: r for r in rd}
P01 = [
 "Seattle has a video ad and a text ad under review, and Boston's lower-cost Starbucks video is already on the booking list. Split the $180 using the finished Boston comparison plus whatever Seattle reports were visible at the cutoff. Say why the Seattle text result that is still pending cannot alter today's booking, and suggest one opening-shot test with a timestamp. A conversion is the first paid app order per new customer after an ad-attributed install, counted once a participating store fulfills it.",
 "Count one first paid app order per new customer that follows an ad-attributed install, but only once a participating store fulfills it. With that definition, allocate the $180: rely on the completed comparison in Boston (its cheaper Starbucks video is on the booking list) and on Seattle reports visible at cutoff, where a video and a text ad are under review. Then propose exactly one opening-shot test including a timestamp, and explain why the pending Seattle text result can't change today's booking.",
]
P02 = ["Someone reviewing IKEA pasted the 30 Chicago kit requests into the approval sheet. Trace which delivery produced those requests and whether that audience is bookable. Build the New York plus Chicago allocation from the $171 available and show why going by city name alone leads to the wrong answer. Each eligible wall-anchoring kit request counts once, after fulfillment confirms it."]
def mk(cid, **kw):
    r = dict(SAMPLE[cid]); r.update({k: str(v) for k, v in kw.items()})
    if "budget_usd" in kw: r["question"] = r["question"].replace(f"${SAMPLE[cid]['budget_usd'].rstrip('0').rstrip('.')}", f"${kw['budget_usd']}")
    return r
CASES = {
 "c01_base": mk("case_01"), "c01_para1": mk("case_01", question=P01[0]), "c01_para2": mk("case_01", question=P01[1]),
 "c01_cf_budget": mk("case_01", budget_usd=60), "c01_cf_limit": mk("case_01", secondary_limit_pct=13.0),
 "c01_combo": mk("case_01", budget_usd=120, secondary_limit_pct=13.0),
 "c02_base": mk("case_02"), "c02_para1": mk("case_02", question=P02[0]),
 "c02_cf_budget": mk("case_02", budget_usd=100), "c02_cf_limit": mk("case_02", secondary_limit_pct=5),
}
def main():
    SB.mkdir(parents=True, exist_ok=True)
    ds = SB / "dataset"
    if not ds.exists(): shutil.copytree(ROOT / "dataset", ds)
    cfg = SB / "e2e.toml"
    cfg.write_text((CODE / "configs/muse-ember.toml").read_text(encoding="utf-8") +
                   f'\n[paths]\nruns = "{RUNS.as_posix()}"\ndataset = "{ds.as_posix()}"\n', encoding="utf-8")
    env = dict(os.environ, ORCH_ENV_FILE="C:/Users/arsat/.hack-dec/secrets.env", PYTHONIOENCODING="utf-8")
    procs = {}
    for name, row in CASES.items():
        assert row["case_id"] not in holdout
        req = SB / f"{name}.csv"
        with req.open("w", encoding="utf-8", newline="") as fp:
            w = csv.DictWriter(fp, FIELDS); w.writeheader(); w.writerow(row)
        rid = f"e2e-{name}"
        log = open(SB / f"{name}.log", "w", encoding="utf-8")
        procs[name] = (subprocess.Popen([PY, "main.py", "--config", str(cfg), "run", "--requests", str(req), "--run-id", rid,
                        "--output", str(RUNS / rid / "output.csv"), "--concurrency", "1"], cwd=CODE, env=env, stdout=log, stderr=subprocess.STDOUT), log)
    for name, (p, log) in procs.items():
        print(name, "run exit", p.wait()); log.close()
    for name in CASES:
        rid = f"e2e-{name}"
        r = subprocess.run([PY, "main.py", "--config", str(cfg), "evaluate", "--run-id", rid, "--requests", str(SB / f"{name}.csv"), "--harness-version", "2.1"],
                           cwd=CODE, env=env, capture_output=True, text=True, encoding="utf-8")
        (SB / f"{name}.eval.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
        print(name, "eval exit", r.returncode)
if __name__ == "__main__":
    main()
