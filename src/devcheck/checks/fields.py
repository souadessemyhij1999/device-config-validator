"""Per-field checks: present when required, the right type, inside its limits, one of the allowed values."""
from __future__ import annotations

import difflib
import re

from ..issues import Issue, Severity
from ..paths import MISSING, get_path, leaf_paths
from ..rules import FieldSpec, RuleSet

RESERVED = {"device_type"}


def type_ok(value, expected: str) -> bool:
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":                       # True is an int in Python, but not in a config file
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    raise ValueError(f"unknown field type {expected!r}")


def typed_value(config: dict, rules: RuleSet, path: str):
    """The value at path if it is present and has its declared type, otherwise MISSING.

    Rules and system checks only reason about values that passed their own field check: a wrongly typed value
    has already been reported once (E102) and must not crash a comparison or be reported a second time."""
    value = get_path(config, path)
    spec = rules.fields.get(path)
    if value is MISSING or (spec is not None and not type_ok(value, spec.type)):
        return MISSING
    return value


def valid_value(config: dict, rules: RuleSet, path: str):
    """The value at path if it passes every check of its own field (type, limits, allowed values, format),
    otherwise MISSING. Cross-field rules and system checks use this so that one mistake is reported once:
    a 2000 rpm spin is 'above the maximum', not also 'too fast for wool'."""
    value = typed_value(config, rules, path)
    spec = rules.fields.get(path)
    if value is MISSING or (spec is not None and check_value(path, value, spec)):
        return MISSING
    return value


def fmt(value, unit: str = "") -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value} {unit}".strip()


def check_value(path: str, value, spec: FieldSpec) -> list[Issue]:
    """Type, limits, allowed values and pattern for one present value. Stops at the first type problem:
    a string where a number belongs is one mistake, not also an out-of-range one."""
    if not type_ok(value, spec.type):
        return [Issue("E102", Severity.ERROR, path,
                      f"expected {_article(spec.type)}, got {_describe(value)}",
                      hint=_type_hint(value, spec.type))]
    out = []
    if spec.min is not None and value < spec.min:
        out.append(Issue("E201", Severity.ERROR, path, f"{fmt(value, spec.unit)} is below the minimum of "
                         f"{fmt(spec.min, spec.unit)}", hint=f"allowed range: {_range(spec)}"))
    if spec.max is not None and value > spec.max:
        out.append(Issue("E202", Severity.ERROR, path, f"{fmt(value, spec.unit)} is above the maximum of "
                         f"{fmt(spec.max, spec.unit)}", hint=f"allowed range: {_range(spec)}"))
    if spec.enum is not None and value not in spec.enum:
        options = ", ".join(repr(o) for o in spec.enum)
        hint = f"allowed: {options}"
        close = difflib.get_close_matches(str(value), [str(o) for o in spec.enum], n=1, cutoff=0.6)
        if close:
            hint = f"did you mean {close[0]!r}? " + hint
        out.append(Issue("E203", Severity.ERROR, path, f"{value!r} is not an allowed value", hint=hint))
    if spec.pattern is not None and not re.fullmatch(spec.pattern, value):
        example = f" ({spec.description})" if spec.description else ""
        out.append(Issue("E103", Severity.ERROR, path, f"{value!r} does not have the expected format{example}",
                         hint=f"must match {spec.pattern}"))
    return out


def check_fields(config: dict, rules: RuleSet) -> list[Issue]:
    issues: list[Issue] = []
    for path, spec in rules.fields.items():
        value = get_path(config, path)
        if value is MISSING:
            if spec.required:
                issues.append(Issue("E101", Severity.ERROR, path, "required field is missing",
                                    hint=f"add {path} ({spec.type}{', ' + _range(spec) if _has_range(spec) else ''})"))
            continue
        issues += check_value(path, value, spec)
    for path in leaf_paths(config):
        if path in rules.fields or path in RESERVED:
            continue
        if any(path.startswith(f + ".") for f in rules.fields):
            continue                                # a value nested under a field: reported as a type error
        close = difflib.get_close_matches(path, list(rules.fields), n=1, cutoff=0.75)
        hint = f"did you mean {close[0]!r}?" if close else "remove it, or add it to the rule file"
        issues.append(Issue("W401", Severity.WARNING, path, "unknown field, ignored", hint=hint))
    return issues


def _has_range(spec: FieldSpec) -> bool:
    return spec.min is not None or spec.max is not None


def _range(spec: FieldSpec) -> str:
    lo = fmt(spec.min) if spec.min is not None else "-inf"
    hi = fmt(spec.max) if spec.max is not None else "inf"
    return f"{lo} to {hi} {spec.unit}".strip()


def _article(t: str) -> str:
    return {"integer": "an integer", "number": "a number", "boolean": "true or false", "string": "a string"}[t]


def _describe(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return f"the boolean {str(value).lower()}"
    if isinstance(value, dict):
        return "an object"
    if isinstance(value, list):
        return "an array"
    if isinstance(value, str):
        return f"the string {value!r}"
    return f"the number {value}"


def _type_hint(value, expected: str) -> str:
    if isinstance(value, str) and expected in {"integer", "number"}:
        return "write the number without quotes"
    if isinstance(value, str) and expected == "boolean":
        return "write true or false without quotes"
    if isinstance(value, float) and expected == "integer":
        return "use a whole number without a decimal point"
    return ""
