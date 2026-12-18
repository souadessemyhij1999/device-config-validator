"""Terminal output: one line per file, the issues underneath, a summary at the end."""
from __future__ import annotations

from ..issues import Report, Severity
from ._lines import issue_lines

RESET, BOLD, DIM = "\x1b[0m", "\x1b[1m", "\x1b[2m"
RED, GREEN, YELLOW, CYAN = "\x1b[31m", "\x1b[32m", "\x1b[33m", "\x1b[36m"
BADGE = {"PASS": "\x1b[30;42m", "FAIL": "\x1b[97;41m", "WARN": "\x1b[30;43m"}


def render(reports: list[Report], color: bool = False, quiet: bool = False, strict: bool = False, **_) -> str:
    from . import summary

    def c(code: str, s: str) -> str:
        return f"{code}{s}{RESET}" if color else s

    width = min(max((len(r.source) for r in reports), default=10), 64)
    out = []
    for r in reports:
        status = "FAIL" if not r.passed(strict) else ("WARN" if r.warnings else "PASS")
        if quiet and status == "PASS":
            continue
        counts = []
        if r.errors:
            counts.append(c(RED, f"{len(r.errors)} error{'s' * (len(r.errors) != 1)}"))
        if r.warnings:
            counts.append(c(YELLOW, f"{len(r.warnings)} warning{'s' * (len(r.warnings) != 1)}"))
        badge = c(BADGE[status] + BOLD, f" {status} ")
        out.append(f"{badge} {r.source:<{width}}  {c(DIM, r.device_type or '-'):<16} {', '.join(counts)}".rstrip())
        for issue, line in zip(r.sorted_issues(), issue_lines(r), strict=True):
            colour = RED if issue.severity is Severity.ERROR else YELLOW
            where = f"{issue.path or '(file)'}" + (f":{line}" if line else "")
            out.append(f"       {c(colour + BOLD, issue.code)}  {c(CYAN, where):<28} {issue.message}")
            if issue.hint:
                out.append(f"       {' ' * 4}  {c(DIM, '-> ' + issue.hint)}")
    s = summary(reports, strict)
    warn_only = sum(1 for r in reports if r.passed(strict) and r.warnings)
    out.append(c(DIM, "-" * 72))
    parts = [f"{s['files']} files", c(GREEN, f"{s['passed']} passed"), c(RED, f"{s['failed']} failed")]
    if warn_only:
        parts.append(c(YELLOW, f"{warn_only} with warnings"))
    parts.append(f"{s['errors']} errors, {s['warnings']} warnings")
    out.append(" | ".join(parts))
    return "\n".join(out) + "\n"
