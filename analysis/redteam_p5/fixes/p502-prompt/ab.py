"""A/B runner: arm `old` patches the p4.1 SYSTEM_PROMPT (git 578bc91) into the loop in memory; arm `new` runs this
branch unchanged (p5.0). Requests come from a CSV (dev/sample rows or fixture copies); runs go outside the repo.
Usage: python ab.py old|new <run_id starting p5-p502-prompt-> <requests.csv> [case ids...]"""
import importlib.util, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CODE = ROOT / "code"
BASE = Path("C:/Users/arsat/.hack-dec/p5/p502-prompt")
RUNS = BASE / "runs"
sys.path.insert(0, str(CODE))


def main():
    arm, run_id, csv_path, *ids = sys.argv[1:]
    assert arm in ("old", "new") and run_id.startswith("p5-p502-prompt-")
    assert not os.environ.get("AUDIT_SEALED_DIR")
    os.environ.setdefault("ORCH_ENV_FILE", "C:/Users/arsat/.hack-dec/secrets.env")
    RUNS.mkdir(parents=True, exist_ok=True)
    config = BASE / f"{run_id}.toml"
    config.write_text((CODE / "configs/muse-ember.toml").read_text(encoding="utf-8") +
                      f'\n[paths]\ndataset = "{(ROOT / "dataset").as_posix()}"\nruns = "{RUNS.as_posix()}"\n',
                      encoding="utf-8")
    from orchestrate.agent import loop
    from orchestrate import pipeline
    from orchestrate.cli import main as cli
    if arm == "old":
        spec = importlib.util.spec_from_file_location("prompts_p41", BASE / "prompts_p41.py")
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        assert old.PROMPT_VERSION == "p4.1"
        loop.SYSTEM_PROMPT, loop.PROMPT_VERSION, pipeline.PROMPT_VERSION = old.SYSTEM_PROMPT, "p4.1", "p4.1"
    argv = ["--config", str(config), "run", "--requests", csv_path, "--run-id", run_id,
            "--output", str(RUNS / run_id / "output.csv"), "--concurrency", "6"]
    if ids:
        argv += ["--cases", ",".join(ids)]
    return cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())
