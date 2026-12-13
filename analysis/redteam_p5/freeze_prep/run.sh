#!/usr/bin/env bash
# Freeze-prep build (p5.0 + attributed timestamp bound + ScaleDown off by default): same pattern as p5-int: 300 dev + 37 samples, 2 repeats.
set -u
cd "$(dirname "$0")/../../../code" || exit 1
PY=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/code/.venv/Scripts/python.exe
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
DEV=$($PY -c "import json;print(','.join(json.load(open('../analysis/audit_b0/split.json'))['dev']))")
for n in 1 2; do
  for kind in d s; do
    if [ $kind = d ]; then REQ=../dataset/marketing_requests.csv; CASES="--cases $DEV"; C=10; else REQ=../dataset/sample_marketing_requests.csv; CASES=""; C=4; fi
    id=p5f-$n-$kind
    ( $PY main.py --config configs/muse-ember.toml run --requests $REQ $CASES --run-id $id --output ../runs/$id/output.csv --concurrency $C > ../runs/$id.log 2>&1 \
      || $PY main.py --config configs/muse-ember.toml resume --run-id $id >> ../runs/$id.log 2>&1
      $PY main.py evaluate --run-id $id --requests $REQ >> ../runs/$id.log 2>&1; echo "$id done rc=$?" ) &
  done
  wait
done
echo ALL DONE
