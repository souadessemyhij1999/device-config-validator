"""JUnit XML, the format CI systems understand: one test case per config file."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from ..issues import Report


def render(reports: list[Report], strict: bool = False, **_) -> str:
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", name="devcheck", tests=str(len(reports)),
                          failures=str(sum(not r.passed(strict) for r in reports)), errors="0")
    for r in reports:
        case = ET.SubElement(suite, "testcase", classname=r.device_type or "unknown", name=r.source)
        if not r.passed(strict):
            body = "\n".join(f"{i.code} {i.path}: {i.message}" + (f" ({i.hint})" if i.hint else "")
                             for i in r.sorted_issues())
            failure = ET.SubElement(case, "failure", message=f"{len(r.errors)} errors, {len(r.warnings)} warnings")
            failure.text = body
        elif r.warnings:
            out = ET.SubElement(case, "system-out")
            out.text = "\n".join(f"{i.code} {i.path}: {i.message}" for i in r.warnings)
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"
