"""`primarysource status` (`cl.status_command`): which local indexes are current, stale or missing, read-only.

Every index, table of contents and document here is invented; nothing needs a corpus or the network.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable
from pathlib import Path

import chmfixture as fx
import pytest

from primarysource import cli, index, registry, status
from primarysource.chm import library, store
from primarysource.errors import LibError
from primarysource.model import Document, Section, Unit
from primarysource.openspecs import audit, sync
from primarysource.openspecs.site import SUPPLEMENTS

SETTINGS = ("PRIMARYSOURCE_", "NISTLIB_", "USBLIB_", "ITULIB_", "CVELIB_", "ZIMLORE_", "RFCLIB_")


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A PRIMARYSOURCE_HOME that is empty, with every other home setting of the machine removed."""
    for key in list(os.environ):
        if key.startswith(SETTINGS):
            monkeypatch.delenv(key)
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(root))
    return root


def _tree(root: Path) -> set[str]:
    return {str(p.relative_to(root)) for p in root.rglob("*")}


def _chm(root: Path) -> Path:
    page = "<html><head><title>{0}</title></head><body><h1>{0}</h1><p>{1}</p></body></html>"
    source = root / "Widget Help.chm"
    source.write_bytes(
        fx.build(
            {
                "#SYSTEM": fx.system("Widget Help", contents="toc.hhc"),
                "toc.hhc": fx.hhc([(1, "Widgets", ""), (2, "Turning", "html/turn.htm")]),
                "html/turn.htm": page.format("Turning", "Turn the amber knob.").encode(),
            }
        )
    )
    return source


def test_a_schema_bump_is_reported_stale_with_the_action_and_the_open_path_refuses_with_one(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    chm_home = home / "chm"
    store.import_file(chm_home, _chm(tmp_path))
    assert library.search("amber", home=chm_home).startswith("chm:")
    current = status.check(["chm"])[0]
    assert current.state == "ok"
    assert status.exit_code([current]) == 0

    monkeypatch.setattr(index, "SCHEMA_VERSION", index.SCHEMA_VERSION + 1)

    stale = status.check(["chm"])
    assert stale[0].state == "stale"
    assert status.exit_code(stale) == 1
    assert "action: primarysource chm index" in status.render(stale)
    assert [f.version for f in stale[0].files] == [index.SCHEMA_VERSION - 1]
    # the command itself, and the same fact for a program reading --json
    assert cli.main(["status", "chm", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["collections"][0]["indexes"][0]["action"] == "primarysource chm index"
    # the collection's own open path: an error that names the remedy, never an empty result
    with pytest.raises(LibError) as raised:
        library.search("amber", home=chm_home)
    assert raised.value.action


def test_status_creates_nothing_and_an_empty_home_is_exit_zero(home: Path) -> None:
    before = _tree(home.parent)
    statuses = status.check()
    assert _tree(home.parent) == before
    assert not (home / "chm").exists()
    assert {s.state for s in statuses} <= {"absent", "no-index"}
    assert status.exit_code(statuses) == 0
    assert "action: primarysource nist index" in status.render(statuses)


def test_a_folder_with_no_index_is_missing_and_names_the_command(home: Path) -> None:
    (home / "chm").mkdir()
    found = status.check(["chm"])[0]
    assert (found.state, found.action) == ("missing", "primarysource chm index")
    assert status.exit_code([found]) == 0


def test_a_file_that_is_not_an_index_could_not_be_checked(home: Path) -> None:
    (home / "chm").mkdir()
    (home / "chm" / "index.sqlite").write_bytes(b"this is not a database" * 10)
    found = status.check(["chm"])
    assert found[0].state == "unreadable"
    assert status.exit_code(found) == 2
    assert "not a SQLite database" in status.render(found)


def test_an_unknown_collection_is_an_error_with_a_hint() -> None:
    with pytest.raises(LibError, match="no collection named nosuch") as raised:
        status.check(["nosuch"])
    assert raised.value.hint == "primarysource collections"
    assert cli.main(["status", "nosuch"]) == 2


def test_an_index_stamped_by_an_older_schema_is_stale(home: Path) -> None:
    path = home / "w3c" / "index.sqlite"
    path.parent.mkdir()
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version = 1")
    conn.execute("CREATE TABLE t(x)")
    conn.commit()
    conn.close()
    found = status.check(["w3c"])[0]
    assert found.state == "stale"
    assert found.files[0].action == "primarysource w3c index"


def test_every_builtin_collection_has_a_status_probe_or_is_listed_as_having_no_index() -> None:
    names = set(registry.BUILTIN)
    both = set(status.INDEXED) & set(status.NO_INDEX)
    assert not both, f"in INDEXED and NO_INDEX: {sorted(both)}"
    uncovered = names - set(status.INDEXED) - set(status.NO_INDEX)
    assert not uncovered, (
        f"no status probe and not listed as index-free (add to primarysource/status.py): {sorted(uncovered)}"
    )
    stray = (set(status.INDEXED) | set(status.NO_INDEX)) - names
    assert not stray, f"status names a collection that is not registered: {sorted(stray)}"
    assert all(reason.strip() for reason in status.NO_INDEX.values())


def test_every_rebuild_command_names_a_registered_collection_command() -> None:
    for name, probe in status.INDEXED.items():
        commands = [probe.rebuild, *probe.per_file.values()]
        assert any(commands), f"{name} has no rebuild command at all"
        for command in filter(None, commands):
            words = command.split()
            assert words[:2] == ["python", "-m"] or words[0] == "primarysource", command
            if words[0] == "primarysource":
                assert words[1] == name or words[1] in registry.BUILTIN, command


# --- openspecs: catalogued is not synced, and discovery against the tables of contents --------------------------

BASE = "https://learn.microsoft.com/en-us/openspecs/"
ROOT_TOC = BASE + "toc.json"


def _toc(*items: tuple[str, str]) -> bytes:
    return json.dumps({"items": [{"href": href, "toc_title": title} for href, title in items]}).encode()


def _tree_of_tables() -> dict[str, bytes]:
    """Root -> two documents and a nested family table; the nested table lists a document in a sibling folder."""
    return {
        ROOT_TOC: _toc(
            ("/openspecs/windows_protocols/ms-aaa/aaaaaaaa-0000-0000-0000-000000000001", "[MS-AAA]: First"),
            ("/openspecs/windows_protocols/ms-bbb/bbbbbbbb-0000-0000-0000-000000000001", "[MS-BBB]: Second"),
            ("/openspecs/office_protocols/ms-ccc/cccccccc-0000-0000-0000-000000000001", "[MS-CCC]: Third"),
        ),
        BASE + "windows_protocols/ms-aaa/toc.json": _toc(
            ("aaaaaaaa-0000-0000-0000-000000000001", "[MS-AAA]: First"),
            ("aaaaaaaa-0000-0000-0000-000000000002", "1 Introduction"),
        ),
        BASE + "windows_protocols/ms-bbb/toc.json": _toc(
            ("bbbbbbbb-0000-0000-0000-000000000001", "[MS-BBB]: Second")
        ),
        BASE + "office_protocols/ms-ccc/toc.json": _toc(
            ("cccccccc-0000-0000-0000-000000000001", "[MS-CCC]: Third"),
            ("../ms-ddd/dddddddd-0000-0000-0000-000000000001", "[MS-DDD]: Fourth, listed by a sibling table"),
        ),
    }


SUPPLEMENT = SUPPLEMENTS[0].doc
EXPECTED = {"MS-AAA", "MS-BBB", "MS-CCC", "MS-DDD"}


def _serving(tables: dict[str, bytes]) -> Callable[[str, int], bytes]:
    def get(url: str, _limit: int) -> bytes:
        if url in tables:
            return tables[url]
        raise LibError(f"{url}: HTTP 404", "not in this test")

    return get


def test_a_document_in_the_table_of_contents_tree_is_in_the_catalogue_fetch_builds(tmp_path: Path) -> None:
    """Discovery regression: nothing the tables name, nested family tables included, may be left out."""
    sync.fetch_catalog(tmp_path, transport=_serving(_tree_of_tables()), environ={})
    recorded = json.loads((tmp_path / "catalog.json").read_text(encoding="utf-8"))
    assert set(recorded["documents"]) >= EXPECTED, sorted(EXPECTED - set(recorded["documents"]))
    assert {page["doc"] for page in recorded["pages"]} >= EXPECTED


def _catalogue_and_two_synced_pages(tmp_path: Path) -> Path:
    sync.fetch_catalog(tmp_path, transport=_serving(_tree_of_tables()), environ={})
    for page in sync.load_catalog(tmp_path):
        if page.doc == "MS-AAA":
            target = sync.page_file(tmp_path, page.doc, page.section)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps({"url": page.url, "blocks": ["invented text"]}), encoding="utf-8")
    return tmp_path


def test_catalogued_but_never_synced_documents_are_counted_and_named(tmp_path: Path) -> None:
    report = audit.unsynced(_catalogue_and_two_synced_pages(tmp_path))
    assert report.documents == 5  # the four above and the supplement `fetch` always adds
    assert report.unsynced == ("MS-BBB", "MS-CCC", "MS-DDD", SUPPLEMENT)
    by_family = {f.name: (f.synced, f.catalogued) for f in report.families}
    assert by_family["windows_protocols"] == (2, 3)
    assert by_family["office_protocols"] == (0, 2)


def test_the_status_of_openspecs_lists_unsynced_documents_offline(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = home / "openspecs"
    root.mkdir()
    _catalogue_and_two_synced_pages(root)

    def no_network(*_a: object) -> bytes:
        raise AssertionError("status without --upstream must not touch the network")

    found = status.check(["openspecs"], transport=no_network)[0]
    text = status.render([found])
    assert "4 of 5 catalogued documents have no synced page" in text
    assert f"first 4: MS-BBB, MS-CCC, MS-DDD, {SUPPLEMENT}" in text
    assert "action: primarysource openspecs sync --only MS-BBB" in text
    assert "windows_protocols: 2/3" in text
    assert found.data["unsynced_documents"] == ["MS-BBB", "MS-CCC", "MS-DDD", SUPPLEMENT]


def test_upstream_reports_what_learn_has_and_the_catalogue_lacks_and_the_reverse(
    home: Path,
) -> None:
    root = home / "openspecs"
    root.mkdir()
    _catalogue_and_two_synced_pages(root)
    recorded = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
    del recorded["documents"]["MS-DDD"]
    recorded["documents"]["MS-OLD"] = "[MS-OLD]: Only the catalogue has it"
    (root / "catalog.json").write_text(json.dumps(recorded), encoding="utf-8")

    found = status.check(["openspecs"], upstream=True, transport=_serving(_tree_of_tables()))
    diff = found[0].data["upstream"]
    assert diff["in_learn_not_in_catalogue"] == ["MS-DDD"]
    assert diff["in_catalogue_not_in_learn_tables"] == sorted(["MS-OLD", SUPPLEMENT])
    assert found[0].state == "stale"
    assert "in Learn but not in the catalogue: MS-DDD" in status.render(found)
    assert "action: primarysource openspecs fetch" in status.render(found)
    assert status.exit_code(found) == 1


def test_an_upstream_check_that_cannot_run_is_exit_two(home: Path) -> None:
    root = home / "openspecs"
    root.mkdir()
    _catalogue_and_two_synced_pages(root)
    found = status.check(["openspecs"], upstream=True, transport=_serving({}))
    assert "upstream check failed" in found[0].error
    assert status.exit_code(found) == 2


def test_the_upstream_check_reads_only_the_documented_hosts(tmp_path: Path) -> None:
    seen: list[str] = []
    tables = _tree_of_tables()

    def spy(url: str, limit: int) -> bytes:
        seen.append(url)
        return _serving(tables)(url, limit)

    sync.fetch_catalog(tmp_path, transport=_serving(tables), environ={})
    audit.upstream(tmp_path, transport=spy, environ={})
    assert seen[0] == ROOT_TOC
    assert all(url.startswith("https://learn.microsoft.com/") for url in seen)


def test_a_document_that_the_index_reads_is_still_a_core_document(home: Path) -> None:
    """A control for the fixture builders above: a real core index at the current version reads as current."""
    path = home / "w3c" / "index.sqlite"
    index.rebuild(
        path,
        [Document("d1", "Invented", Unit.BLOCK, (Section("1", "One", ("text",), 1),))],
        rebuild_command="primarysource w3c index",
    )
    assert status.check(["w3c"])[0].state == "ok"
