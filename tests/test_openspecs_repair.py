"""Pages that name another specification in their title, against invented catalogues and pages."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.openspecs import cli, library, repair, sync
from primarysource.openspecs.site import ROOT_TOC, doc_id

BASE = "https://learn.microsoft.com/en-us/openspecs/windows_protocols"
AAA_TOC = f"{BASE}/ms-aaa/toc.json"
BBB_TOC = f"{BASE}/ms-bbb/toc.json"
AAA_ROOT = f"{BASE}/ms-aaa/00000000-0000-0000-0000-00000000000a"
BBB_ROOT = f"{BASE}/ms-bbb/00000000-0000-0000-0000-00000000000b"
AAA_TIMERS = f"{BASE}/ms-aaa/11111111-0000-0000-0000-000000000001"
AAA_REAL = f"{BASE}/ms-aaa/11111111-0000-0000-0000-000000000002"
AAA_TWIN = f"{BASE}/ms-aaa/11111111-0000-0000-0000-000000000003"
BBB_SEE = f"{BASE}/ms-bbb/22222222-0000-0000-0000-000000000001"
BBB_OWN = f"{BASE}/ms-bbb/22222222-0000-0000-0000-000000000002"
BBB_NOTE = f"{BASE}/ms-bbb/22222222-0000-0000-0000-000000000003"
SEE_TITLE = "3.3.2 Using the Aaa Protocol [MS-AAA]"


def _toc(*entries: tuple[str, str]) -> bytes:
    return json.dumps({"items": [{"href": href, "toc_title": title} for href, title in entries]}).encode()


def _tables() -> dict[str, bytes]:
    return {
        ROOT_TOC: _toc((BBB_ROOT, "[MS-BBB]: Invented b"), (AAA_ROOT, "[MS-AAA]: Invented a")),
        BBB_TOC: _toc(
            (BBB_ROOT, "[MS-BBB]: Invented b"),
            (BBB_SEE, SEE_TITLE),
            (BBB_OWN, "3.3.1 Own"),
            (BBB_NOTE, "2.1 Interaction with the [MS-AAA] Data Model"),
        ),
        AAA_TOC: _toc(
            (AAA_ROOT, "[MS-AAA]: Invented a"),
            (AAA_TIMERS, "3.1 Timers"),
            (AAA_REAL, "3.3.2 Real Authentication"),
            (AAA_TWIN, "3.3.2 A second page with the same number"),
        ),
    }


def _transport(url: str, _limit: int) -> bytes:
    tables = _tables()
    if url in tables:
        return tables[url]
    raise LibError(f"{url}: HTTP 404", "not a table in this test")


def _by_key(home: Path) -> dict[tuple[str, str], str]:
    return {(page.doc, page.section): page.title for page in sync.load_catalog(home)}


def test_a_page_goes_to_the_specification_its_url_names(tmp_path: Path) -> None:
    sync.fetch_catalog(tmp_path, transport=_transport, environ={})
    assert doc_id(BBB_SEE, SEE_TITLE) == "MS-BBB"
    assert doc_id(f"{BASE}/ms-odd-5/33333333-0000-0000-0000-000000000001", "4 Exceptions to [MS-AAA]") == "MS-AAA"
    pages = _by_key(tmp_path)
    assert pages[("MS-BBB", "3.3.2")] == SEE_TITLE
    assert pages[("MS-AAA", "3.3.2")] == "3.3.2 Real Authentication"
    assert pages[("MS-AAA", "3.3.2-2")] == "3.3.2 A second page with the same number"
    assert ("MS-AAA", "2.1") not in pages
    documents = json.loads((tmp_path / "catalog.json").read_text(encoding="utf-8"))["documents"]
    assert documents["MS-AAA"] == "[MS-AAA]: Invented a"
    assert documents["MS-BBB"] == "[MS-BBB]: Invented b"


def _polluted(home: Path) -> None:
    """The catalog the first crawl wrote: the title tag decided the document."""
    rows = [
        ("MS-BBB", "ms-bbb-invented-b", "[MS-BBB]: Invented b", BBB_ROOT, 1),
        ("MS-AAA", "3.3.2", SEE_TITLE, BBB_SEE, 2),
        ("MS-BBB", "3.3.1", "3.3.1 Own", BBB_OWN, 2),
        ("MS-AAA", "2.1", "2.1 Interaction with the [MS-AAA] Data Model", BBB_NOTE, 2),
        ("MS-AAA", "ms-aaa-invented-a", "[MS-AAA]: Invented a", AAA_ROOT, 1),
        ("MS-AAA", "3.1", "3.1 Timers", AAA_TIMERS, 2),
        ("MS-AAA", "3.3.2-2", "3.3.2 Real Authentication", AAA_REAL, 2),
        ("MS-AAA", "3.3.2-3", "3.3.2 A second page with the same number", AAA_TWIN, 2),
    ]
    pages = [{"doc": d, "section": s, "title": t, "url": u, "depth": n} for d, s, t, u, n in rows]
    documents = {"MS-BBB": "[MS-BBB]: Invented b", "MS-AAA": SEE_TITLE}
    record = {"source": ROOT_TOC, "documents": documents, "missing_tocs": [], "pages": pages}
    (home / "catalog.json").write_text(json.dumps(record), encoding="utf-8")
    for doc, section, title, url, depth in rows:
        if section == "3.1":
            continue
        stored = {
            "doc": doc,
            "section": section,
            "title": title,
            "url": url,
            "depth": depth,
            "sha256": "0",
            "blocks": [f"Body of {url[-1]}."],
        }
        path = sync.page_file(home, doc, section)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stored), encoding="utf-8")


def _stored(home: Path, doc: str, section: str) -> dict[str, object]:
    stored: dict[str, object] = json.loads(sync.page_file(home, doc, section).read_text(encoding="utf-8"))
    return stored


def test_a_dry_run_reports_and_changes_nothing(tmp_path: Path) -> None:
    _polluted(tmp_path)
    before = (tmp_path / "catalog.json").read_bytes()
    result = repair.repair_catalog(tmp_path, dry_run=True)
    assert (result.moved, result.renamed) == (2, 2)
    text = result.report()
    assert "would change 4" in text
    assert "MS-AAA§3.3.2 -> MS-BBB§3.3.2" in text
    assert "MS-AAA§3.3.2-2 -> MS-AAA§3.3.2" in text
    assert "from MS-AAA: 4" in text
    assert (tmp_path / "catalog.json").read_bytes() == before
    assert _stored(tmp_path, "MS-AAA", "3.3.2")["url"] == BBB_SEE


def test_repair_moves_the_pages_and_a_second_run_changes_nothing(tmp_path: Path) -> None:
    _polluted(tmp_path)
    result = repair.repair_catalog(tmp_path)
    assert result.files_moved == 4
    pages = _by_key(tmp_path)
    assert pages[("MS-BBB", "3.3.2")] == SEE_TITLE
    assert pages[("MS-BBB", "2.1")] == "2.1 Interaction with the [MS-AAA] Data Model"
    assert pages[("MS-AAA", "3.3.2")] == "3.3.2 Real Authentication"
    assert pages[("MS-AAA", "3.3.2-2")] == "3.3.2 A second page with the same number"
    assert ("MS-AAA", "3.3.2-3") not in pages
    assert _stored(tmp_path, "MS-AAA", "3.3.2")["url"] == AAA_REAL
    assert _stored(tmp_path, "MS-AAA", "3.3.2")["section"] == "3.3.2"
    assert _stored(tmp_path, "MS-BBB", "3.3.2")["url"] == BBB_SEE
    assert _stored(tmp_path, "MS-BBB", "3.3.2")["doc"] == "MS-BBB"
    assert _stored(tmp_path, "MS-AAA", "3.3.2-2")["url"] == AAA_TWIN
    assert not sync.page_file(tmp_path, "MS-AAA", "3.3.2-3").exists()
    assert not sync.page_file(tmp_path, "MS-AAA", "2.1").exists()
    documents = json.loads((tmp_path / "catalog.json").read_text(encoding="utf-8"))["documents"]
    assert documents["MS-AAA"] == "[MS-AAA]: Invented a"
    again = repair.repair_catalog(tmp_path)
    assert (again.changes, again.retitled, again.dropped, again.files_moved) == ([], [], [], 0)


def test_an_interrupted_repair_is_finished_by_the_next_one(tmp_path: Path) -> None:
    _polluted(tmp_path)
    # The genuine page was already written over the foreign one; the foreign page is nowhere but its new name.
    foreign = _stored(tmp_path, "MS-AAA", "3.3.2")
    genuine = _stored(tmp_path, "MS-AAA", "3.3.2-2")
    sync.page_file(tmp_path, "MS-AAA", "3.3.2").write_text(
        json.dumps({**genuine, "section": "3.3.2"}), encoding="utf-8"
    )
    sync.page_file(tmp_path, "MS-BBB", "3.3.2").write_text(json.dumps({**foreign, "doc": "MS-BBB"}), encoding="utf-8")
    repair.repair_catalog(tmp_path)
    assert _stored(tmp_path, "MS-AAA", "3.3.2")["url"] == AAA_REAL
    assert _stored(tmp_path, "MS-BBB", "3.3.2")["url"] == BBB_SEE


def test_the_repair_command_rebuilds_the_index_so_the_ref_reads_the_real_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _polluted(tmp_path)
    monkeypatch.setattr(library, "default_home", lambda: tmp_path)
    assert cli.main(["repair", "--dry-run"]) == 0
    assert "would change 4" in capsys.readouterr().out
    assert cli.main(["repair"]) == 0
    assert "sections indexed" in capsys.readouterr().out
    assert library.read("openspecs:MS-AAA§3.3.2", tmp_path, max_tokens=500).count("Body of 2") == 1
    assert "Body of 1" in library.read("openspecs:MS-BBB§3.3.2", tmp_path, max_tokens=500)


def test_repair_without_a_catalog_names_fetch(tmp_path: Path) -> None:
    with pytest.raises(LibError) as raised:
        repair.repair_catalog(tmp_path)
    assert "fetch" in (raised.value.action or "")
