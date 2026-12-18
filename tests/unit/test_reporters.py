import json
import xml.etree.ElementTree as ET

import pytest

from devcheck.issues import Issue, Report, Severity
from devcheck.reporters import render

BAD = Report("samples/invalid/wm.json", "washing_machine", [
    Issue("E301", Severity.ERROR, "program.spin_rpm", "wool is spun gently", hint="at most 800", rule="WM-R01"),
    Issue("W401", Severity.WARNING, "program.temprature_c", "unknown field, ignored", hint="did you mean ..."),
])
GOOD = Report("samples/valid/oven.json", "oven", [])
BROKEN = Report("samples/invalid/broken.json", "", [
    Issue("E001", Severity.ERROR, "", "invalid JSON at line 5, column 1: Illegal trailing comma", hint="look")])
ALL = [GOOD, BAD, BROKEN]


def test_text_lists_each_file_with_its_verdict_and_a_summary():
    out = render(ALL, "text", color=False)
    assert "PASS" in out and "FAIL" in out
    assert "E301" in out and "program.spin_rpm" in out and "at most 800" in out
    assert "3 files" in out and "1 passed" in out and "2 failed" in out


def test_text_without_color_has_no_escape_codes():
    assert "\x1b[" not in render(ALL, "text", color=False)


def test_text_with_color_uses_escape_codes():
    assert "\x1b[" in render(ALL, "text", color=True)


def test_quiet_text_shows_only_failing_files():
    out = render(ALL, "text", color=False, quiet=True)
    assert "oven.json" not in out and "wm.json" in out


def test_json_is_machine_readable():
    data = json.loads(render(ALL, "json"))
    assert data["summary"] == {"files": 3, "passed": 1, "failed": 2, "errors": 2, "warnings": 1}
    assert data["reports"][1]["issues"][0]["code"] == "E301"


def test_junit_xml_has_one_testcase_per_file_and_failures_for_bad_ones():
    root = ET.fromstring(render(ALL, "junit"))
    suite = root.find("testsuite")
    assert suite.get("tests") == "3" and suite.get("failures") == "2"
    cases = suite.findall("testcase")
    assert [c.find("failure") is not None for c in cases] == [False, True, True]
    assert "E301" in cases[1].find("failure").text


def test_junit_escapes_xml_special_characters():
    r = Report("a&b.json", "oven", [Issue("E203", Severity.ERROR, "mode.name", "'<grill>' & co", hint="x")])
    ET.fromstring(render([r], "junit"))          # must still parse


def test_github_annotations(tmp_path, monkeypatch):
    # a relative path, as in CI: an absolute Windows path has "C:" in it, which the format escapes as %3A
    monkeypatch.chdir(tmp_path)
    (tmp_path / "wm.json").write_text('{\n  "program": {\n    "spin_rpm": 1200\n  }\n}\n')
    r = Report("wm.json", "washing_machine", [BAD.issues[0], BAD.issues[1]])
    lines = render([r], "github").splitlines()
    assert lines[0].startswith("::error file=wm.json,line=3,title=E301 program.spin_rpm::")
    assert lines[1].startswith("::warning ")


def test_github_annotation_properties_are_escaped():
    r = Report("C:\\cfg\\a,b.json", "oven", [Issue("E101", Severity.ERROR, "model", "missing\nline")])
    line = render([r], "github").strip()
    assert line.startswith("::error file=C%3A\\cfg\\a%2Cb.json,")
    assert line.endswith("::missing%0Aline")


def test_github_annotation_for_broken_json_uses_the_parser_line():
    (line,) = render([BROKEN], "github").splitlines()
    assert ",line=5," in line


def test_html_report_is_self_contained_and_escaped():
    r = Report("x.json", "oven", [Issue("E203", Severity.ERROR, "mode.name", "<script>alert(1)</script>", hint="")])
    out = render([GOOD, r], "html")
    assert out.startswith("<!DOCTYPE html>")
    assert "<script>alert(1)</script>" not in out and "&lt;script&gt;" in out
    assert "http://" not in out and "https://" not in out      # no external assets


def test_unknown_format_is_rejected():
    with pytest.raises(ValueError):
        render(ALL, "yaml")


def test_junit_puts_warnings_of_a_passing_file_in_system_out():
    warn = Report("w.json", "oven", [Issue("W502", Severity.WARNING, "model", "not in catalog")])
    case = ET.fromstring(render([warn], "junit")).find("testsuite/testcase")
    assert case.find("failure") is None
    assert "W502" in case.find("system-out").text


def test_junit_strict_turns_warnings_into_failures():
    warn = Report("w.json", "oven", [Issue("W502", Severity.WARNING, "model", "not in catalog")])
    case = ET.fromstring(render([warn], "junit", strict=True)).find("testsuite/testcase")
    assert case.find("failure") is not None


def test_html_counts_are_singular_or_plural():
    one = Report("a.json", "oven", [Issue("E101", Severity.ERROR, "model", "missing", hint="x")])
    out = render([one, BAD], "html")
    assert "1 error<" in out and "1 errors" not in out and "1 warning<" in out


def test_colour_does_not_shift_the_columns():
    import re
    plain = render([BAD], "text", color=False)
    coloured = re.sub(r"\x1b\[[\d;]*m", "", render([BAD], "text", color=True))
    assert coloured == plain


def test_summary_counts_are_singular_or_plural():
    one = Report("a.json", "oven", [Issue("E101", Severity.ERROR, "model", "missing"),
                                    Issue("W401", Severity.WARNING, "x", "unknown")])
    last = render([one], "text", color=False).strip().splitlines()[-1]
    assert last.endswith("1 error, 1 warning")
