from devcheck.issues import Issue, Report, Severity


def test_report_without_issues_is_valid():
    report = Report(source="a.json")
    assert report.valid
    assert report.errors == [] and report.warnings == []


def test_a_warning_alone_keeps_the_report_valid():
    report = Report(source="a.json", issues=[Issue("W401", Severity.WARNING, "x.y", "unknown field")])
    assert report.valid
    assert len(report.warnings) == 1


def test_one_error_makes_the_report_invalid():
    report = Report(source="a.json", issues=[Issue("E101", Severity.ERROR, "model", "missing")])
    assert not report.valid
    assert [i.code for i in report.errors] == ["E101"]


def test_strict_mode_treats_warnings_as_failures():
    report = Report(source="a.json", issues=[Issue("W401", Severity.WARNING, "x", "unknown field")])
    assert report.passed(strict=False)
    assert not report.passed(strict=True)


def test_issue_and_report_serialise_to_plain_dicts():
    issue = Issue("E201", Severity.ERROR, "program.spin_rpm", "too low", hint="use 400 or more", rule="WM-R01")
    d = Report(source="a.json", device_type="washing_machine", issues=[issue]).to_dict()
    assert d["valid"] is False
    assert d["device_type"] == "washing_machine"
    assert d["issues"][0] == {"code": "E201", "severity": "error", "path": "program.spin_rpm",
                              "message": "too low", "hint": "use 400 or more", "rule": "WM-R01"}


def test_issues_are_sorted_errors_first_then_by_path():
    report = Report(source="a", issues=[
        Issue("W401", Severity.WARNING, "a", "w"),
        Issue("E202", Severity.ERROR, "z", "e"),
        Issue("E101", Severity.ERROR, "b", "e"),
    ])
    assert [i.path for i in report.sorted_issues()] == ["b", "z", "a"]
