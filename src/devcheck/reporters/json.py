"""Machine-readable output."""
from __future__ import annotations

import json

from ..issues import Report


def render(reports: list[Report], strict: bool = False, **_) -> str:
    from . import summary
    return json.dumps({"summary": summary(reports, strict), "reports": [r.to_dict() for r in reports]},
                      indent=2, ensure_ascii=False) + "\n"
