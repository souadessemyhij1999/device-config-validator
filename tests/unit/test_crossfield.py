"""Cross-field rules: 'when these conditions hold, then these constraints apply'."""
import pytest

from devcheck.checks.crossfield import check_rules, condition_holds
from devcheck.paths import MISSING, set_path
from devcheck.rules import FieldSpec, RuleSet

FIELDS = {
    "program": FieldSpec("string"), "temp_c": FieldSpec("integer"), "rpm": FieldSpec("integer"),
    "steam": FieldSpec("boolean"), "tank_ml": FieldSpec("integer"), "limit_c": FieldSpec("integer"),
    "door_lock": FieldSpec("boolean"),
}


def rules(*rs):
    return RuleSet("demo", "Demo", FIELDS, list(rs))


WOOL = {"id": "R1", "when": {"program": {"in": ["wool", "silk"]}},
        "then": {"rpm": {"max": 800}, "temp_c": {"max": 40}}, "message": "wool is washed gently"}
BASE = {"program": "wool", "temp_c": 30, "rpm": 600, "steam": False, "tank_ml": 0, "limit_c": 250}


def run(config, *rs):
    return check_rules(config, rules(*rs))


@pytest.mark.parametrize("op,expected,value,holds", [
    ("eq", "wool", "wool", True), ("eq", "wool", "cotton", False),
    ("ne", True, False, True), ("ne", True, True, False),
    ("in", ["a", "b"], "b", True), ("in", ["a", "b"], "c", False),
    ("not_in", ["a"], "b", True),
    ("gt", 7, 7.1, True), ("gt", 7, 7, False),
    ("ge", 7, 7, True), ("lt", 0, -1, True), ("le", 0, 0, True), ("le", 0, 0.5, False),
])
def test_condition_operators(op, expected, value, holds):
    assert condition_holds({op: expected}, value) is holds


def test_condition_on_a_missing_field_does_not_hold():
    assert condition_holds({"eq": True}, MISSING) is False


def test_present_operator():
    assert condition_holds({"present": True}, 0) is True
    assert condition_holds({"present": True}, MISSING) is False


def test_rule_that_does_not_apply_reports_nothing():
    assert run(set_path(BASE, "program", "cotton") | {"rpm": 1400}, WOOL) == []


def test_satisfied_rule_reports_nothing():
    assert run(BASE, WOOL) == []


def test_violated_rule_points_at_the_offending_field():
    issues = run(set_path(BASE, "rpm", 1200), WOOL)
    assert [(i.code, i.path, i.rule) for i in issues] == [("E301", "rpm", "R1")]
    assert "wool is washed gently" in issues[0].message
    assert "800" in issues[0].hint


def test_each_violated_constraint_is_its_own_issue():
    config = set_path(set_path(BASE, "rpm", 1200), "temp_c", 60)
    assert sorted(i.path for i in run(config, WOOL)) == ["rpm", "temp_c"]


def test_boundary_of_a_rule_constraint_is_allowed():
    assert run(set_path(BASE, "rpm", 800), WOOL) == []


@pytest.mark.parametrize("constraint,value,ok", [
    ({"eq": True}, True, True), ({"eq": True}, False, False),
    ({"ne": True}, False, True), ({"ne": True}, True, False), ({"ne": True}, MISSING, True),
    ({"min": 500}, 500, True), ({"min": 500}, 499, False),
    ({"in": [1, 2]}, 3, False),
    ({"required": True}, MISSING, False), ({"required": True}, 0, True),
    ({"forbidden": True}, MISSING, True), ({"forbidden": True}, 5, False),
])
def test_then_constraints(constraint, value, ok):
    target = "door_lock" if isinstance(value, bool) else "tank_ml"     # each value goes to a field of its type
    rule = {"id": "R2", "when": {"steam": {"eq": True}}, "then": {target: constraint}}
    config = set_path(set_path(BASE, "steam", True), target, value)
    assert (run(config, rule) == []) is ok


def test_min_on_a_missing_field_is_not_reported_by_the_rule():
    # absence is the field check's job (or the rule's 'required'); min/max only judge values that exist
    rule = {"id": "R3", "when": {"steam": {"eq": True}}, "then": {"tank_ml": {"min": 500}}}
    assert run(set_path(set_path(BASE, "steam", True), "tank_ml", MISSING), rule) == []


def test_constraint_on_a_wrongly_typed_value_is_skipped():
    # "1200" is already an E102; comparing it with 800 would crash or double-report
    assert run(set_path(BASE, "rpm", "1200"), WOOL) == []


@pytest.mark.parametrize("left,op,right,ok", [
    (200, "<=", 250, True), (250, "<=", 250, True), (260, "<=", 250, False),
    (260, ">", 250, True), (1, "==", 1, True), (1, "!=", 1, False),
])
def test_compare_rule(left, op, right, ok):
    rule = {"id": "C1", "compare": ["temp_c", op, "limit_c"], "message": "too hot for this oven"}
    config = set_path(set_path(BASE, "temp_c", left), "limit_c", right)
    issues = run(config, rule)
    assert (issues == []) is ok
    if not ok:
        assert issues[0].path == "temp_c" and issues[0].code == "E301"


def test_compare_skips_when_a_side_is_missing():
    rule = {"id": "C1", "compare": ["temp_c", "<=", "limit_c"]}
    assert run(set_path(BASE, "limit_c", MISSING), rule) == []


def test_unknown_operator_is_a_rule_file_bug_and_fails_loudly():
    rule = {"id": "BAD", "when": {"rpm": {"about": 5}}, "then": {}}
    with pytest.raises(ValueError, match="BAD"):
        run(BASE, rule)


def test_condition_against_a_value_of_another_type_does_not_hold():
    assert condition_holds({"gt": 7}, "abc") is False          # "abc" > 7 would raise in Python


def test_not_in_constraint():
    rule = {"id": "R4", "when": {"steam": {"eq": True}}, "then": {"program": {"not_in": ["quick"]}}}
    config = set_path(BASE, "steam", True)
    assert run(set_path(config, "program", "wool"), rule) == []
    assert [i.code for i in run(set_path(config, "program", "quick"), rule)] == ["E301"]


def test_unknown_comparison_in_a_rule_file_fails_loudly():
    with pytest.raises(ValueError, match="C9"):
        run(BASE, {"id": "C9", "compare": ["temp_c", "=<", "limit_c"]})


def test_unknown_then_constraint_fails_loudly():
    with pytest.raises(ValueError, match="R9"):
        run(set_path(BASE, "steam", True), {"id": "R9", "when": {"steam": {"eq": True}},
                                            "then": {"tank_ml": {"atleast": 5}}})
