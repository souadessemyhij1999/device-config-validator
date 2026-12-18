import pytest

from devcheck.loader import load_config


def test_loads_a_valid_json_object(tmp_path):
    f = tmp_path / "ok.json"
    f.write_text('{"device_type": "oven"}', encoding="utf-8")
    data, issues = load_config(f)
    assert data == {"device_type": "oven"}
    assert issues == []


@pytest.mark.parametrize("text,line,cols", [
    # trailing comma: Python 3.13+ points at the comma itself, older versions at the brace after it
    ('{"a": 1,}', 1, {8, 9}),
    ('{\n  "a": 1\n  "b": 2\n}', 3, {3}),          # missing comma on line 3
    ('{"a": tru}', 1, {7}),                        # bad literal
])
def test_invalid_json_reports_line_and_column(tmp_path, text, line, cols):
    f = tmp_path / "bad.json"
    f.write_text(text, encoding="utf-8")
    data, issues = load_config(f)
    assert data is None
    assert [i.code for i in issues] == ["E001"]
    assert any(f"line {line}, column {c}" in issues[0].message for c in cols)


@pytest.mark.parametrize("text", ["[1, 2]", '"just a string"', "42", "null"])
def test_root_must_be_an_object(tmp_path, text):
    f = tmp_path / "root.json"
    f.write_text(text, encoding="utf-8")
    data, issues = load_config(f)
    assert data is None
    assert issues[0].code == "E002"


def test_missing_file_is_an_issue_not_a_crash(tmp_path):
    data, issues = load_config(tmp_path / "nope.json")
    assert data is None
    assert issues[0].code == "E003"


def test_empty_file_is_invalid_json(tmp_path):
    f = tmp_path / "empty.json"
    f.write_text("", encoding="utf-8")
    _, issues = load_config(f)
    assert issues[0].code == "E001"


def test_utf8_bom_is_accepted(tmp_path):
    f = tmp_path / "bom.json"
    f.write_bytes(b'\xef\xbb\xbf{"device_type": "oven"}')
    data, issues = load_config(f)
    assert issues == [] and data["device_type"] == "oven"
