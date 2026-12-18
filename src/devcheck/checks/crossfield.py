"""Cross-field rules from the rule files.

    {"id": "WM-R01", "when": {"program.name": {"in": ["wool", "delicates"]}},
     "then": {"program.spin_rpm": {"max": 800}}, "message": "..."}

A rule applies when all of its `when` conditions hold (a condition on a missing field never holds). Each `then`
constraint that fails becomes one E301 issue on that field. `compare` relates two fields to each other.

Values that failed their own field check are skipped here, and so are required fields that are missing: the
field check already reported them. Comparing "1200" with 800 would crash, and flagging a 2000 rpm spin both as
"above the maximum" and as "too fast for wool" would report one mistake twice.
"""
from __future__ import annotations

import operator

from ..issues import Issue, Severity
from ..paths import MISSING, get_path
from ..rules import RuleSet
from .fields import fmt, valid_value

CONDITIONS = {
    "eq": lambda v, x: v == x,
    "ne": lambda v, x: v != x,
    "in": lambda v, x: v in x,
    "not_in": lambda v, x: v not in x,
    "gt": lambda v, x: v > x,
    "ge": lambda v, x: v >= x,
    "lt": lambda v, x: v < x,
    "le": lambda v, x: v <= x,
    "present": lambda v, x: True,
}
COMPARE = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
           "==": operator.eq, "!=": operator.ne}


def condition_holds(condition: dict, value) -> bool:
    if value is MISSING:
        return False
    for op, expected in condition.items():
        if op not in CONDITIONS:
            raise ValueError(f"unknown condition operator {op!r}")
        try:
            if not CONDITIONS[op](value, expected):
                return False
        except TypeError:                     # e.g. "abc" > 7: a wrongly typed value never satisfies a condition
            return False
    return True


def _violation(constraint: dict, value) -> str | None:
    """None if value meets every part of constraint, otherwise what is wrong, in words."""
    for op, limit in constraint.items():
        if op == "required":
            if limit and value is MISSING:
                return "must be set"
        elif op == "forbidden":
            if limit and value is not MISSING:
                return "must not be set"
        elif op == "eq":
            if value is MISSING or value != limit:
                return f"must be {_show(limit)}" + ("" if value is MISSING else f", not {_show(value)}")
        elif op == "in":
            if value is MISSING or value not in limit:
                return "must be one of " + ", ".join(_show(x) for x in limit)
        elif op == "ne":
            if value is not MISSING and value == limit:
                return f"must not be {_show(limit)}"
        elif op == "not_in":
            if value is not MISSING and value in limit:
                return f"must not be {_show(value)}"
        elif op == "min":
            if value is not MISSING and value < limit:
                return f"must be at least {fmt(limit)}, not {fmt(value)}"
        elif op == "max":
            if value is not MISSING and value > limit:
                return f"must be at most {fmt(limit)}, not {fmt(value)}"
        else:
            raise ValueError(f"unknown constraint {op!r}")
    return None


def check_rules(config: dict, rules: RuleSet) -> list[Issue]:
    issues: list[Issue] = []
    for rule in rules.rules:
        rid = rule.get("id", "?")
        try:
            # conditions only see values that passed their own field check: an out-of-range hardness of 80 dH
            # is reported once, as E202, and does not also trigger "hard water needs salt"
            if not all(condition_holds(cond, _condition_value(config, rules, path))
                       for path, cond in rule.get("when", {}).items()):
                continue
            for path, constraint in rule.get("then", {}).items():
                value = get_path(config, path)
                spec = rules.fields.get(path)
                if value is not MISSING and valid_value(config, rules, path) is MISSING:
                    continue                              # the field check already reported this value
                if value is MISSING and spec is not None and spec.required:
                    continue                              # already an E101
                problem = _violation(constraint, value)
                if problem:
                    issues.append(Issue("E301", Severity.ERROR, path, rule.get("message", f"rule {rid} violated"),
                                        hint=f"{path} {problem} (rule {rid})", rule=rid))
            if "compare" in rule:
                issues += _compare(config, rules, rule, rid)
        except ValueError as exc:
            raise ValueError(f"rule {rid}: {exc}") from exc
    return issues


def _condition_value(config: dict, rules: RuleSet, path: str):
    return valid_value(config, rules, path) if path in rules.fields else get_path(config, path)


def _compare(config, rules, rule, rid) -> list[Issue]:
    left, op, right = rule["compare"]
    a, b = valid_value(config, rules, left), valid_value(config, rules, right)
    if a is MISSING or b is MISSING:
        return []
    if op not in COMPARE:
        raise ValueError(f"unknown comparison {op!r}")
    if COMPARE[op](a, b):
        return []
    return [Issue("E301", Severity.ERROR, left, rule.get("message", f"rule {rid} violated"),
                  hint=f"{left} ({fmt(a)}) must be {op} {right} ({fmt(b)}) (rule {rid})", rule=rid)]


def _show(v) -> str:
    if isinstance(v, bool):
        return str(v).lower()
    return repr(v) if isinstance(v, str) else fmt(v)
