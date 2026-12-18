"""Command line: devcheck validate | report | rules | explain."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .codes import CODES
from .firmware import JsonCatalog
from .reporters import render
from .rules import UnknownDeviceType, list_device_types, load_rules
from .validator import Validator

OK, FAILED, USAGE = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="devcheck", description="Validate home-appliance configuration files.")
    p.add_argument("--version", action="version", version=f"devcheck {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp):
        sp.add_argument("paths", nargs="+", type=Path, help="config files or directories (searched for *.json)")
        sp.add_argument("--strict", action="store_true", help="treat warnings as failures")
        g = sp.add_mutually_exclusive_group()
        g.add_argument("--catalog", type=Path, help="firmware catalog JSON (default: the bundled one)")
        g.add_argument("--no-catalog", action="store_true", help="skip the firmware catalog check")

    v = sub.add_parser("validate", help="check files and print the result")
    common(v)
    v.add_argument("--format", "-f", choices=["text", "json", "junit", "github"], default="text")
    v.add_argument("--output", "-o", type=Path, help="write to a file instead of the terminal")
    v.add_argument("--no-color", action="store_true", help="plain text output")
    v.add_argument("--quiet", "-q", action="store_true", help="only list files with problems")

    r = sub.add_parser("report", help="write an HTML report")
    common(r)
    r.add_argument("--output", "-o", type=Path, required=True)
    r.add_argument("--title", default="Configuration check")

    ru = sub.add_parser("rules", help="list device types, or the rules for one of them")
    ru.add_argument("device", nargs="?")

    e = sub.add_parser("explain", help="explain an issue code")
    e.add_argument("code")
    return p


def _validator(args) -> Validator:
    if args.no_catalog:
        return Validator(catalog=None)
    return Validator(catalog=JsonCatalog(args.catalog) if args.catalog else JsonCatalog.default())


def _collect(args):
    reports = _validator(args).validate_paths(args.paths)
    if not reports:
        print("devcheck: no .json files found in " + ", ".join(map(str, args.paths)), file=sys.stderr)
    return reports


def _use_color(args) -> bool:
    if args.no_color or args.output or os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


def _emit(text: str, output: Path | None):
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
        print(f"devcheck: wrote {output}", file=sys.stderr)
    else:
        sys.stdout.write(text)


def cmd_validate(args) -> int:
    reports = _collect(args)
    if not reports:
        return USAGE
    text = render(reports, args.format, color=_use_color(args), quiet=args.quiet, strict=args.strict)
    _emit(text, args.output)
    return OK if all(r.passed(args.strict) for r in reports) else FAILED


def cmd_report(args) -> int:
    reports = _collect(args)
    if not reports:
        return USAGE
    _emit(render(reports, "html", strict=args.strict, title=args.title), args.output)
    return OK if all(r.passed(args.strict) for r in reports) else FAILED


def cmd_rules(args) -> int:
    if not args.device:
        for name in list_device_types():
            rs = load_rules(name)
            print(f"{name:<16} {rs.title:<18} {len(rs.fields)} fields, {len(rs.rules)} rules")
        return OK
    try:
        rs = load_rules(args.device)
    except UnknownDeviceType as exc:
        hint = f" (did you mean {exc.suggestions[0]!r}?)" if exc.suggestions else ""
        print(f"devcheck: unknown device type {args.device!r}{hint}", file=sys.stderr)
        return USAGE
    print(f"{rs.title} ({rs.device_type})\n")
    print(f"{'field':<28} {'type':<8} {'req':<4} limits / allowed values")
    for path, f in rs.fields.items():
        if f.enum is not None:
            allowed = ", ".join(map(str, f.enum))
        elif f.min is not None or f.max is not None:
            allowed = f"{f.min if f.min is not None else ''} .. {f.max if f.max is not None else ''} {f.unit}".strip()
        elif f.pattern:
            allowed = f"format {f.pattern}"
        else:
            allowed = ""
        print(f"{path:<28} {f.type:<8} {'yes' if f.required else '':<4} {allowed}")
    print("\ncross-field rules")
    for rule in rs.rules:
        print(f"  {rule['id']}  {rule.get('message', '')}")
    print("\nsystem checks: " + ", ".join(rs.checks))
    return OK


def cmd_explain(args) -> int:
    code = args.code.upper()
    if code not in CODES:
        print(f"devcheck: no such code {args.code!r}. Known: {', '.join(CODES)}", file=sys.stderr)
        return USAGE
    title, text = CODES[code]
    print(f"{code}  {title}\n\n{text}")
    return OK


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return {"validate": cmd_validate, "report": cmd_report, "rules": cmd_rules,
            "explain": cmd_explain}[args.command](args)


if __name__ == "__main__":       # pragma: no cover
    sys.exit(main())
