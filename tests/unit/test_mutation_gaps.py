"""Tests written after mutation testing (scripts/mutation_test.py) showed behaviour that ran under the existing
tests but that nothing checked: exact boundaries, the wording of hints, and the line scanner's edge cases."""
import dataclasses

import pytest

from devcheck.checks.crossfield import check_rules, condition_holds
from devcheck.checks.fields import check_fields, fmt, typed_value, valid_value
from devcheck.checks.system import run_system_checks
from devcheck.firmware import CatalogEntry
from devcheck.issues import Issue, Report, Severity
from devcheck.locate import locate
from devcheck.paths import MISSING, set_path
from devcheck.rules import FieldSpec, RuleSet, load_rules

WM = load_rules("washing_machine")
WM_GOOD = {
    "device_type": "washing_machine", "model": "WM-8A", "firmware": "3.2.0", "market": "DE",
    "electrical": {"voltage_v": 230, "frequency_hz": 50, "max_current_a": 10},
    "heater_power_w": 1200, "drum_capacity_kg": 8,
    "program": {"name": "cotton", "temperature_c": 60, "spin_rpm": 1400, "duration_min": 180},
    "features": {"steam": True},
}


class Catalog:
    def __init__(self, entry):
        self.entry = entry

    def lookup(self, model):
        return self.entry


def system_codes(config, catalog=None):
    return [i.code for i in run_system_checks(config, WM, catalog)]


# ---------------------------------------------------------------- exact boundaries of the system checks

@pytest.mark.parametrize("market,volts,hz,ok", [
    ("DE", 220, 50, True), ("DE", 219, 50, False), ("FR", 220, 50, True), ("FR", 219, 50, False),
    ("UK", 220, 50, True), ("UK", 219, 50, False),
    ("US", 110, 60, True), ("US", 109, 60, False), ("US", 127, 60, True), ("US", 128, 60, False),
])
def test_supply_voltage_limits_per_market_are_inclusive(market, volts, hz, ok):
    config = set_path(set_path(set_path(WM_GOOD, "market", market), "electrical.voltage_v", volts),
                      "electrical.frequency_hz", hz)
    config = set_path(config, "heater_power_w", 400)
    assert ("E302" not in system_codes(config)) is ok


def test_firmware_exactly_at_the_feature_minimum_is_enough():
    assert system_codes(set_path(WM_GOOD, "firmware", "3.0.0")) == []        # steam needs 3.0.0


def test_firmware_exactly_at_the_catalog_minimum_is_supported():
    catalog = Catalog(CatalogEntry(min_firmware="3.2.0"))
    assert system_codes(WM_GOOD, catalog) == []
    assert system_codes(set_path(WM_GOOD, "firmware", "3.1.9"), catalog) == ["E305"]


def test_power_budget_hint_gives_the_largest_heater_that_fits():
    config = set_path(WM_GOOD, "heater_power_w", 2100)          # 2300 W available, 300 W base load
    (issue,) = [i for i in run_system_checks(config, WM, None) if i.code == "E303"]
    assert "at or below 2000 W" in issue.hint


def test_rule_set_without_a_base_load_counts_the_heater_alone():
    rules = RuleSet("x", "X", {k: WM.fields[k] for k in ("electrical.voltage_v", "electrical.max_current_a",
                                                          "heater_power_w")}, checks=["power_budget"])
    config = {"electrical": {"voltage_v": 230, "max_current_a": 10}, "heater_power_w": 2300}
    assert run_system_checks(config, rules, None) == []


# ---------------------------------------------------------------- rule engine details

def test_lt_is_strict():
    assert condition_holds({"lt": 0}, 0) is False


RULES = RuleSet("d", "D", {"a": FieldSpec("boolean"), "b": FieldSpec("boolean"), "c": FieldSpec("string")})


def test_eq_message_says_what_the_value_is_when_there_is_one():
    rule = {"id": "R", "when": {"a": {"eq": True}}, "then": {"b": {"eq": True}}}
    (present,) = check_rules({"a": True, "b": False}, RuleSet("d", "D", RULES.fields, [rule]))
    (missing,) = check_rules({"a": True}, RuleSet("d", "D", RULES.fields, [rule]))
    assert present.hint.startswith("b must be true, not false")
    assert missing.hint.startswith("b must be true (rule")


def test_in_constraint_that_is_met_reports_nothing():
    rule = {"id": "R", "when": {"a": {"eq": True}}, "then": {"c": {"in": ["x", "y"]}}}
    assert check_rules({"a": True, "c": "y"}, RuleSet("d", "D", RULES.fields, [rule])) == []


def test_in_constraint_on_a_missing_optional_field_is_a_violation():
    rule = {"id": "R", "when": {"a": {"eq": True}}, "then": {"c": {"in": ["x", "y"]}}}
    assert [i.code for i in check_rules({"a": True}, RuleSet("d", "D", RULES.fields, [rule]))] == ["E301"]


# ---------------------------------------------------------------- field helpers and hints

def test_typed_and_valid_value_helpers():
    rules = RuleSet("t", "T", {"n": FieldSpec("integer", min=1, max=3)})
    assert typed_value({"n": 9}, rules, "n") == 9 and valid_value({"n": 9}, rules, "n") is MISSING
    assert typed_value({"n": "2"}, rules, "n") is MISSING
    assert typed_value({"x": 5}, rules, "x") == 5          # a path without a spec is taken as it is


@pytest.mark.parametrize("value,text", [(5.0, "5"), (5.5, "5.5"), (7, "7"), (-18.0, "-18")])
def test_numbers_in_messages_drop_a_pointless_decimal(value, text):
    assert fmt(value) == text


TOAST = RuleSet("toaster", "Toaster", {
    "model": FieldSpec("string", required=True),
    "slots": FieldSpec("integer", required=True, min=1, max=4),
    "power_w": FieldSpec("number", required=True, min=600, unit="W"),
    "timer_s": FieldSpec("integer", required=True, max=300),
    "flag": FieldSpec("boolean", required=True),
})


@pytest.mark.parametrize("path,hint", [
    ("model", "add model (string)"),
    ("slots", "add slots (integer, 1 to 4)"),
    ("power_w", "add power_w (number, 600 to inf W)"),
    ("timer_s", "add timer_s (integer, -inf to 300)"),
])
def test_missing_field_hint_describes_what_to_add(path, hint):
    issues = check_fields({}, TOAST)
    assert next(i.hint for i in issues if i.path == path) == hint


@pytest.mark.parametrize("path,value,hint", [
    ("slots", "2", "write the number without quotes"),
    ("power_w", "900", "write the number without quotes"),
    ("flag", "true", "write true or false without quotes"),
    ("slots", 2.5, "use a whole number without a decimal point"),
    ("model", 7, ""),
    ("model", 2.5, ""),                     # a float in a text field is not a "whole number" problem
    ("flag", 1, ""),
])
def test_type_error_hints(path, value, hint):
    config = {"model": "m", "slots": 2, "power_w": 900, "timer_s": 10, "flag": True}
    (issue,) = check_fields(set_path(config, path, value), TOAST)
    assert issue.hint == hint


def test_unrelated_value_gets_no_suggestion():
    rules = RuleSet("t", "T", {"mode": FieldSpec("string", enum=["toast", "bagel"])})
    (issue,) = check_fields({"mode": "pizza"}, rules)
    assert "did you mean" not in issue.hint


# ---------------------------------------------------------------- small API contracts

def test_issues_and_catalog_entries_are_immutable_and_hashable():
    issue = Issue("E101", Severity.ERROR, "x", "missing")
    assert len({issue, Issue("E101", Severity.ERROR, "x", "missing")}) == 1
    with pytest.raises(dataclasses.FrozenInstanceError):
        issue.code = "E999"
    with pytest.raises(dataclasses.FrozenInstanceError):
        CatalogEntry("1.0.0").min_firmware = "2.0.0"


def test_missing_marker_is_falsy():
    assert not MISSING


def test_passed_is_lenient_by_default():
    assert Report("a", issues=[Issue("W401", Severity.WARNING, "x", "w")]).passed()


def test_device_type_messages_distinguish_missing_from_null():
    from devcheck.validator import Validator
    v = Validator(catalog=None)
    assert v.validate({}).issues[0].message == "device_type is missing"
    assert v.validate({"device_type": None}).issues[0].message == "device_type must be a string"


# ---------------------------------------------------------------- line scanner edge cases

@pytest.mark.parametrize("text,path,line", [
    ('{\n "a": "x\\\\",\n "model": 1\n}', "model", 3),            # escaped backslash right before the quote
    ('{\n "a": "say \\"model\\": no",\n "model": 1\n}', "model", 3),  # a key-like phrase inside a string
    ('{\n "model"\n   : 1\n}', "model", 2),                          # whitespace and a newline before the colon
    ('{\n "x": "model",\n "model": 2\n}', "model", 3),              # the same word as a value is not a key
    ('{\n "x": 1,\n "model":2}', "model", 3),                       # no space after the colon
    ('{\n "x": 1,\n "model" : 2\n}', "model", 3),                   # one space before the colon
    ('{\n "x": 1,\n "a\\"b": 2\n}', 'a"b', 3),                      # a key with an escaped quote in it
])
def test_scanner_finds_keys_not_lookalikes(text, path, line):
    assert locate(text, path) == line


@pytest.mark.parametrize("text", ['{"a', '{"a": "b\\', '"', '{"model"'])
def test_scanner_survives_truncated_text(text):
    assert locate(text, "model") in (1,)
