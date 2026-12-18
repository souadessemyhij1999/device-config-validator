import pytest

from devcheck.paths import MISSING, get_path, leaf_paths, set_path

CONFIG = {"program": {"name": "cotton", "spin_rpm": 1200}, "features": {}, "model": "WM-8A"}


@pytest.mark.parametrize("path,expected", [
    ("model", "WM-8A"),
    ("program.name", "cotton"),
    ("program.spin_rpm", 1200),
    ("program.missing", MISSING),
    ("features.steam", MISSING),
    ("model.sub", MISSING),          # walking into a string is not an error, just missing
    ("nothing.at.all", MISSING),
])
def test_get_path(path, expected):
    assert get_path(CONFIG, path) == expected or get_path(CONFIG, path) is expected


def test_leaf_paths_lists_only_values_not_containers():
    assert sorted(leaf_paths(CONFIG)) == ["model", "program.name", "program.spin_rpm"]


def test_set_path_creates_intermediate_objects_and_returns_a_copy():
    out = set_path(CONFIG, "features.steam", True)
    assert out["features"]["steam"] is True
    assert "steam" not in CONFIG["features"]           # the original is untouched


def test_set_path_with_missing_deletes_the_key():
    out = set_path(CONFIG, "program.spin_rpm", MISSING)
    assert "spin_rpm" not in out["program"]
    assert CONFIG["program"]["spin_rpm"] == 1200
