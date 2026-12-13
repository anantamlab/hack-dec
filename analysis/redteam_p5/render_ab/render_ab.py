"""Phase 5 A/B: p5.0 prompt vs p5.0 + one 'judge the cleared render' line (in-memory prompt only).

Usage: <python> render_ab.py <control|render> <run_id> <case ids...>   (dev and sample ids only)
Runs go to runs/p5-render/<run_id>; evaluation is the frozen harness-v2.
"""
import json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CODE = ROOT / "code"
RUNS = ROOT / "runs" / "p5-render"
FIX = Path("C:/Users/arsat/.hack-dec/p5/render_ab")
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(ROOT / "analysis" / "redteam_p5"))
from live import request_subset  # noqa: E402  (dev/sample-only request subset with holdout assertions)

LINE = ("- When a clearance names the render that may run (a crop, a cut, a window or one version of the artwork), "
        "judge that render: inspect it (crop with its crop_box, played_window or times) and judge only what it shows; "
        "content outside the cleared render does not make the cell non-compliant.\n")
ANCHOR = "- Inspect the creative (inspect_media) when"


def main():
    arm, run_id, ids = sys.argv[1], sys.argv[2], sys.argv[3:]
    assert arm in ("control", "render") and run_id.startswith("p5-render-")
    assert not os.environ.get("AUDIT_SEALED_DIR")
    FIX.mkdir(parents=True, exist_ok=True)
    RUNS.mkdir(parents=True, exist_ok=True)
    req = FIX / f"{run_id}.csv"
    request_subset(req, ids)
    cfg = FIX / f"{run_id}.toml"
    cfg.write_text((CODE / "configs/muse-ember.toml").read_text(encoding="utf-8")
                   + f'\n[paths]\nruns = "{RUNS.as_posix()}"\n', encoding="utf-8")
    os.environ["ORCH_ENV_FILE"] = "C:/Users/arsat/.hack-dec/secrets.env"
    from orchestrate.agent import loop
    from orchestrate import pipeline
    from orchestrate.cli import main as cli
    if arm == "render":
        assert loop.SYSTEM_PROMPT.count(ANCHOR) == 1
        loop.SYSTEM_PROMPT = loop.SYSTEM_PROMPT.replace(ANCHOR, LINE + ANCHOR, 1)
        pipeline.PROMPT_VERSION += "-render"
    os.chdir(CODE)
    st = cli(["--config", str(cfg), "run", "--requests", str(req), "--run-id", run_id,
              "--output", str(RUNS / run_id / "output.csv"),
              "--concurrency", os.environ.get("RENDER_CONCURRENCY", "8")])  # 10 dev / 4 samples = integration runs
    return st or cli(["--config", str(cfg), "evaluate", "--run-id", run_id, "--requests", str(req)])


if __name__ == "__main__":
    raise SystemExit(main())
