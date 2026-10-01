"""Checks the folder layout from the Software design document."""

import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "sitestart"

FEATURES = [
    "core",
    "integrations",
    "ingestion",
    "leads",
    "lists",
    "feedback",
    "customers",
    "monitoring",
    "scheduler",
    "dashboard",
]


@pytest.mark.parametrize("feature", FEATURES)
def test_feature_package_imports(feature):
    importlib.import_module(f"sitestart.{feature}")


def test_no_unexpected_feature_folders():
    folders = {p.name for p in PACKAGE.iterdir() if (p / "__init__.py").exists()}
    assert folders == set(FEATURES)


@pytest.mark.parametrize("feature", FEATURES)
def test_every_feature_has_a_unit_test_folder(feature):
    assert (ROOT / "tests" / "unit" / feature).is_dir()
