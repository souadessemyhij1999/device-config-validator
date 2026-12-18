import pytest

from devcheck.rules import UnknownDeviceType, list_device_types, load_rules

DEVICES = ["dishwasher", "fridge_freezer", "oven", "washing_machine"]


def test_the_four_appliances_are_available():
    assert list_device_types() == DEVICES


@pytest.mark.parametrize("device", DEVICES)
def test_rule_files_are_self_consistent(device):
    rules = load_rules(device)
    assert rules.device_type == device
    for path, spec in rules.fields.items():
        assert spec.type in {"string", "integer", "number", "boolean"}, path
        if spec.min is not None and spec.max is not None:
            assert spec.min <= spec.max, path
        if spec.enum is not None:
            assert spec.enum, path


@pytest.mark.parametrize("device", DEVICES)
def test_every_cross_field_rule_points_at_declared_fields(device):
    rules = load_rules(device)
    ids = [r["id"] for r in rules.rules]
    assert len(ids) == len(set(ids)), "rule ids must be unique"
    for rule in rules.rules:
        paths = list(rule.get("when", {})) + list(rule.get("then", {}))
        if "compare" in rule:
            paths += [rule["compare"][0], rule["compare"][2]]
        for p in paths:
            assert p in rules.fields, f"{rule['id']} refers to undeclared field {p}"


def test_unknown_device_type_suggests_the_closest_one():
    with pytest.raises(UnknownDeviceType) as exc:
        load_rules("dish_washer")
    assert exc.value.suggestions[0] == "dishwasher"


def test_rules_are_cached():
    assert load_rules("oven") is load_rules("oven")
