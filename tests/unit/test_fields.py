"""Per-field checks, on a small hand-written rule set so each test states exactly what it relies on."""
import pytest

from devcheck.checks.fields import check_fields
from devcheck.rules import FieldSpec, RuleSet

RULES = RuleSet(
    device_type="toaster",
    title="Toaster",
    fields={
        "model": FieldSpec("string", required=True, pattern=r"^TS-\d{2}$"),
        "slots": FieldSpec("integer", required=True, min=1, max=4),
        "power_w": FieldSpec("number", required=True, min=600, max=1800, unit="W"),
        "browning.level": FieldSpec("integer", required=True, min=1, max=7),
        "browning.mode": FieldSpec("string", required=False, enum=["toast", "bagel", "defrost"]),
        "features.crumb_tray": FieldSpec("boolean", required=False),
    },
)
GOOD = {"device_type": "toaster", "model": "TS-02", "slots": 2, "power_w": 900.0,
        "browning": {"level": 4, "mode": "bagel"}, "features": {"crumb_tray": True}}


def codes(config):
    return [i.code for i in check_fields(config, RULES)]


def with_value(path, value):
    from devcheck.paths import set_path
    return set_path(GOOD, path, value)


def test_a_good_config_has_no_issues():
    assert codes(GOOD) == []


@pytest.mark.parametrize("path", ["model", "slots", "power_w", "browning.level"])
def test_missing_required_field(path):
    from devcheck.paths import MISSING
    issues = check_fields(with_value(path, MISSING), RULES)
    assert [(i.code, i.path) for i in issues] == [("E101", path)]


def test_missing_optional_field_is_fine():
    from devcheck.paths import MISSING
    assert codes(with_value("browning.mode", MISSING)) == []


@pytest.mark.parametrize("path,value", [
    ("slots", 2.5), ("slots", "2"), ("slots", True), ("slots", None),   # bool is not an integer here
    ("power_w", "900"), ("power_w", False),
    ("features.crumb_tray", 1), ("features.crumb_tray", "yes"),
    ("model", 2),
])
def test_wrong_type(path, value):
    issues = check_fields(with_value(path, value), RULES)
    assert [(i.code, i.path) for i in issues] == [("E102", path)]


def test_whole_floats_are_not_integers():
    assert codes(with_value("slots", 2.0)) == ["E102"]


def test_integers_are_fine_as_numbers():
    assert codes(with_value("power_w", 900)) == []


@pytest.mark.parametrize("path,value,expected", [
    ("slots", 0, ["E201"]), ("slots", 1, []), ("slots", 4, []), ("slots", 5, ["E202"]),
    ("power_w", 599.9, ["E201"]), ("power_w", 600, []), ("power_w", 1800, []), ("power_w", 1800.1, ["E202"]),
    ("browning.level", -3, ["E201"]), ("browning.level", 8, ["E202"]),
])
def test_limits_are_inclusive(path, value, expected):
    assert codes(with_value(path, value)) == expected


def test_limit_message_names_the_limit_and_unit():
    (issue,) = check_fields(with_value("power_w", 2000), RULES)
    assert "2000" in issue.message and "1800" in issue.message and "W" in issue.message


def test_value_not_in_allowed_list_lists_the_options():
    (issue,) = check_fields(with_value("browning.mode", "pizza"), RULES)
    assert issue.code == "E203"
    assert "toast" in issue.hint and "bagel" in issue.hint


def test_close_misspelling_of_an_allowed_value_gets_a_suggestion():
    (issue,) = check_fields(with_value("browning.mode", "bagle"), RULES)
    assert "did you mean 'bagel'" in issue.hint


def test_pattern_mismatch():
    (issue,) = check_fields(with_value("model", "TS-2"), RULES)
    assert issue.code == "E103"


def test_a_type_error_is_not_also_reported_as_out_of_range():
    assert codes(with_value("slots", "99")) == ["E102"]


def test_unknown_field_is_a_warning_with_a_suggestion():
    issues = check_fields(with_value("browning.levle", 3), RULES)
    assert [(i.code, i.severity.value) for i in issues] == [("W401", "warning")]
    assert "browning.level" in issues[0].hint


def test_device_type_itself_is_not_an_unknown_field():
    assert "W401" not in codes(GOOD)


def test_object_where_a_value_is_expected_is_a_type_error():
    assert codes(with_value("slots", {"count": 2})) == ["E102"]


def test_a_rule_file_with_an_unknown_type_fails_loudly():
    from devcheck.checks.fields import type_ok
    with pytest.raises(ValueError):
        type_ok(1, "decimal")


def test_type_message_describes_null_clearly():
    (issue,) = check_fields(with_value("slots", None), RULES)
    assert "null" in issue.message
