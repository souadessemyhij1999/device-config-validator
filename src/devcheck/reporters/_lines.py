"""Line numbers for issues, read from the source file when it exists."""
from __future__ import annotations

import re
from pathlib import Path

from ..issues import Report
from ..locate import key_lines, locate

_JSON_LINE = re.compile(r"line (\d+), column")


def issue_lines(report: Report) -> list[int | None]:
    try:
        text = Path(report.source).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        text = None
    cache = key_lines(text) if text is not None else None
    out = []
    for issue in report.sorted_issues():
        m = _JSON_LINE.search(issue.message) if issue.code == "E001" else None
        if m:
            out.append(int(m.group(1)))
        elif cache is not None:
            out.append(locate(text, issue.path, cache))
        else:
            out.append(None)
    return out
