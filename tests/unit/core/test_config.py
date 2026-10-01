import re
from dataclasses import fields
from pathlib import Path

import pytest

from sitestart.core.config import Config, MissingSetting

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"

# Variables in .env.example that only the tests read.
TEST_ONLY = {"TEST_DATABASE_URL"}


def test_env_example_lists_exactly_the_config_variables():
    listed = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", ENV_EXAMPLE.read_text(), flags=re.MULTILINE))
    assert listed - TEST_ONLY == {f.name.upper() for f in fields(Config)}


def test_reads_variables_by_upper_case_name():
    config = Config.from_env({"DATABASE_URL": "postgresql://db", "UNRELATED": "x"})
    assert config.database_url == "postgresql://db"
    assert config.anthropic_api_key is None


def test_empty_variables_count_as_unset():
    assert Config.from_env({"DATABASE_URL": ""}).database_url is None


def test_require_names_the_missing_variable():
    with pytest.raises(MissingSetting, match="ANTHROPIC_API_KEY"):
        Config().require("anthropic_api_key")


def test_require_returns_the_value():
    assert Config(database_url="postgresql://db").require("database_url") == "postgresql://db"
