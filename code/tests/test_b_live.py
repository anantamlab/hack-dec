"""Track B live checks (real SubQ and ScaleDown calls; need keys, e.g. via ORCH_ENV_FILE). Excluded in CI."""
from __future__ import annotations

import asyncio
import os

import pytest

from orchestrate.config import load_settings
from orchestrate.llm.probe import probe

pytestmark = pytest.mark.live


def test_live_probe_all_capabilities():
    s = load_settings()
    if not (os.environ.get(s.primary.api_key_env) and os.environ.get(s.advisor.api_key_env)):
        pytest.skip("provider keys not set")
    r = asyncio.run(probe(s))
    failed = {k: v["detail"] for k, v in r["capabilities"].items() if not v["ok"]}
    assert r["ok"], failed
    assert r["model"] == "subq-savant-1.4"
