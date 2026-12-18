"""Shared fixtures: the sample configs, and a way to make variations of them."""
import copy
import json
from pathlib import Path

import pytest

from devcheck.paths import set_path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"


@pytest.fixture(scope="session")
def samples_dir() -> Path:
    return SAMPLES


@pytest.fixture(scope="session")
def expected_issues() -> dict[str, list[str]]:
    return json.loads((ROOT / "tests" / "golden" / "expected_issues.json").read_text(encoding="utf-8"))


@pytest.fixture
def valid_config():
    """valid_config("oven_fr_steam", **{"mode.name": "fan"}) -> a fresh copy of a valid sample, with changes."""
    def make(name: str, **changes):
        config = json.loads((SAMPLES / "valid" / f"{name}.json").read_text(encoding="utf-8"))
        for path, value in changes.items():
            config = set_path(config, path, value)
        return copy.deepcopy(config)
    return make
