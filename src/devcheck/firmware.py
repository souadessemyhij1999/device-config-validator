"""Firmware versions and the catalog of supported builds.

The catalog answers one question per model: what is the oldest supported firmware, and which builds were
withdrawn. In a real plant it would sit behind a service; here it is a JSON file, and anything with a
`lookup(model)` method can stand in for it (the tests use mocks to simulate an unreachable service).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Protocol, runtime_checkable

_SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def parse_version(text) -> tuple[int, int, int] | None:
    if not isinstance(text, str):
        return None
    m = _SEMVER.match(text)
    return tuple(int(x) for x in m.groups()) if m else None


@dataclass(frozen=True)
class CatalogEntry:
    min_firmware: str
    recalled: tuple[str, ...] = ()


class CatalogUnavailable(RuntimeError):
    """The catalog could not be consulted (file missing, corrupt, service down)."""


@runtime_checkable
class FirmwareCatalog(Protocol):
    def lookup(self, model: str) -> CatalogEntry | None: ...


class JsonCatalog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._models: dict | None = None

    @classmethod
    def default(cls) -> JsonCatalog:
        return cls(Path(str(files("devcheck").joinpath("data", "firmware_catalog.json"))))

    def _load(self) -> dict:
        if self._models is None:
            try:
                self._models = json.loads(self.path.read_text(encoding="utf-8"))["models"]
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise CatalogUnavailable(f"cannot read firmware catalog {self.path.name}: "
                                         f"{exc.__class__.__name__}") from exc
        return self._models

    def lookup(self, model: str) -> CatalogEntry | None:
        raw = self._load().get(model)
        if raw is None:
            return None
        return CatalogEntry(raw["min_firmware"], tuple(raw.get("recalled", ())))
