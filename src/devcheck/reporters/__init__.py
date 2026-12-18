"""Output formats. Each takes the list of reports and returns a string."""
from __future__ import annotations

from ..issues import Report
from . import github, html, junit, text
from . import json as json_


def summary(reports: list[Report], strict: bool = False) -> dict:
    return {"files": len(reports),
            "passed": sum(r.passed(strict) for r in reports),
            "failed": sum(not r.passed(strict) for r in reports),
            "errors": sum(len(r.errors) for r in reports),
            "warnings": sum(len(r.warnings) for r in reports)}


FORMATS = {"text": text.render, "json": json_.render, "junit": junit.render, "github": github.render,
           "html": html.render}


def render(reports: list[Report], fmt: str, **options) -> str:
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}; choose from {', '.join(FORMATS)}")
    return FORMATS[fmt](reports, **options)
