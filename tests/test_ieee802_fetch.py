"""`ieee802 fetch` over an invented PDF and a temporary downloads folder. No browser is opened, nothing is sent."""

from __future__ import annotations

from pathlib import Path

import pytest
from pdffixture import standard

from primarysource import cli
from primarysource.errors import LibError
from primarysource.ieee import fetch, ieee802

pytest.importorskip("pypdf")

VAR = "PRIMARYSOURCE_IEEE802_ACCEPT_TERMS"


@pytest.fixture
def downloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("PRIMARYSOURCE_IEEE802_HOME", raising=False)  # it would win over _HOME
    monkeypatch.setenv(VAR, "1")
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    folder = tmp_path / "Downloads"
    folder.mkdir()
    return folder


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    urls: list[str] = []
    monkeypatch.setattr("webbrowser.open", urls.append)
    return urls


def test_it_opens_the_page_waits_and_skips_a_partial_file(downloads: Path, opened: list[str]) -> None:
    target = downloads / "8021X-2020.pdf"
    steps = [standard()[0][:40], standard()[0]]

    def arrive(_seconds: float) -> None:
        if steps:
            target.write_bytes(steps.pop(0))

    designation, path = fetch.wait_for_download("802.1x-2020", folder=downloads, say=lambda _: None, sleep=arrive)
    assert (designation, path) == ("802.1X-2020", target)
    assert path.read_bytes() == standard()[0]
    assert opened == ["https://standards.ieee.org/ieee/802.1X/7345"]


def test_the_command_imports_a_file_already_downloaded_without_opening_a_page(
    downloads: Path, opened: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    (downloads / "8023-2022 (1).pdf").write_bytes(standard()[0])
    (downloads / "80232-2022.pdf").write_bytes(standard()[0])
    assert cli.main(["ieee802", "fetch", "802.3-2022", "--downloads", str(downloads)]) == 0
    assert opened == []
    assert "indexed" in capsys.readouterr().out
    assert ieee802.installed_designations() == ["802.3-2022"]


def test_it_gives_up_with_the_import_command_as_the_remedy(downloads: Path, opened: list[str]) -> None:
    with pytest.raises(LibError, match="within 4 seconds") as raised:
        fetch.wait_for_download("802.1Q-2022", folder=downloads, timeout=4, say=lambda _: None, sleep=lambda _: None)
    assert "8021Q-2022.pdf" in str(raised.value)
    assert "ieee802 import" in raised.value.as_text()


def test_nothing_opens_until_the_terms_are_accepted(
    downloads: Path, opened: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(VAR)
    with pytest.raises(LibError, match=VAR):
        fetch.wait_for_download("802.3-2022", folder=downloads)
    assert opened == []
