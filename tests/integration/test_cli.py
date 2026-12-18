"""The command line, end to end: arguments, output formats and exit codes."""
import json
import subprocess
import sys
from unittest import mock

import pytest

from devcheck.cli import main

pytestmark = pytest.mark.integration


def test_valid_files_exit_0(samples_dir, capsys):
    assert main(["validate", str(samples_dir / "valid"), "--no-color"]) == 0
    assert "6 passed" in capsys.readouterr().out


def test_any_invalid_file_exits_1(samples_dir, capsys):
    assert main(["validate", str(samples_dir / "invalid"), "--no-color"]) == 1
    assert "failed" in capsys.readouterr().out


def test_warnings_pass_unless_strict(samples_dir, capsys):
    target = str(samples_dir / "warnings")
    assert main(["validate", target, "--no-color"]) == 0
    assert main(["validate", target, "--no-color", "--strict"]) == 1


def test_no_json_files_found_is_a_usage_error(tmp_path, capsys):
    assert main(["validate", str(tmp_path)]) == 2
    assert "no .json files" in capsys.readouterr().err


def test_json_output_to_a_file(samples_dir, expected_issues, tmp_path, capsys):
    out = tmp_path / "result.json"
    main(["validate", str(samples_dir / "invalid"), "--format", "json", "--output", str(out)])
    data = json.loads(out.read_text())
    assert data["summary"]["failed"] == sum(k.startswith("invalid/") for k in expected_issues)
    assert "wrote" in capsys.readouterr().err


def test_junit_output(samples_dir, capsys):
    main(["validate", str(samples_dir / "valid"), "--format", "junit"])
    assert capsys.readouterr().out.startswith("<?xml")


def test_no_catalog_skips_the_firmware_lookup(samples_dir, capsys):
    target = str(samples_dir / "invalid" / "dw_recalled_firmware.json")
    assert main(["validate", target, "--no-color"]) == 1
    assert main(["validate", target, "--no-color", "--no-catalog"]) == 0


def test_custom_catalog_file(samples_dir, tmp_path, capsys):
    cat = tmp_path / "catalog.json"
    cat.write_text('{"models": {}}')
    target = str(samples_dir / "valid" / "oven_fr_steam.json")
    assert main(["validate", target, "--catalog", str(cat), "--no-color"]) == 0
    assert "W502" in capsys.readouterr().out


def test_report_command_writes_html(samples_dir, tmp_path, capsys):
    out = tmp_path / "report.html"
    assert main(["report", str(samples_dir), "-o", str(out)]) == 1        # samples include failing files
    assert "<!DOCTYPE html>" in out.read_text()


def test_rules_command_lists_device_types(capsys):
    assert main(["rules"]) == 0
    assert "washing_machine" in capsys.readouterr().out


def test_rules_command_shows_fields_and_rules_for_one_device(capsys):
    assert main(["rules", "oven"]) == 0
    out = capsys.readouterr().out
    assert "mode.target_temperature_c" in out and "OV-R02" in out


def test_rules_command_with_unknown_device(capsys):
    assert main(["rules", "ovne"]) == 2
    assert "oven" in capsys.readouterr().err


def test_explain_command(capsys):
    assert main(["explain", "E303"]) == 0
    assert "power" in capsys.readouterr().out.lower()
    assert main(["explain", "E999"]) == 2


def test_color_is_off_when_output_is_not_a_terminal(samples_dir, capsys):
    main(["validate", str(samples_dir / "valid")])
    assert "\x1b[" not in capsys.readouterr().out


def test_no_color_environment_variable_is_respected(samples_dir, capsys):
    with mock.patch("sys.stdout.isatty", return_value=True), mock.patch.dict("os.environ", {"NO_COLOR": "1"}):
        main(["validate", str(samples_dir / "valid")])
    assert "\x1b[" not in capsys.readouterr().out


def test_installed_entry_point_runs(samples_dir):
    proc = subprocess.run([sys.executable, "-m", "devcheck", "validate", str(samples_dir / "valid")],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
