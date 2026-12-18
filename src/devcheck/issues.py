"""What the validator reports: issues with a stable code, a location and a hint."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Issue:
    code: str
    severity: Severity
    path: str
    message: str
    hint: str = ""
    rule: str = ""

    def to_dict(self) -> dict:
        return {"code": self.code, "severity": self.severity.value, "path": self.path,
                "message": self.message, "hint": self.hint, "rule": self.rule}


@dataclass
class Report:
    source: str
    device_type: str = ""
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity is Severity.ERROR]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity is Severity.WARNING]

    @property
    def valid(self) -> bool:
        return not self.errors

    def passed(self, strict: bool = False) -> bool:
        return self.valid and not (strict and self.warnings)

    def sorted_issues(self) -> list[Issue]:
        return sorted(self.issues, key=lambda i: (i.severity is not Severity.ERROR, i.path, i.code))

    def to_dict(self) -> dict:
        return {"source": self.source, "device_type": self.device_type, "valid": self.valid,
                "errors": len(self.errors), "warnings": len(self.warnings),
                "issues": [i.to_dict() for i in self.sorted_issues()]}
