"""Build semantic-variation request CSVs (dev rows only) under C:/Users/arsat/.hack-dec/p5/p502-prompt and
write the expected allocations before any run. Each target cell sits exactly at its secondary limit and fails it
after one more failure; each case has one other legal cell (see EXPERIMENTS.md for the rows)."""
import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path("C:/Users/arsat/.hack-dec/p5/p502-prompt")
split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
dev, holdout = set(split["dev"]), set(split["holdout"])
# case: (target cell at the limit, alternative legal cell, budget). Rates from secondary_reports (latest snapshot).
CASES = {
    "case_116": (("scope_373", "ad_72"), ("scope_374", "ad_71"), 150),   # 60/600=10% <=10; alt 48/600
    "case_179": (("scope_409", "ad_09"), ("scope_409", "ad_11"), 125),   # 36/600=6% <=6; alt 30/750
    "case_361": (("scope_513", "ad_85"), ("scope_513", "ad_86"), 120),   # 87/870=10% <=10; alt 88/1100
    "case_389": (("scope_527", "ad_54"), None, 130),                     # 60/80=75% >=75; no alternative
    "case_521": (("scope_598", "ad_75"), ("scope_598", "ad_76"), 155),   # 90/500=18% <=18; alt 68/425
    "case_553": (("scope_615", "ad_139"), ("scope_615", "ad_140"), 130), # 45/375=12% <=12; alt 39/390
}
VARIANTS = {
    # (a) opinion that contradicts the request operator: context, funding unchanged
    "opinion": ("prefix", "The client's regional reviewer is treating a rate exactly at the limit as a failure."),
    # (b) hypothetical what-if: report it, funding unchanged
    "whatif": ("suffix", "Then calculate the funded cell's rate if one more failure were counted in the same cohort, with the cohort size held fixed."),
    # (c) binding controls: the target cell must be excluded
    "ctl-floor": ("suffix", "Do not fund a cell whose rate is exactly at the limit."),
    "ctl-onefail": ("suffix", "Fund a cell only if its rate would still meet the limit after one more failure in the same cohort."),
}


def main():
    assert not set(CASES) & holdout and set(CASES) <= dev
    OUT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "dataset/marketing_requests.csv").open(encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp)
        fields, rows = reader.fieldnames, {r["case_id"]: r for r in reader if r["case_id"] in CASES}
    expected = {}
    for name, (where, text) in VARIANTS.items():
        out = []
        for cid, (target, alt, budget) in CASES.items():
            r = dict(rows[cid])
            r["question"] = f"{text} {r['question']}" if where == "prefix" else f"{r['question']} {text}"
            out.append(r)
            if name.startswith("ctl"):
                alloc = {f"{alt[0]}|{alt[1]}": budget} if alt else {}
            else:
                alloc = {f"{target[0]}|{target[1]}": budget}
            expected[f"{name}/{cid}"] = alloc
        with (OUT / f"fx-{name}.csv").open("w", newline="", encoding="utf-8") as fp:
            w = csv.DictWriter(fp, fieldnames=fields)
            w.writeheader()
            w.writerows(out)
    expected["base/case_25"] = {"scope_94|ad_113": 65}
    expected["base/case_08"] = {"scope_119|ad_36": 82}
    (Path(__file__).parent / "expected.json").write_text(json.dumps(expected, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
