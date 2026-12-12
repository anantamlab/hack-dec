import json

from orchestrate.cli import build_parser
from orchestrate.config import load_settings
from orchestrate.contracts import tools


def test_tool_schemas_are_json():
    for name, model in tools.TOOL_ARG_MODELS.items():
        assert json.dumps(model.model_json_schema()), name


def test_settings_load_without_secrets():
    s = load_settings()
    assert s.primary.model == "subq-savant-1.4"
    assert s.dataset_dir().joinpath("marketing_requests.csv").is_file()


def test_cli_parses_commands():
    p = build_parser()
    assert p.parse_args(["run", "--cases", "case_01"]).cases == "case_01"
    assert p.parse_args(["probe"]).command == "probe"
