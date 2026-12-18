"""Rule sets: what a valid configuration looks like for each kind of appliance.

The rules live in JSON files next to this module (src/devcheck/rules/*.json), one per device type, so adding
or changing a limit is a data change that a reviewer can read without reading code.
"""
from __future__ import annotations

import difflib
import json
from dataclasses import dataclass, field
from functools import lru_cache
from importlib.resources import files
from typing import Any


@dataclass(frozen=True)
class FieldSpec:
    type: str
    required: bool = False
    min: float | None = None
    max: float | None = None
    enum: list | None = None
    pattern: str | None = None
    unit: str = ""
    description: str = ""


@dataclass
class RuleSet:
    device_type: str
    title: str
    fields: dict[str, FieldSpec]
    rules: list[dict] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    extras: dict[str, Any] = field(default_factory=dict)


class UnknownDeviceType(KeyError):
    def __init__(self, name: str, suggestions: list[str]):
        super().__init__(name)
        self.name = name
        self.suggestions = suggestions


def _rules_dir():
    return files("devcheck").joinpath("rules")


def list_device_types() -> list[str]:
    return sorted(p.name[:-5] for p in _rules_dir().iterdir() if p.name.endswith(".json"))


@lru_cache(maxsize=None)
def load_rules(device_type: str) -> RuleSet:
    known = list_device_types()
    if device_type not in known:
        raise UnknownDeviceType(device_type, difflib.get_close_matches(device_type, known, n=3, cutoff=0.5))
    raw = json.loads(_rules_dir().joinpath(f"{device_type}.json").read_text(encoding="utf-8"))
    fields = {path: FieldSpec(**spec) for path, spec in raw["fields"].items()}
    extras = {k: v for k, v in raw.items() if k not in {"device_type", "title", "fields", "rules", "checks"}}
    return RuleSet(raw["device_type"], raw["title"], fields, raw.get("rules", []), raw.get("checks", []), extras)
