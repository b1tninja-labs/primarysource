"""The GET Program catalogue from an invented HAR: invented titles and numbers, no capture of IEEE."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from pdffixture import standard

from primarysource import cli
from primarysource.errors import LibError
from primarysource.ieee import getprogram, ieee802
from primarysource.ieee.catalogue import is_designation802


def _document(designation: str, number: str) -> dict[str, str]:
    return {
        "standardNumber": designation,
        "title": f"{designation} - Invented  title",
        "publicationLink": f"/document/{number}",
        "abstract": "SECRET ABSTRACT",
    }


def _har(tmp_path: Path) -> Path:
    listing = {
        "userInfo": {"emailAddress": "reader@example.test"},
        "versions": [
            {
                "standardGroups": {
                    "Active": [
                        _document("802.3-2022", "1001"),
                        _document("802.3zz-2024", "1002"),
                        _document("802.3-2022/Cor 1-2024", "1003"),
                    ],
                    "Superseded": [_document("802.3-2018", "1004")],
                }
            },
            {"standardGroups": {"Active": [_document("802.30-2001", "1005")]}},
        ],
    }
    url = "https://ieeexplore.ieee.org/rest/standard/packages/68/get-std-versions"
    body = base64.b64encode(json.dumps(listing).encode()).decode()
    entries = [
        {"request": {"url": url}, "response": {"content": {"text": body, "encoding": "base64"}}},
        {"request": {"url": "https://ieeexplore.ieee.org/servlet/Login"}, "response": {"content": {}}},
        {"request": {"url": url.replace("ieeexplore.ieee.org", "evil.test")}, "response": {"content": {"text": "{"}}},
    ]
    path = tmp_path / "capture.har"
    path.write_text(json.dumps({"log": {"entries": entries}}), encoding="utf-8")
    return path


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("PRIMARYSOURCE_IEEE802_HOME", raising=False)  # it would win over _HOME
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "1")
    return tmp_path / "home"


def test_only_designation_title_status_and_number_are_kept(tmp_path: Path, home: Path) -> None:
    assert "5 document(s) read" in getprogram.import_har(_har(tmp_path))
    stored = getprogram.catalog_path().read_text(encoding="utf-8")
    assert "SECRET" not in stored and "example.test" not in stored
    item = getprogram.find("802.3ZZ-2024")
    assert item is not None and item.title == "Invented title" and item.url.endswith("arnumber=1002")


def test_a_family_is_its_active_documents_and_not_its_numeric_neighbours(tmp_path: Path, home: Path) -> None:
    getprogram.import_har(_har(tmp_path))
    names = [item.designation for item in getprogram.listing("802.3")]
    assert names == ["802.3-2022", "802.3-2022/Cor 1-2024", "802.3zz-2024"]
    assert "802.3-2018" in getprogram.render_listing("802.3", superseded=True)


def test_fetch_family_opens_each_document_page_and_imports_what_arrives(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("pypdf")
    getprogram.import_har(_har(tmp_path))
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    opened: list[str] = []

    def save(url: str) -> None:
        opened.append(url)
        name = "8023-2022.pdf" if url.endswith("1001") else "8023zz-2024.pdf"
        (downloads / name).write_bytes(standard()[0])

    monkeypatch.setattr("webbrowser.open", save)
    monkeypatch.setattr("primarysource.ieee.fetch.POLL_SECONDS", 0.01)
    assert cli.main(["ieee802", "fetch", "--family", "802.3", "--downloads", str(downloads)]) == 0
    assert [url.rpartition("=")[2] for url in opened] == ["1001", "1002"]
    assert ieee802.installed_designations() == ["802.3-2022", "802.3zz-2024"]
    assert "skipped 802.3-2022/Cor 1-2024" in capsys.readouterr().out


def test_the_catalog_command_imports_a_capture_and_lists_a_family(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["ieee802", "catalog", str(_har(tmp_path))]) == 0
    assert cli.main(["ieee802", "catalog", "--family", "802.3"]) == 0
    assert "802.3zz-2024  [Active]" in capsys.readouterr().out


def test_the_privacy_document_802e_is_part_of_the_family() -> None:
    assert is_designation802("802E-2020") and not is_designation802("802X-2020")


def test_802e_imports_and_reads_by_ref(tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("pypdf")
    pdf = tmp_path / "802E-2020.pdf"
    pdf.write_bytes(standard()[0])
    assert cli.main(["ieee802", "import", str(pdf), "802E-2020"]) == 0
    assert ieee802.installed_designations() == ["802E-2020"]
    assert cli.main(["ieee802", "outline", "802E-2020"]) == 0
    assert "802E-2020" in capsys.readouterr().out


def test_errors_name_the_remedy(tmp_path: Path, home: Path) -> None:
    with pytest.raises(LibError) as none:
        getprogram.listing()
    assert "ieee802 catalog" in none.value.as_text()
    empty = tmp_path / "empty.har"
    empty.write_text('{"log": {"entries": []}}', encoding="utf-8")
    with pytest.raises(LibError, match="no GET Program listing"):
        getprogram.read_har(empty)
    empty.write_text("not json", encoding="utf-8")
    with pytest.raises(LibError, match="not a HAR file"):
        getprogram.read_har(empty)
    assert cli.main(["ieee802", "fetch"]) == 1
