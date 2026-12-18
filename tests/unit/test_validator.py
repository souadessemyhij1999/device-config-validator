from pathlib import Path
from unittest import mock

import pytest

from devcheck.firmware import CatalogUnavailable
from devcheck.paths import MISSING
from devcheck.validator import Validator

VALID = ["washing_machine_de", "washing_machine_us_wool", "dishwasher_de", "oven_fr_steam",
         "oven_uk_pyrolysis", "fridge_freezer_de"]


@pytest.fixture
def validator():
    return Validator()


@pytest.mark.parametrize("name", VALID)
def test_valid_samples_have_no_issues(validator, valid_config, name):
    report = validator.validate(valid_config(name), source=name)
    assert report.issues == []
    assert report.valid and report.device_type


def test_missing_device_type(validator, valid_config):
    report = validator.validate(valid_config("oven_fr_steam", device_type=MISSING))
    assert [i.code for i in report.issues] == ["E010"]


@pytest.mark.parametrize("value", [42, None, ["oven"]])
def test_device_type_must_be_a_string(validator, valid_config, value):
    assert [i.code for i in validator.validate(valid_config("oven_fr_steam", device_type=value)).issues] == ["E010"]


def test_unknown_device_type_suggests_a_known_one(validator, valid_config):
    (issue,) = validator.validate(valid_config("dishwasher_de", device_type="dish_washer")).issues
    assert issue.code == "E011"
    assert "dishwasher" in issue.hint


def test_unknown_device_type_without_a_close_match_lists_all(validator, valid_config):
    (issue,) = validator.validate(valid_config("dishwasher_de", device_type="robot_mower")).issues
    assert "oven" in issue.hint and "washing_machine" in issue.hint


def test_field_rule_and_system_problems_are_all_reported_together(validator, valid_config):
    config = valid_config("washing_machine_de", **{
        "drum_capacity_kg": 4,                 # E201 (the steam rule on the same field stays quiet)
        "heater_power_w": 2400,                # E303 over budget
        "market": "US",                        # E302 x2: 230 V / 50 Hz are not US
    })
    codes = sorted(i.code for i in validator.validate(config).issues)
    assert codes == ["E201", "E302", "E302", "E303"]


def test_validator_uses_the_injected_catalog(valid_config):
    catalog = mock.Mock()
    catalog.lookup.side_effect = CatalogUnavailable("offline")
    report = Validator(catalog=catalog).validate(valid_config("oven_fr_steam"))
    assert [i.code for i in report.issues] == ["W501"]
    assert report.valid                       # a warning does not fail the file ...
    assert not report.passed(strict=True)     # ... unless the run is strict


def test_validator_can_run_without_a_catalog(valid_config):
    report = Validator(catalog=None).validate(valid_config("dishwasher_de", firmware="2.0.1",
                                                          **{"features.auto_door_open": False}))
    assert report.issues == []                # 2.0.1 is recalled, but nobody asked the catalog


def test_validate_does_not_modify_the_input(validator, valid_config):
    config = valid_config("oven_uk_pyrolysis")
    before = repr(config)
    validator.validate(config)
    assert repr(config) == before


def test_validate_file_reads_and_validates(validator, samples_dir):
    report = validator.validate_file(samples_dir / "valid" / "oven_fr_steam.json")
    assert report.valid and report.source.endswith("oven_fr_steam.json")


def test_validate_file_on_broken_json_reports_e001(validator, samples_dir):
    report = validator.validate_file(samples_dir / "invalid" / "broken_syntax.json")
    assert [i.code for i in report.issues] == ["E001"]
    assert report.device_type == ""


def test_validate_paths_expands_directories_in_a_stable_order(validator, samples_dir):
    reports = validator.validate_paths([samples_dir / "valid"])
    names = [Path(r.source).name for r in reports]
    assert names == sorted(names) and len(names) == 6


def test_validate_paths_reports_a_missing_path(validator, tmp_path):
    (report,) = validator.validate_paths([tmp_path / "nowhere.json"])
    assert report.issues[0].code == "E003"


@pytest.mark.parametrize("name,changes,expected", [
    # 2000 rpm is above the machine's 1600 limit; the wool rule (max 800) would say the same thing again
    ("washing_machine_us_wool", {"program.spin_rpm": 2000}, ["E202"]),
    # a 3 kg drum is below the 5 kg minimum; the steam rule (drum >= 8) is about the same field
    ("washing_machine_de", {"drum_capacity_kg": 3}, ["E201"]),
    # salt_enabled is missing; 'hard water needs salt' must not also complain that it is not true
    ("dishwasher_de", {"water.hardness_dh": 20, "water.salt_enabled": MISSING}, ["E101"]),
    # a rating below the 250 deg C minimum is reported once, not again by the target <= rating comparison
    ("oven_uk_pyrolysis", {"max_temperature_c": 200, "mode.name": "fan", "mode.target_temperature_c": 230,
                           "door_lock": False}, ["E201"]),
])
def test_one_mistake_is_reported_once(validator, valid_config, name, changes, expected):
    report = validator.validate(valid_config(name, **changes))
    assert sorted(i.code for i in report.issues) == expected


def test_rules_still_fire_when_the_field_itself_is_fine(validator, valid_config):
    report = validator.validate(valid_config("washing_machine_us_wool", **{"program.spin_rpm": 1200}))
    assert [i.code for i in report.issues] == ["E301"]


def test_a_rule_is_not_triggered_by_a_value_that_is_itself_invalid(validator, valid_config):
    # 80 dH is above the 50 dH limit; it must not also trigger "hard water needs salt"
    config = valid_config("dishwasher_de", **{"water.hardness_dh": 80, "water.salt_enabled": False})
    assert [i.code for i in validator.validate(config).issues] == ["E202"]
