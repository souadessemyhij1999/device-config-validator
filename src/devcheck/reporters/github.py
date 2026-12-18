"""GitHub Actions workflow commands: issues show up as annotations on the right line of a pull request."""
from __future__ import annotations

from ..issues import Report, Severity
from ._lines import issue_lines


def _escape(s: str) -> str:
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _prop(s: str) -> str:
    return _escape(s).replace(":", "%3A").replace(",", "%2C")


def render(reports: list[Report], **_) -> str:
    out = []
    for r in reports:
        for issue, line in zip(r.sorted_issues(), issue_lines(r), strict=True):
            kind = "error" if issue.severity is Severity.ERROR else "warning"
            props = f"file={_prop(r.source)}" + (f",line={line}" if line else "")
            props += f",title={_prop(f'{issue.code} {issue.path}'.strip())}"
            text = issue.message + (f" ({issue.hint})" if issue.hint else "")
            out.append(f"::{kind} {props}::{_escape(text)}")
    return "\n".join(out) + ("\n" if out else "")
