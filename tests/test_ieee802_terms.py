"""The terms gate on the ieee802 collection, over an invented PDF. The variable is set only with `monkeypatch`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pdffixture import standard

from primarysource import terms
from primarysource.errors import LibError
from primarysource.ieee import ieee802, ieee802_index
from primarysource.ieee.importer import INSTALL_RECORD, import_pdf

pytest.importorskip("pypdf")

VAR = "PRIMARYSOURCE_IEEE802_ACCEPT_TERMS"
DESIGNATION = "802.1Q-2022"


@pytest.fixture(autouse=True)
def _no_assertion(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR, raising=False)


def _pdf(tmp_path: Path) -> Path:
    path = tmp_path / "invented.pdf"
    path.write_bytes(standard()[0])
    return path


def test_import_is_refused_without_the_variable_and_creates_nothing(tmp_path: Path) -> None:
    with pytest.raises(LibError, match=VAR) as raised:
        import_pdf(_pdf(tmp_path), DESIGNATION, home=tmp_path / "home")
    assert "IEEE" in raised.value.as_text()
    assert not (tmp_path / "home").exists()


def test_an_import_records_the_acknowledgement_and_reading_needs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv(VAR, "1")
    import_pdf(_pdf(tmp_path), DESIGNATION, home=home)
    record = json.loads((home / "ieee802" / DESIGNATION / INSTALL_RECORD).read_text(encoding="utf-8"))
    assert list(record[terms.RECORD_KEY]["documents"]) == [DESIGNATION]
    assert ieee802.outline(DESIGNATION, home=home)
    monkeypatch.delenv(VAR)
    with pytest.raises(LibError, match=VAR):
        ieee802.outline(DESIGNATION, home=home)
    with pytest.raises(LibError, match=VAR):
        ieee802.read(f"{DESIGNATION}§5", home=home)


def test_an_install_made_outside_the_gate_is_refused_even_with_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv(VAR, "1")
    import_pdf(_pdf(tmp_path), DESIGNATION, home=home)
    path = home / "ieee802" / DESIGNATION / INSTALL_RECORD
    record = json.loads(path.read_text(encoding="utf-8"))
    del record[terms.RECORD_KEY]
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(LibError, match="no terms acknowledgement is recorded"):
        ieee802.outline(DESIGNATION, home=home)


def test_search_is_refused_without_the_variable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv(VAR, "1")
    import_pdf(_pdf(tmp_path), DESIGNATION, home=home)
    ieee802_index.build(home=home)
    monkeypatch.delenv(VAR)
    with pytest.raises(LibError, match=VAR):
        ieee802_index.search("invented", home=home)


def test_a_value_that_is_neither_yes_nor_no_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VAR, "maybe")
    with pytest.raises(LibError, match="not a yes or a no"):
        import_pdf(_pdf(tmp_path), DESIGNATION, home=tmp_path / "home")


def test_search_checks_the_gate_before_it_reads_the_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv(VAR, "1")
    import_pdf(_pdf(tmp_path), DESIGNATION, home=home)
    monkeypatch.delenv(VAR)
    with pytest.raises(LibError, match=VAR):  # no index was built, so only the gate can be what refuses
        ieee802_index.search("zzzz", home=home)


def test_a_reimport_keeps_the_first_acknowledgement_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv(VAR, "1")
    path = home / "ieee802" / DESIGNATION / INSTALL_RECORD
    import_pdf(_pdf(tmp_path), DESIGNATION, home=home)
    record = json.loads(path.read_text(encoding="utf-8"))
    record[terms.RECORD_KEY]["documents"][DESIGNATION] = "2020-01-01T00:00:00+00:00"
    path.write_text(json.dumps(record), encoding="utf-8")
    import_pdf(_pdf(tmp_path), DESIGNATION, home=home)
    again = json.loads(path.read_text(encoding="utf-8"))
    assert again[terms.RECORD_KEY]["documents"][DESIGNATION] == "2020-01-01T00:00:00+00:00"


def test_a_corrupt_install_record_is_an_error_with_a_remedy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv(VAR, "1")
    import_pdf(_pdf(tmp_path), DESIGNATION, home=home)
    (home / "ieee802" / DESIGNATION / INSTALL_RECORD).write_text("{", encoding="utf-8")
    with pytest.raises(LibError, match="not a readable install record"):
        ieee802.outline(DESIGNATION, home=home)
