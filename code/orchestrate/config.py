"""Typed settings: code/config.example.toml, then optional code/config.toml, then env ORCH_CONFIG.

Secrets are read from the environment variable named in the config, never from files.
`ORCH_ENV_FILE` may point to a KEY=VALUE file outside the repository; it is loaded into the
process environment once (values never logged).
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

CODE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = CODE_DIR.parent


class _S(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Paths(_S):
    dataset: str = "dataset"
    runs: str = "runs"
    output: str = "output.csv"


class Primary(_S):
    provider: str = "openai_compatible"
    base_url: str = "https://api.subq.ai/v1"
    api_key_env: str = "SUBQ_API_KEY"
    model: str = "subq-savant-1.4"
    reasoning_effort: str | None = "medium"
    max_output_tokens: int = 16000
    timeout_s: float = 180
    price_input_per_m: float = 0.10
    price_cached_input_per_m: float = 0.01
    price_output_per_m: float = 0.50


class Advisor(_S):
    # Off by default (owner decision, Phase 5): two ablations showed no effect above noise. The integration
    # stays configurable: `[advisor] enabled = true` turns it on.
    enabled: bool = False
    base_url: str = "https://api.scaledown.ai"
    api_key_env: str = "SCALEDOWN_API_KEY"
    timeout_s: float = 20
    price_input_per_m: float = 0.05
    deadline_s: float = 2.0  # the first model call waits at most this long; later facet batches are dropped
    toolcall: bool = False  # the Toolcall suggestion was never shown to the agent (B0 ablation): not requested
    cache: bool = True  # answers cached by request text under <runs>/advisor_cache (resume, reruns)


class Agent(_S):
    max_turns: int = 14
    max_correction_rounds: int = 2
    case_timeout_s: float = 1200
    case_token_cap: int = 600000
    case_cost_cap_usd: float = 0.50
    max_images_per_case: int = 24
    # internal ids (D12, M1, O2, Q3) in client text: "reject" (hard until max_label_rejections rejected
    # submits carried them, then advisory, so a label never fails a case), "advisory" or "off" (B0)
    internal_labels: Literal["reject", "advisory", "off"] = "reject"
    max_label_rejections: int = 2


class Policy(_S):
    null_scope_cap: str = "no_ceiling"
    allocation_unit_usd: int = 1


class Run(_S):
    concurrency: int = 8
    seed: int = 0


class Settings(_S):
    paths: Paths = Paths()
    primary: Primary = Primary()
    advisor: Advisor = Advisor()
    agent: Agent = Agent()
    policy: Policy = Policy()
    run: Run = Run()

    def dataset_dir(self) -> Path:
        p = Path(self.paths.dataset)
        return p if p.is_absolute() else REPO_ROOT / p

    def runs_dir(self) -> Path:
        p = Path(self.paths.runs)
        return p if p.is_absolute() else REPO_ROOT / p

    def output_path(self) -> Path:
        p = Path(self.paths.output)
        return p if p.is_absolute() else REPO_ROOT / p

    def secret(self, env_name: str) -> str | None:
        return os.environ.get(env_name) or None


def repo_relative(path: str | Path, base: str | Path = REPO_ROOT) -> str:
    """POSIX path of `path` relative to `base` (default: the repository root), for files that go
    into code.zip: run manifests and reports must not record the local profile path. A path on
    another drive cannot be relative; it is kept absolute (the submission scan reports it)."""
    p = Path(path).resolve()
    try:
        return Path(os.path.relpath(p, Path(base).resolve())).as_posix()
    except ValueError:
        return p.as_posix()


def from_repo(recorded: str | Path) -> Path:
    """Inverse of `repo_relative` for a recorded manifest path (absolute legacy paths pass through)."""
    p = Path(recorded)
    return p if p.is_absolute() else (REPO_ROOT / p).resolve()


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_env_file() -> None:
    f = os.environ.get("ORCH_ENV_FILE")
    if not f or not Path(f).is_file():
        return
    for line in Path(f).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def load_settings(path: str | Path | None = None) -> Settings:
    load_env_file()
    if path and not Path(path).is_file():
        # a mistyped or cwd-relative --config would otherwise run silently with the default model
        raise FileNotFoundError(f"config file not found: {path} (run from code/ or give an absolute path)")
    data: dict = {}
    for p in [CODE_DIR / "config.example.toml", CODE_DIR / "config.toml",
              path or os.environ.get("ORCH_CONFIG")]:
        if p and Path(p).is_file():
            data = _merge(data, tomllib.loads(Path(p).read_text(encoding="utf-8")))
    return Settings.model_validate(data)
