"""Track B fixture: a copy of the dataset in which two dev cases quote their test media as one total.

usage: python build_fixture.py <out_dir>
Changes only the reason text of two signed limit rows (dev cases case_50 and case_426); the total equals
the per-arm terms it replaces (2 x $22 + $6 = $50; 2 x $23 = $46), so the right cost and budget fit do not
change. Read as a per-arm price and doubled, the cost becomes $100 / $92 and fits_budget flips to false.
"""
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EDITS = {
    "ad-limit_10": ("The agreed media floor is $22 for each arm and the experiment readout setup is $6 once.",
                    "The agreed two-arm test costs $50 total, readout setup included."),
    "ad-limit_25": ("Media is $23 per arm with no setup charge.",
                    "The two-arm test costs $46 total with no setup charge."),
}

out = Path(sys.argv[1])
if out.exists():
    shutil.rmtree(out)
shutil.copytree(ROOT / "dataset", out)
con = sqlite3.connect(out / "ad_limits.sqlite")
for lid, (old, new) in EDITS.items():
    (reason,) = con.execute("select reason from ad_limits where limit_id=?", (lid,)).fetchone()
    assert old in reason, lid
    con.execute("update ad_limits set reason=? where limit_id=?", (reason.replace(old, new), lid))
con.commit()
con.close()
print("fixture written:", out)
