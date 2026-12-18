from unittest import mock

import pytest

from devcheck.firmware import CatalogEntry, CatalogUnavailable, FirmwareCatalog, JsonCatalog, parse_version


@pytest.mark.parametrize("text,expected", [
    ("3.2.1", (3, 2, 1)), ("10.0.0", (10, 0, 0)), ("0.0.1", (0, 0, 1)),
    ("3.2", None), ("v3.2.1", None), ("3.2.x", None), ("", None), (321, None),
])
def test_parse_version(text, expected):
    assert parse_version(text) == expected


def test_versions_compare_numerically_not_as_text():
    assert parse_version("10.0.0") > parse_version("9.9.9")      # "10" < "9" as text


def test_bundled_catalog_knows_the_sample_models():
    entry = JsonCatalog.default().lookup("WM-8A")
    assert entry == CatalogEntry(min_firmware="2.4.0", recalled=("3.1.0",))


def test_unknown_model_returns_none():
    assert JsonCatalog.default().lookup("WM-99Z") is None


def test_catalog_file_that_cannot_be_read_raises_catalog_unavailable(tmp_path):
    with pytest.raises(CatalogUnavailable):
        JsonCatalog(tmp_path / "missing.json").lookup("WM-8A")


def test_corrupt_catalog_raises_catalog_unavailable(tmp_path):
    f = tmp_path / "catalog.json"
    f.write_text("{not json", encoding="utf-8")
    with pytest.raises(CatalogUnavailable):
        JsonCatalog(f).lookup("WM-8A")


def test_catalog_is_read_once_and_then_cached(tmp_path):
    f = tmp_path / "catalog.json"
    f.write_text('{"models": {"WM-8A": {"min_firmware": "1.0.0"}}}', encoding="utf-8")
    cat = JsonCatalog(f)
    with mock.patch("pathlib.Path.read_text", wraps=f.read_text) as spy:
        cat.lookup("WM-8A")
        cat.lookup("WM-8A")
    assert spy.call_count == 1


def test_any_object_with_lookup_is_a_catalog():
    assert isinstance(mock.Mock(spec=JsonCatalog), FirmwareCatalog)
