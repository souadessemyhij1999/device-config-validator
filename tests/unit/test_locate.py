import pytest

from devcheck.locate import locate

TEXT = """{
  "device_type": "washing_machine",
  "model": "WM-8A",
  "electrical": {"voltage_v": 230, "frequency_hz": 50},
  "program": {
    "name": "wool",
    "spin_rpm": 1200
  },
  "features": {"name": "not the program name"}
}
"""


@pytest.mark.parametrize("path,line", [
    ("device_type", 2), ("model", 3), ("electrical.frequency_hz", 4),
    ("program.spin_rpm", 7), ("program.name", 6), ("features.name", 9),
])
def test_finds_the_line_of_a_dotted_path(path, line):
    assert locate(TEXT, path) == line


def test_missing_key_points_at_its_parent_object():
    assert locate(TEXT, "program.temperature_c") == 5


def test_missing_top_level_key_points_at_line_1():
    assert locate(TEXT, "firmware") == 1


def test_empty_path_is_line_1():
    assert locate(TEXT, "") == 1


def test_escaped_quotes_inside_strings_do_not_confuse_the_scanner():
    text = '{\n  "note": "say \\"hi\\": twice",\n  "model": "WM-8A"\n}'
    assert locate(text, "model") == 3


def test_keys_inside_arrays_of_objects():
    text = '{\n  "zones": [\n    {"id": 1},\n    {"id": 2}\n  ],\n  "after": 1\n}'
    assert locate(text, "after") == 6
