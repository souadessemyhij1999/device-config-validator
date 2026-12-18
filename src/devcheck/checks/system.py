"""Checks that need a little code: does the supply match the market, does the heater fit on the fuse, is the
firmware new enough for the enabled features and still supported.

Each check only looks at inputs that passed their own field checks; a malformed voltage is reported once, as
E102, and does not also produce a power-budget error.
"""
from __future__ import annotations

from collections.abc import Callable

from ..firmware import CatalogUnavailable, FirmwareCatalog, parse_version
from ..issues import Issue, Severity
from ..paths import MISSING, get_path
from ..rules import RuleSet
from .fields import fmt, type_ok

# supply voltage range and frequency per market
MARKETS = {
    "DE": ((220, 240), 50), "FR": ((220, 240), 50), "UK": ((220, 240), 50), "US": ((110, 127), 60),
}


def _good(config: dict, rules: RuleSet, path: str):
    """The value at path if it exists and has the declared type, otherwise MISSING."""
    value = get_path(config, path)
    spec = rules.fields.get(path)
    if value is MISSING or (spec is not None and not type_ok(value, spec.type)):
        return MISSING
    return value


def market_electrical(config, rules, catalog) -> list[Issue]:
    market = _good(config, rules, "market")
    if market not in MARKETS:
        return []
    (lo, hi), hz = MARKETS[market]
    out = []
    volts = _good(config, rules, "electrical.voltage_v")
    if volts is not MISSING and not lo <= volts <= hi:
        out.append(Issue("E302", Severity.ERROR, "electrical.voltage_v",
                         f"{fmt(volts, 'V')} does not match the {market} supply ({lo} to {hi} V)",
                         hint=f"use a {market} variant rated {lo} to {hi} V, or change the market"))
    freq = _good(config, rules, "electrical.frequency_hz")
    if freq is not MISSING and freq != hz:
        out.append(Issue("E302", Severity.ERROR, "electrical.frequency_hz",
                         f"{freq} Hz does not match the {market} grid ({hz} Hz)",
                         hint=f"set frequency_hz to {hz} for {market}"))
    return out


def power_budget(config, rules, catalog) -> list[Issue]:
    volts = _good(config, rules, "electrical.voltage_v")
    amps = _good(config, rules, "electrical.max_current_a")
    heater = _good(config, rules, "heater_power_w")
    if MISSING in (volts, amps, heater):
        return []
    available = volts * amps
    base = rules.extras.get("base_load_w", 0)
    need = heater + base
    if need <= available:
        return []
    return [Issue("E303", Severity.ERROR, "heater_power_w",
                  f"heater {fmt(heater, 'W')} plus {fmt(base, 'W')} base load needs {fmt(need, 'W')}, "
                  f"but {fmt(volts, 'V')} x {fmt(amps, 'A')} only supplies {fmt(available, 'W')}",
                  hint=f"keep the heater at or below {fmt(available - base, 'W')}, or raise max_current_a")]


def firmware_features(config, rules, catalog) -> list[Issue]:
    version = parse_version(_good(config, rules, "firmware"))
    if version is None:
        return []
    out = []
    for path, needed in rules.extras.get("firmware_features", {}).items():
        if _good(config, rules, path) is True and version < parse_version(needed):
            out.append(Issue("E304", Severity.ERROR, path,
                             f"{path} needs firmware {needed} or newer, this unit has {config['firmware']}",
                             hint=f"update the firmware to {needed}+ or switch the feature off"))
    return out


def firmware_catalog(config, rules, catalog: FirmwareCatalog | None) -> list[Issue]:
    if catalog is None:
        return []
    model = _good(config, rules, "model")
    firmware = _good(config, rules, "firmware")
    version = parse_version(firmware)
    if model is MISSING or version is None:
        return []
    try:
        entry = catalog.lookup(model)
    except CatalogUnavailable as exc:
        return [Issue("W501", Severity.WARNING, "firmware", f"firmware not verified: {exc}",
                      hint="re-run when the catalog is reachable, or pass --catalog with a local copy")]
    if entry is None:
        return [Issue("W502", Severity.WARNING, "model", f"model {model} is not in the firmware catalog",
                      hint="check the model code, or add the model to the catalog")]
    if firmware in entry.recalled:
        return [Issue("E305", Severity.ERROR, "firmware", f"firmware {firmware} was withdrawn for {model}",
                      hint="install a newer build")]
    if version < parse_version(entry.min_firmware):
        return [Issue("E305", Severity.ERROR, "firmware",
                      f"firmware {firmware} is older than the minimum supported {entry.min_firmware} for {model}",
                      hint=f"update to {entry.min_firmware} or newer")]
    return []


Check = Callable[[dict, RuleSet, "FirmwareCatalog | None"], "list[Issue]"]
SYSTEM_CHECKS: dict[str, Check] = {
    "market_electrical": market_electrical,
    "power_budget": power_budget,
    "firmware_features": firmware_features,
    "firmware_catalog": firmware_catalog,
}


def run_system_checks(config: dict, rules: RuleSet, catalog: FirmwareCatalog | None) -> list[Issue]:
    out: list[Issue] = []
    for name in rules.checks:
        out += SYSTEM_CHECKS[name](config, rules, catalog)
    return out
