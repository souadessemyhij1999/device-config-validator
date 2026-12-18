"""Checks that need code rather than rule-file data: market vs supply, power budget, firmware."""
from unittest import mock

import pytest

from devcheck.checks.system import SYSTEM_CHECKS, run_system_checks
from devcheck.firmware import CatalogEntry, CatalogUnavailable
from devcheck.paths import set_path
from devcheck.rules import list_device_types, load_rules

RULES = load_rules("washing_machine")
GOOD = {
    "device_type": "washing_machine", "model": "WM-8A", "firmware": "3.2.0", "market": "DE",
    "electrical": {"voltage_v": 230, "frequency_hz": 50, "max_current_a": 10},
    "heater_power_w": 2000, "drum_capacity_kg": 8,
    "program": {"name": "cotton", "temperature_c": 60, "spin_rpm": 1400, "duration_min": 180},
    "features": {"steam": True, "delay_start_h": 0, "child_lock": True},
}


@pytest.fixture
def catalog():
    cat = mock.Mock()
    cat.lookup.return_value = CatalogEntry(min_firmware="2.4.0", recalled=("3.1.0",))
    return cat


def codes(config, catalog):
    return [i.code for i in run_system_checks(config, RULES, catalog)]


def test_good_config_passes_all_system_checks(catalog):
    assert codes(GOOD, catalog) == []


@pytest.mark.parametrize("device", list_device_types())
def test_every_check_named_in_a_rule_file_exists(device):
    for name in load_rules(device).checks:
        assert name in SYSTEM_CHECKS


@pytest.mark.parametrize("market,volts,hz,ok", [
    ("DE", 230, 50, True), ("UK", 240, 50, True), ("US", 120, 60, True),
    ("US", 230, 50, False), ("DE", 120, 60, False), ("DE", 230, 60, False), ("US", 120, 50, False),
])
def test_market_must_match_voltage_and_frequency(catalog, market, volts, hz, ok):
    config = set_path(set_path(set_path(GOOD, "market", market), "electrical.voltage_v", volts),
                      "electrical.frequency_hz", hz)
    # 120 V x 10 A cannot carry a 2 kW heater: give the US cases a heater that fits so only the market is tested
    config = set_path(config, "heater_power_w", 800)
    assert ("E302" not in codes(config, catalog)) is ok


def test_power_budget_counts_heater_plus_base_load(catalog):
    # 230 V x 10 A = 2300 W; washing machine base load (motor, pump) is 300 W -> heater may use 2000 W
    assert "E303" not in codes(set_path(GOOD, "heater_power_w", 2000), catalog)
    issues = run_system_checks(set_path(GOOD, "heater_power_w", 2001), RULES, catalog)
    (issue,) = [i for i in issues if i.code == "E303"]
    assert issue.path == "heater_power_w"
    assert "2300" in issue.message and "2301" in issue.message


def test_feature_needs_minimum_firmware(catalog):
    issues = run_system_checks(set_path(GOOD, "firmware", "2.9.9"), RULES, catalog)   # steam needs 3.0.0
    assert [(i.code, i.path) for i in issues] == [("E304", "features.steam")]


def test_feature_switched_off_needs_no_firmware(catalog):
    config = set_path(set_path(GOOD, "firmware", "2.9.9"), "features.steam", False)
    assert codes(config, catalog) == []


def test_firmware_below_catalog_minimum(catalog):
    config = set_path(set_path(GOOD, "firmware", "2.3.0"), "features.steam", False)
    assert codes(config, catalog) == ["E305"]


def test_recalled_firmware_is_rejected(catalog):
    assert codes(set_path(GOOD, "firmware", "3.1.0"), catalog) == ["E305"]


def test_catalog_is_asked_about_the_right_model(catalog):
    run_system_checks(GOOD, RULES, catalog)
    catalog.lookup.assert_called_once_with("WM-8A")


def test_unreachable_catalog_is_a_warning_not_a_crash(catalog):
    catalog.lookup.side_effect = CatalogUnavailable("update server timed out")
    issues = run_system_checks(GOOD, RULES, catalog)
    assert [(i.code, i.severity.value) for i in issues] == [("W501", "warning")]
    assert "timed out" in issues[0].message


def test_model_unknown_to_the_catalog_is_a_warning(catalog):
    catalog.lookup.return_value = None
    assert codes(GOOD, catalog) == ["W502"]


def test_no_catalog_means_no_catalog_check():
    assert codes(GOOD, None) == []


@pytest.mark.parametrize("path,value", [
    ("electrical.voltage_v", "230"), ("electrical.max_current_a", None), ("heater_power_w", "lots"),
    ("firmware", "three"), ("market", 49),
])
def test_system_checks_skip_inputs_that_already_failed_field_checks(catalog, path, value):
    # the field check reports these; system checks must neither crash nor add a second complaint
    issues = run_system_checks(set_path(GOOD, path, value), RULES, catalog)
    assert all(i.code not in {"E302", "E303", "E304", "E305"} for i in issues)


def test_malformed_model_code_is_not_looked_up_in_the_catalog(catalog):
    # 'wm-8a' is already an E103 (wrong format); asking the catalog would add a second, misleading W502
    catalog.lookup.return_value = None
    assert codes(set_path(GOOD, "model", "wm-8a"), catalog) == []
    catalog.lookup.assert_not_called()
