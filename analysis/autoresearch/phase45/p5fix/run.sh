#!/usr/bin/env bash
# P5-01 fix check: the six dev cases where a non-creative judgment erased a compliant verdict
# (red team solver_replay.json) plus case_581; two repeats; same config as p4.1. No holdout case.
set -u
cd "$(dirname "$0")/../../../../code" || exit 1
PY=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/code/.venv/Scripts/python.exe
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
CASES=case_216,case_456,case_536,case_268,case_610,case_451,case_581
for n in 1 2; do
  id=p5fix-$n
  ( $PY main.py --config configs/muse-ember.toml run --requests ../dataset/marketing_requests.csv --cases $CASES --run-id $id --output ../runs/$id/output.csv --concurrency 7 > ../runs/$id.log 2>&1 \
    || $PY main.py --config configs/muse-ember.toml resume --run-id $id >> ../runs/$id.log 2>&1
    $PY main.py evaluate --run-id $id --requests ../dataset/marketing_requests.csv >> ../runs/$id.log 2>&1; echo "$id done" ) &
done
wait
