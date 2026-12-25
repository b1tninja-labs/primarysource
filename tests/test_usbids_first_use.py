"""Asking for usb.ids with nothing imported fetches it once, unless offline or read-only."""

from __future__ import annotations

from pathlib import Path

import pytest
from usbids_fixture import PIN, FakeTransport

from primarysource.errors import LibError
from primarysource.usbids import importer, store, tools


@pytest.fixture
def transport(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeTransport:
    """The default home under `tmp_path`, the network on, and an injected transport: nothing leaves the process."""
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.delenv("PRIMARYSOURCE_READONLY", raising=False)
    fake = FakeTransport()
    monkeypatch.setattr(store, "_IMPORT_OPTIONS", {"transport": fake, "pin": PIN, "sleep": lambda _s: None})
    return fake


def test_first_use_fetches_the_database_and_then_answers(transport: FakeTransport, tmp_path: Path) -> None:
    assert not (tmp_path / "usbids" / "usb.ids").exists()
    out = tools.lookup("usbids:0001:0002")
    assert out.startswith("usbids:0001:0002  Frobnicator 2000")
    assert len(transport.calls) == 1 and (tmp_path / "usbids" / "manifest.json").is_file()


def test_a_second_call_does_not_fetch_again(transport: FakeTransport) -> None:
    tools.lookup("usbids:0001")
    tools.search("Frobnicator")
    assert len(transport.calls) == 1


def test_offline_leaves_not_imported_with_its_hint(transport: FakeTransport, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    with pytest.raises(LibError, match="not imported") as caught:
        tools.lookup("usbids:0001")
    assert "primarysource usbids import" in caught.value.as_text()
    assert not transport.calls


def test_the_collection_variable_turns_the_fetch_off_too(
    transport: FakeTransport, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_USBIDS_NETWORK", "offline")
    with pytest.raises(LibError, match="not imported"):
        tools.sections()
    assert not transport.calls


def test_read_only_leaves_not_imported(transport: FakeTransport, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_READONLY", "1")
    with pytest.raises(LibError, match="not imported"):
        tools.lookup("usbids:0001")
    assert not transport.calls


def test_a_failing_fetch_leaves_the_original_error_and_no_files(
    transport: FakeTransport, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(url: str, headers: object) -> importer.Response:
        raise LibError("could not reach it", "")

    monkeypatch.setitem(store._IMPORT_OPTIONS, "transport", broken)
    with pytest.raises(LibError, match="not imported"):
        tools.lookup("usbids:0001")
    assert not (tmp_path / "usbids" / "usb.ids").exists()


def test_an_explicit_base_never_fetches(transport: FakeTransport, tmp_path: Path) -> None:
    with pytest.raises(LibError, match="not imported"):
        tools.lookup("usbids:0001", base=tmp_path / "elsewhere")
    assert not transport.calls


def test_the_importer_refuses_when_the_collection_is_read_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_USBIDS_READONLY", "1")
    fake = FakeTransport()
    with pytest.raises(LibError, match="read-only"):
        importer.import_usbids(base=tmp_path / "usbids", transport=fake, pin=PIN)
    assert not fake.calls
