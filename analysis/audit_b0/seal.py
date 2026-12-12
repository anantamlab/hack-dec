"""Seal holdout-case audit labels outside the repository.

Usage: python seal.py   (idempotent). Holdout = split.json["holdout"].
Moves per-case labels of holdout cases to SEAL (default ~/.hack-dec/sealed/audit_b0_holdout),
keeps dev parts in the repo, and writes SEALED_MANIFEST.json with sha256 of every sealed file.
oracle.py merges SEAL/annotations.holdout.json when AUDIT_SEALED_DIR is set.
"""
import hashlib, json, os, shutil, glob
HERE = os.path.dirname(os.path.abspath(__file__))
SEAL = os.environ.get("AUDIT_SEALED_DIR", os.path.expanduser("~/.hack-dec/sealed/audit_b0_holdout"))
os.makedirs(SEAL, exist_ok=True)
hold = set(json.load(open(os.path.join(HERE, "split.json")))["holdout"])
O = os.path.join(HERE, "oracle")

def split_jsonl(name):
    p = os.path.join(O, name)
    if not os.path.exists(p):
        return
    dev, ho = [], []
    for line in open(p, encoding="utf-8"):
        (ho if json.loads(line)["case_id"] in hold else dev).append(line)
    open(os.path.join(O, name.replace(".jsonl", ".dev.jsonl")), "w", encoding="utf-8", newline="\n").writelines(dev)
    open(os.path.join(SEAL, name.replace(".jsonl", ".holdout.jsonl")), "w", encoding="utf-8", newline="\n").writelines(ho)
    os.remove(p)

for n in ("results.jsonl", "expected.jsonl"):
    split_jsonl(n)
ann_p = os.path.join(O, "annotations.json")
ann = json.load(open(ann_p, encoding="utf-8"))
ho_ann = {k: v for k, v in ann.items() if k in hold}
if ho_ann:
    json.dump(ho_ann, open(os.path.join(SEAL, "annotations.holdout.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump({k: v for k, v in ann.items() if k not in hold}, open(ann_p, "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False)
mk = os.path.join(O, "make_annotations.py")
if os.path.exists(mk):  # contains hand labels of holdout cases inline
    shutil.move(mk, os.path.join(SEAL, "make_annotations.py"))
for f in glob.glob(os.path.join(HERE, "semantic", "r*", "*")):
    b = os.path.basename(f)
    if (b.startswith("case_") and b.split(".")[0].replace("_deep_dive", "") in hold) or b.startswith(("stepA", "_stepA", "expected_stepA")):
        d = os.path.join(SEAL, "semantic", os.path.basename(os.path.dirname(f)))
        os.makedirs(d, exist_ok=True)
        shutil.move(f, os.path.join(d, b))
man = {}
for f in sorted(glob.glob(os.path.join(SEAL, "**", "*"), recursive=True)):
    if os.path.isfile(f):
        man[os.path.relpath(f, SEAL).replace("\\", "/")] = hashlib.sha256(open(f, "rb").read()).hexdigest()
json.dump({"sealed_dir": "~/.hack-dec/sealed/audit_b0_holdout", "files": man}, open(os.path.join(HERE, "SEALED_MANIFEST.json"), "w", newline="\n"), indent=1)
print(len(man), "sealed files")
