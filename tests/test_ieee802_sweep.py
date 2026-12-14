"""`ieee802 sweep`, `sweep-har` and the download waiting, over invented PDFs in a temporary folder. Nothing is
opened, sent or replayed."""

from __future__ import annotations

import base64
import json
from dataclasses import asdict
from pathlib import Path

import pytest
from pdffixture import standard

from primarysource import cli
from primarysource.errors import LibError
from primarysource.ieee import fetch, getprogram, ieee802

pytest.importorskip("pypdf")


@pytest.fixture
def downloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("PRIMARYSOURCE_IEEE802_HOME", raising=False)  # it would win over _HOME
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "1")
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    monkeypatch.setattr("webbrowser.open", lambda url: pytest.fail(f"opened {url}"))
    folder = tmp_path / "Downloads"
    folder.mkdir()
    return folder


def test_sweep_imports_every_saved_802_pdf_once_and_leaves_other_files_alone(
    downloads: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (downloads / "8023-2022.pdf").write_bytes(standard()[0])
    (downloads / "8021Q-2022 (1).pdf").write_bytes(standard()[0])
    (downloads / "letter.pdf").write_bytes(b"not opened")
    assert cli.main(["ieee802", "sweep", "--downloads", str(downloads)]) == 0
    assert ieee802.installed_designations() == ["802.1Q-2022", "802.3-2022"]
    assert "2 imported, 0 already there, 0 not imported" in capsys.readouterr().out
    assert cli.main(["ieee802", "sweep", "--downloads", str(downloads)]) == 0
    assert "0 imported, 2 already there" in capsys.readouterr().out


def test_sweep_names_each_file_it_cannot_take(downloads: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (downloads / "8023-2022.pdf").write_bytes(standard()[0][:40])
    (downloads / "8029999-2001.pdf").write_bytes(standard()[0])
    assert cli.main(["ieee802", "sweep", "--downloads", str(downloads)]) == 1
    out = capsys.readouterr().out
    assert "not a whole PDF, or locked:" in out and "not recognised: 8029999-2001.pdf" in out


def test_a_half_saved_file_is_named_and_the_page_still_opens(downloads: Path) -> None:
    (downloads / "8023-2022.pdf").write_bytes(b"")
    said: list[str] = []
    with pytest.raises(LibError):
        fetch.wait_for_download(
            "802.3-2022", folder=downloads, timeout=2, open_page=False, say=said.append, sleep=lambda _: None
        )
    assert "not a whole PDF" in said[0] and "download 802.3-2022 yourself" in said[1]


def test_a_family_goes_on_past_a_bad_file_and_a_firefox_repeat_name(
    downloads: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    har = [getprogram.Item(f"802.3{x}-2022", "T", "Active", str(n)) for n, x in enumerate(("", "zz"))]
    path = getprogram.catalog_path()
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps([asdict(item) for item in har]), encoding="utf-8")
    (downloads / "8023-2022.pdf").write_bytes(b"%PDF-1.7 broken %%EOF")
    (downloads / "8023zz-2022(1).pdf").write_bytes(standard()[0])
    assert "802.3zz-2022" in ieee802.docs()
    argv = ["ieee802", "fetch", "--family", "802.3", "--no-open", "--downloads", str(downloads)]
    assert cli.main(argv) == 1
    assert "1 of 2 not imported: 802.3-2022" in capsys.readouterr().out
    assert ieee802.installed_designations() == ["802.3zz-2022"]


def _capture(tmp_path: Path, pdfs: dict[str, bytes]) -> Path:
    """An invented HAR of the GET Program: a listing response and PDF bodies the browser captured, one named by a
    content-disposition header and the other by a `filename=` query parameter."""
    url = "https://ieeexplore.ieee.org/rest/standard/packages/68/get-std-versions"
    listing = {
        "versions": [
            {
                "standardGroups": {
                    "Active": [
                        {
                            "standardNumber": designation,
                            "title": designation,
                            "publicationLink": f"/document/{index + 1000}",
                        }
                        for index, designation in enumerate(["802.3-2022", "802.3db-2022", "802.3zz-2024"])
                    ]
                }
            }
        ]
    }
    entries = [
        {
            "request": {"url": url},
            "response": {
                "content": {"text": base64.b64encode(json.dumps(listing).encode()).decode(), "encoding": "base64"}
            },
        }
    ]
    for index, (name, data) in enumerate(pdfs.items(), start=10):
        if index == 10:  # the first is named by a content-disposition header
            entries.append(
                {
                    "request": {"url": f"https://ieeexplore.ieee.org/stampPDF/getPDF.jsp?tp=&arnumber={index}"},
                    "response": {
                        "status": 200,
                        "headers": [
                            {"name": "content-type", "value": "application/pdf"},
                            {"name": "content-disposition", "value": f'inline; filename="{name}";'},
                        ],
                        "content": {
                            "size": len(data),
                            "mimeType": "application/pdf",
                            "text": base64.b64encode(data).decode(),
                            "encoding": "base64",
                        },
                    },
                }
            )
        else:  # the rest are named by a filename= query parameter
            entries.append(
                {
                    "request": {
                        "url": f"https://ieeexplore.ieee.org/stampPDF/getPDF.jsp?tp=&arnumber={index}&filename={name}"
                    },
                    "response": {
                        "status": 200,
                        "headers": [{"name": "content-type", "value": "application/pdf"}],
                        "content": {
                            "size": len(data),
                            "mimeType": "application/pdf",
                            "text": base64.b64encode(data).decode(),
                            "encoding": "base64",
                        },
                    },
                }
            )
    path = tmp_path / "get.har"
    path.write_text(json.dumps({"log": {"entries": entries}}), encoding="utf-8")
    return path


def test_sweep_har_writes_the_captured_pdfs_and_imports_there_from(
    downloads: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    har = _capture(tmp_path, {"8023-2022.pdf": standard()[0], "8023db-2022.pdf": standard()[0]})
    assert cli.main(["ieee802", "sweep-har", str(har), "--downloads", str(downloads)]) == 0
    assert (downloads / "8023-2022.pdf").read_bytes() == standard()[0]
    assert (downloads / "8023db-2022.pdf").read_bytes() == standard()[0]
    assert ieee802.installed_designations() == ["802.3-2022", "802.3db-2022"]
    out = capsys.readouterr().out
    assert "3 document(s) read" in out  # the capture's GET listing went into the catalogue too
    assert "saved 8023-2022.pdf from the capture" in out
    assert "delete the HAR" in out
    capsys.readouterr()
    assert cli.main(["ieee802", "sweep-har", str(har), "--downloads", str(downloads)]) == 0
    second = capsys.readouterr().out
    assert "already in" in second and "2 already there" in second


def test_sweep_har_skips_a_partial_body_and_another_host(downloads: Path, tmp_path: Path) -> None:
    har = _capture(tmp_path, {"8023-2022.pdf": standard()[0]})
    entries = json.loads(har.read_text(encoding="utf-8"))["log"]["entries"]
    entries.append(
        {
            "request": {"url": "https://evil.test/stampPDF/getPDF.jsp?filename=8023db-2022.pdf"},
            "response": {
                "headers": [{"name": "content-disposition", "value": 'attachment; filename="8023db-2022.pdf"'}],
                "content": {"text": base64.b64encode(standard()[0]).decode(), "encoding": "base64"},
            },
        }
    )
    entries.append(
        {
            "request": {"url": "https://ieeexplore.ieee.org/stampPDF/getPDF.jsp?tp=&arnumber=3"},
            "response": {
                "headers": [{"name": "content-disposition", "value": 'inline; filename="8023zz-2024.pdf";'}],
                "content": {"text": base64.b64encode(b"%PDF-1.7 cut short").decode(), "encoding": "base64"},
            },
        }
    )
    har.write_text(json.dumps({"log": {"entries": entries}}), encoding="utf-8")
    assert cli.main(["ieee802", "sweep-har", str(har), "--downloads", str(downloads)]) == 0
    assert ieee802.installed_designations() == ["802.3-2022"]
    assert not (downloads / "8023db-2022.pdf").exists()
    assert not (downloads / "8023zz-2024.pdf").exists()


def test_a_damaged_catalogue_is_set_aside_by_the_next_capture(downloads: Path, tmp_path: Path) -> None:
    path = getprogram.catalog_path()
    path.parent.mkdir(parents=True)
    path.write_text("{trunc", encoding="utf-8")
    har = tmp_path / "c.har"
    har.write_text(
        '{"log": {"entries": [{"request": {"url": "https://ieeexplore.ieee.org/rest/standard/packages/1/get-std-versions"},'
        ' "response": {"content": {"text": "{\\"versions\\": [1, {\\"standardGroups\\": {\\"Active\\": null}},'
        ' {\\"standardGroups\\": {\\"Active\\": [{\\"standardNumber\\": \\"802.3-2022\\", \\"title\\": \\"T\\",'
        ' \\"publicationLink\\": \\"/document/1\\"}]}}]}"}}}]}}',
        encoding="utf-8",
    )
    assert "1 document(s) read, 1 in" in getprogram.import_har(har)
    assert path.with_suffix(".damaged").is_file()
