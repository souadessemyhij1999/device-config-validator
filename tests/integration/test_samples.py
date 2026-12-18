"""Golden files: every sample config must produce exactly the issue codes listed in
tests/golden/expected_issues.json (kept out of samples/ so that `devcheck validate samples` only sees configs)."""
import pytest

from devcheck.validator import Validator

pytestmark = pytest.mark.integration


def _cases():
    import json
    from pathlib import Path
    data = json.loads((Path(__file__).resolve().parents[1] / "golden" / "expected_issues.json").read_text())
    return sorted(data.items())


@pytest.mark.parametrize("relpath,codes", _cases(), ids=[c[0] for c in _cases()])
def test_sample_produces_exactly_the_expected_codes(samples_dir, relpath, codes):
    report = Validator().validate_file(samples_dir / relpath)
    assert sorted(i.code for i in report.issues) == codes


def test_every_sample_file_has_an_expectation(samples_dir, expected_issues):
    on_disk = {p.relative_to(samples_dir).as_posix() for p in samples_dir.rglob("*.json")}
    assert on_disk == set(expected_issues)            # also: nothing but configs lives under samples/


def test_every_issue_has_a_path_message_and_hint(samples_dir):
    for report in Validator().validate_paths([samples_dir / "invalid", samples_dir / "warnings"]):
        for issue in report.issues:
            assert issue.message, (report.source, issue)
            assert issue.hint, (report.source, issue)
            if issue.code not in {"E001", "E002", "E003", "E010", "E011"}:
                assert issue.path, (report.source, issue)
