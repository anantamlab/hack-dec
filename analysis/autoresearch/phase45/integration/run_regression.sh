#!/usr/bin/env bash
# Phase 4.5 integrated regression: 37 samples + 30 creative-compliance dev cases, one repeat each,
# same config and concurrency pattern as the p4.1 integration runs. No holdout case.
set -u
cd "$(dirname "$0")/../../../../code" || exit 1
PY=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/code/.venv/Scripts/python.exe
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
CMP=$(cat ../analysis/autoresearch/integration/compliance_cases.txt)
run() { id=$1; REQ=$2; shift 2
  $PY main.py --config configs/muse-ember.toml run --requests $REQ "$@" --run-id $id --output ../runs/$id/output.csv > ../runs/$id.log 2>&1 \
    || $PY main.py --config configs/muse-ember.toml resume --run-id $id >> ../runs/$id.log 2>&1
  $PY main.py evaluate --run-id $id --requests $REQ >> ../runs/$id.log 2>&1; echo "$id done rc=$?"; }
run p45-int-s ../dataset/sample_marketing_requests.csv --concurrency 4 &
run p45-int-cmp ../dataset/marketing_requests.csv --cases $CMP --concurrency 10 &
wait
echo ALL DONE
