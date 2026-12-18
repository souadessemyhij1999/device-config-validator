"""Read a config file. Every way it can go wrong becomes an Issue, never an exception."""
from __future__ import annotations

import json
from pathlib import Path

from .issues import Issue, Severity


def load_config(path: str | Path) -> tuple[dict | None, list[Issue]]:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return None, [Issue("E003", Severity.ERROR, "", f"cannot read file: {exc.__class__.__name__}",
                            hint="check the path and that the file is UTF-8 text")]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, [Issue("E001", Severity.ERROR, "",
                            f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}",
                            hint="look for a missing or extra comma, quote or bracket just before that spot")]
    if not isinstance(data, dict):
        return None, [Issue("E002", Severity.ERROR, "", f"the top level must be a JSON object, not {_kind(data)}",
                            hint='wrap the settings in { ... } with a "device_type" key')]
    return data, []


def _kind(value) -> str:
    return {list: "an array", str: "a string", bool: "a boolean", type(None): "null"}.get(
        type(value), "a number")
