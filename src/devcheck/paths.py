"""Dotted paths into nested config objects: "program.spin_rpm"."""
from __future__ import annotations

import copy
from typing import Any


class _Missing:
    def __repr__(self) -> str:
        return "MISSING"

    def __bool__(self) -> bool:
        return False


MISSING: Any = _Missing()


def get_path(config: dict, path: str) -> Any:
    node: Any = config
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            return MISSING
        node = node[key]
    return node


def leaf_paths(config: dict, prefix: str = "") -> list[str]:
    out = []
    for key, value in config.items():
        p = f"{prefix}{key}"
        if isinstance(value, dict):
            out += leaf_paths(value, p + ".")
        else:
            out.append(p)
    return out


def set_path(config: dict, path: str, value: Any) -> dict:
    """A deep copy of config with path set to value (or removed, for MISSING)."""
    out = copy.deepcopy(config)
    node = out
    *parents, last = path.split(".")
    for key in parents:
        if not isinstance(node.get(key), dict):
            node[key] = {}
        node = node[key]
    if value is MISSING:
        node.pop(last, None)
    else:
        node[last] = value
    return out
