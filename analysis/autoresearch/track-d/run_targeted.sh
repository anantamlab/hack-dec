#!/usr/bin/env bash
# Track D targeted runs (H2, H3): targeted_cases.json, advisor off in both arms.
# Arms: b0 = base code 04c2e23 (detached worktree $R), new = this branch. Order b0-1, new-1, b0-2, new-2.
set -u
W=C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-d-optimisation
D=$W/analysis/autoresearch/track-d
R=C:/Users/arsat/AppData/Local/Temp/claude/a8c7704c902ea9bf/a11683ad-cde9-4a16-80d8-fafcaedd5f30/scratchpad/b0ref
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
PY=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/code/.venv/Scripts/python.exe
T=$($PY -c "import json;print(','.join(json.load(open('$D/targeted_cases.json'))['cases']))")
for rep in ${REPS:-1 2}; do for arm in b0 new; do
  id=trd-t-$arm-$rep
  if [ $arm = b0 ]; then cd $R/code; CFG=$D/configs/b0ref-off.toml; else cd $W/code; CFG=$D/configs/d-off.toml; fi
  echo "$(date -Iseconds) START $id" >> $D/logs/driver.log
  $PY main.py --config $CFG run --requests $W/dataset/marketing_requests.csv --cases "$T" --run-id $id --output $W/runs/$id/output.csv --concurrency 4 > $D/logs/$id.log 2>&1
  rc=$?; n=0
  while [ $rc -ne 0 ] && [ $n -lt 2 ]; do n=$((n+1)); echo "$(date -Iseconds) RESUME$n $id rc=$rc" >> $D/logs/driver.log
    $PY main.py --config $CFG resume --run-id $id > $D/logs/$id.resume$n.log 2>&1; rc=$?; done
  echo "$(date -Iseconds) END $id rc=$rc" >> $D/logs/driver.log
  cd $W/code && $PY main.py evaluate --run-id $id --requests ../dataset/marketing_requests.csv > $D/logs/$id.eval.log 2>&1
done; done
echo "$(date -Iseconds) TARGETED DONE" >> $D/logs/driver.log
