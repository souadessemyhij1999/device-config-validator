"""Run every check on a config and collect the result in a Report."""
from __future__ import annotations

from pathlib import Path

from .checks.crossfield import check_rules
from .checks.fields import check_fields
from .checks.system import run_system_checks
from .firmware import FirmwareCatalog, JsonCatalog
from .issues import Issue, Report, Severity
from .loader import load_config
from .rules import UnknownDeviceType, list_device_types, load_rules

_DEFAULT = object()


class Validator:
    def __init__(self, catalog: FirmwareCatalog | None = _DEFAULT):    # type: ignore[assignment]
        self.catalog = JsonCatalog.default() if catalog is _DEFAULT else catalog

    def validate(self, config: dict, source: str = "<config>") -> Report:
        report = Report(source=source)
        device = config.get("device_type")
        if not isinstance(device, str):
            report.issues.append(Issue(
                "E010", Severity.ERROR, "device_type",
                "device_type is missing" if device is None and "device_type" not in config
                else "device_type must be a string",
                hint="known types: " + ", ".join(list_device_types())))
            return report
        try:
            rules = load_rules(device)
        except UnknownDeviceType as exc:
            hint = (f"did you mean {exc.suggestions[0]!r}?" if exc.suggestions
                    else "known types: " + ", ".join(list_device_types()))
            report.issues.append(Issue("E011", Severity.ERROR, "device_type", f"unknown device type {device!r}",
                                       hint=hint))
            return report
        report.device_type = device
        report.issues += check_fields(config, rules)
        report.issues += check_rules(config, rules)
        report.issues += run_system_checks(config, rules, self.catalog)
        return report

    def validate_file(self, path: str | Path) -> Report:
        config, issues = load_config(path)
        if config is None:
            return Report(source=str(path), issues=issues)
        return self.validate(config, source=str(path))

    def validate_paths(self, paths) -> list[Report]:
        files: list[Path] = []
        for p in map(Path, paths):
            if p.is_dir():
                files += sorted(f for f in p.rglob("*.json"))
            else:
                files.append(p)
        return [self.validate_file(f) for f in files]
