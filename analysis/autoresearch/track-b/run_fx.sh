#!/usr/bin/env bash
# Track B fixture runs: quoted test totals (build_fixture.py). B0 code (main checkout, base commit) vs this branch.
# usage: bash run_fx.sh <rep>
set -u
W=C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-b-output
T=$W/analysis/autoresearch/track-b
M=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26
S=${FX_DATASET:?set FX_DATASET to the fixture dataset folder}
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
PY=$M/code/.venv/Scripts/python.exe
rep=$1
for arm in b0 b1; do
  id=tb-fx-$arm-$rep
  if [ $arm = b0 ]; then cd $M/code; else cd $W/code; fi
  echo "$(date -Iseconds) START $id" >> $T/logs/driver.log
  $PY main.py --config $T/configs/fx-$arm.toml run --requests $S/marketing_requests.csv --cases case_50,case_426 --run-id $id --output $W/runs/$id/output.csv --concurrency 2 > $T/logs/$id.log 2>&1
  echo "$(date -Iseconds) END $id rc=$?" >> $T/logs/driver.log
done
