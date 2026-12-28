"""Import, refs, read, outline, search, cite and status over a synthesised one-tree collection."""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path

import pytest
from cursor_check import follow_list, follow_read
from pkgdocs_fixture import (
    COMMIT,
    FILES,
    INCLUDE,
    OTHER,
    URL,
    installed_library,
    make_spec,
    make_tar,
    manifest_for,
    no_wait,
    online_without_network,
    opener_for,
)

from primarysource.errors import LibError
from primarysource.model import Unit, span_hash
from primarysource.pkgdocs import fetch, index, serving, store
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.runtime import Build, Library, Pin


def footer(text: str, key: str) -> str:
    for line in text.splitlines():
        if line.startswith(f"{key}: "):
            return line[len(key) + 2 :]
    return ""


def test_an_import_installs_an_edition_and_reports_what_it_did(tmp_path: Path) -> None:
    digest = manifest_for(FILES, INCLUDE)
    library = Library(make_spec(digest), tmp_path / "home")
    [report] = library.import_edition(opener=opener_for({URL: make_tar(FILES)}), throttle=no_wait())
    assert (report.tree, report.commit, report.docs, report.pinned) == ("main", COMMIT, 2, True)
    assert report.files_sha256 == digest and report.skipped == {
        "link, directory or special file": 1,
        "not selected": 1,
    }
    root = tmp_path / "home" / "demo" / "main" / COMMIT
    record = json.loads((root / "edition.json").read_text(encoding="utf-8"))
    assert record["licence"]["spdx"] == "CC0-1.0" and record["files_sha256"] == digest and record["docs"] == 2
    assert [p.name for p in (tmp_path / "home" / "demo" / "main").iterdir()] == [COMMIT], "no staging left behind"
    status = library.status()
    assert "licence: CC0-1.0 (layer)" in status and f"v1 {COMMIT[:12]} 2026-01-01: imported" in status


def test_a_wrong_pin_installs_nothing_and_an_unpinned_edition_needs_consent(tmp_path: Path) -> None:
    opener = opener_for({URL: make_tar(FILES)})
    wrong = Library(make_spec("0" * 64), tmp_path / "home")
    with pytest.raises(LibError, match="not the .* pinned"):
        wrong.import_edition(opener=opener, throttle=no_wait())
    assert not (tmp_path / "home" / "demo" / "main").exists() or not any(
        (tmp_path / "home" / "demo" / "main").iterdir()
    )
    unpinned = Library(make_spec(None), tmp_path / "home2")
    with pytest.raises(LibError, match="no recorded digest") as caught:
        unpinned.import_edition(opener=opener, throttle=no_wait())
    assert "--allow-unpinned" in caught.value.hint
    [report] = unpinned.import_edition(opener=opener, throttle=no_wait(), allow_unpinned=True)
    assert not report.pinned


def test_import_selects_trees_and_commits_and_reads_a_downloaded_archive(tmp_path: Path) -> None:
    library = Library(make_spec(manifest_for(FILES, INCLUDE)), tmp_path / "home")
    with pytest.raises(LibError, match="no tree named 'x'"):
        library.import_edition("x")
    with pytest.raises(LibError, match="not one pinned edition"):
        library.import_edition(commit="deadbeef", opener=opener_for({}))
    path = tmp_path / "local.tar.gz"
    path.write_bytes(make_tar(FILES))
    [report] = library.import_edition("main", "v1", str(path))
    assert report.commit == COMMIT
    bad = tmp_path / "bad.tar.gz"
    bad.write_bytes(make_tar({**FILES, "docs/alpha.md": b"# changed\n"}))
    with pytest.raises(LibError, match="not the .* pinned"):
        library.import_edition("main", None, str(bad))


def test_a_build_that_repeats_a_document_id_is_refused(tmp_path: Path) -> None:
    spec = make_spec(None)
    tree = spec.trees[0]

    def twice(files: Mapping[str, bytes], pin: Pin) -> Build:
        doc = Doc(
            "same",
            "Same",
            Unit.BLOCK,
            (Sec("1", "S", 1, "s"),),
        )
        return Build((doc, doc))

    broken = replace(spec, trees=(replace(tree, build=twice),))
    with pytest.raises(LibError, match="duplicate document ids: same"):
        Library(broken, tmp_path).import_edition(
            opener=opener_for({URL: make_tar(FILES)}), throttle=no_wait(), allow_unpinned=True
        )


def test_a_section_is_found_by_id_anchor_title_or_a_unique_part_of_a_title(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    by_id = library.read("demo:alpha§1.1")
    assert "Text about gaskets and sprockets." in by_id
    assert library.read("alpha#first-part").splitlines()[0] == "## 1.1 First part"
    assert library.read("alpha§first PART:").splitlines()[0] == "## 1.1 First part"
    assert "repeated heading" not in library.read("alpha§1.1")
    assert library.read("alpha§Notes").startswith("### 1.2.1 Notes")
    repeated = library.read("alpha§First part")
    assert footer(repeated, "warning") == "2 sections are titled 'First part'; the first was read"


def test_an_ambiguous_or_unknown_section_is_an_error_that_lists_the_candidates(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    with pytest.raises(LibError, match="'part' matches 3 sections") as caught:
        library.read("alpha§part")
    assert "1.1 First part" in caught.value.hint and "1.2 Second part" in caught.value.hint
    with pytest.raises(LibError, match="no section 'Frist part'") as typo:
        library.read("alpha§Frist part")
    assert "First part" in typo.value.hint
    with pytest.raises(LibError, match="no document 'alfa'") as doc:
        library.read("alfa§1")
    assert "alpha" in doc.value.hint


def test_a_block_is_addressed_by_pilcrow_and_a_missing_one_is_an_error(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    second = library.read("demo:alpha§1.1¶2")
    assert second.startswith("Another paragraph on gaskets.\n\ncite: ")
    assert footer(second, "span") == span_hash("Another paragraph on gaskets.")
    assert footer(second, "cite").startswith(f"demo:alpha@{COMMIT[:12]}§1.1¶2 -- ")
    with pytest.raises(LibError, match="has 2 blocks; there is no ¶3"):
        library.read("alpha§1.1¶3")


def test_an_escaped_hash_in_a_title_a_collection_prefix_aliases_and_bare_numbers_resolve(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    assert "Hash in a title." in library.read("beta§C%23 notes")
    assert library.read("a§1.1") == library.read("alpha§1.1")
    assert library.read("demo:1.1") == library.read("alpha§1.1"), "a bare section number finds its document by alias"
    assert library.read("DEMO:alpha§1.1") == library.read("alpha§1.1")
    with pytest.raises(LibError, match="not a ref"):
        library.read("???")
    with pytest.raises(LibError, match="line range is not a ref"):
        library.read("alpha:1-5")


def test_an_edition_is_chosen_by_commit_prefix_or_label(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    assert library.read(f"alpha@{COMMIT[:7]}§1.1") == library.read("alpha§1.1")
    assert library.read("alpha@v1§1.1") == library.read("alpha§1.1")
    with pytest.raises(LibError, match="no imported edition matches 'dead'"):
        library.read("alpha@dead§1.1")
    assert footer(library.read("1.1@aaaaaa"), "cite").startswith(f"demo:alpha@{COMMIT[:12]}§1.1")


def test_a_section_includes_its_subsections_and_paging_follows_next_without_loss(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    whole = library.read("alpha§1", max_tokens=5000)
    for text in ("# 1 Alpha", "## 1.1 First part", "### 1.2.1 Notes", "A repeated heading."):
        assert text in whole
    pieces, refs = follow_read(lambda ref: library.read(ref, max_tokens=8), "alpha§1")
    assert "\n\n".join(pieces) == whole.split("\n\ncite:")[0]
    assert len(pieces) > 3 and all(r.startswith(f"demo:alpha@{COMMIT[:12]}§1¶") for r in refs[1:])
    # a ¶ read starts at that block of the section and runs on through its subsections
    own = library.read("alpha§1.1¶2", max_tokens=5000)
    assert own.startswith("Another paragraph on gaskets.")
    assert footer(library.read("alpha§1.1¶2", max_tokens=1), "cite").startswith(f"demo:alpha@{COMMIT[:12]}§1.1¶2 ")


def test_cite_gives_the_licence_the_source_file_and_the_span_hash_of_the_cited_text(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    text = library.cite("alpha§1.1")
    line = text.splitlines()[0]
    assert 'Alpha, "First part" §1.1' in line and "docs/alpha.md" in line and "licence CC0-1.0 (CC0)" in line
    assert f"commit {COMMIT[:12]}" in line
    expected = span_hash("Text about gaskets and sprockets.\n\nAnother paragraph on gaskets.")
    assert footer(text, "span") == expected
    assert library.cite("alpha§1.1¶1").endswith(f"span: {span_hash('Text about gaskets and sprockets.')}\n")


def test_outline_lists_sections_with_refs_and_pages(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    text = library.outline("alpha")
    assert text.splitlines()[0] == "Alpha"
    assert f"    1.2.1  Notes  [1]  demo:alpha@{COMMIT[:12]}§1.2.1" in text
    paged = library.outline("alpha", max_tokens=20)
    assert footer(paged, "next").startswith("start=")
    rows = follow_list(lambda start: library.outline("alpha", start=start, max_tokens=20))
    assert [r for r in rows if r != "Alpha"] == text.split("\n\ncite:")[0].splitlines()[1:]
    with pytest.raises(LibError, match="not a ref"):
        library.outline("")


def test_docs_lists_ids_and_titles_and_filters_by_prefix(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    assert library.docs().splitlines()[:2] == ["alpha  Alpha", "beta  Beta"]
    assert library.docs("be").splitlines()[0] == "beta  Beta"
    assert library.docs("zz").startswith("no documents with an id starting 'zz'")
    assert "next: start=1" in library.docs(limit=1)
    assert (
        follow_list(lambda start: library.docs(limit=1, start=start)) == library.docs().split("\n\n")[0].splitlines()
    )


def test_search_ranks_sections_sanitises_operators_and_relaxes_with_a_note(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    found = library.search("sprockets gaskets")
    first = found.splitlines()[0]
    assert first.startswith(f"demo:alpha@{COMMIT[:12]}§1.1: Alpha / First part -- ")
    assert "[sprockets]" in first and not footer(found, "relaxed")
    for hostile in ('"', "AND OR NOT", "NEAR(", "a*b", "col:val", "-x", "' OR 1=1 --"):
        library.search(hostile + " sprockets")  # must not raise
    relaxed = library.search("sprockets zebra")
    assert "§1.1" in relaxed and footer(relaxed, "relaxed")
    assert library.search("zebra").startswith("no sections matched")
    with pytest.raises(LibError, match="nothing to search for"):
        library.search("!!! ???")


def test_search_pages_filters_by_document_prefix_and_treats_like_wildcards_literally(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    everything = library.search("part notes sprockets intro", limit=2)
    assert footer(everything, "next") == "start=2"
    second = library.search("part notes sprockets intro", limit=2, start=2)
    assert second.splitlines()[0] not in everything
    assert "alpha" not in library.search("intro", doc_prefix="beta")
    assert library.search("intro", doc_prefix="%").startswith("no sections matched")
    assert library.search("intro", doc_prefix="_eta").startswith("no sections matched")


def test_nothing_imported_is_an_error_with_the_remedy_never_an_empty_result(tmp_path: Path) -> None:
    library = Library(make_spec(None), tmp_path / "empty")
    calls: list[Callable[[], str]] = [
        lambda: library.read("alpha§1"),
        lambda: library.docs(),
        lambda: library.search("x"),
    ]
    for call in calls:
        with pytest.raises(LibError, match="Demo documents is not imported") as caught:
            call()
        assert (
            caught.value.action == "primarysource demo import"
            and caught.value.hint == "demo_status says what is pinned"
        )
    assert "not imported" in library.status()


def test_the_default_home_follows_the_environment_and_a_reimport_replaces_the_edition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "env-home"))
    spec = make_spec(manifest_for(FILES, INCLUDE))
    library = Library(spec)
    library.import_edition(opener=opener_for({URL: make_tar(FILES)}), throttle=no_wait())
    assert (tmp_path / "env-home" / "demo" / "main" / COMMIT / "edition.json").is_file()
    library.import_edition(opener=opener_for({URL: make_tar(FILES)}), throttle=no_wait())
    assert [p.name for p in (tmp_path / "env-home" / "demo" / "main").iterdir()] == [COMMIT]


def test_a_damaged_edition_is_reported_by_the_one_asked_for_and_skipped_in_listings(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    root = tmp_path / "home" / "demo" / "main" / COMMIT
    (root / "index.json").write_text("not json", encoding="utf-8")
    assert store.installed(tmp_path / "home" / "demo" / "main") == []
    with pytest.raises(LibError, match="damaged"):
        store.Edition(root)
    with pytest.raises(LibError, match="is not imported"):
        library.read("alpha§1")


def test_an_unreadable_stored_document_is_a_liberror_with_the_remedy(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    root = tmp_path / "home" / "demo" / "main" / COMMIT
    (root / "docs" / "00001.json").write_text('{"id": "alpha"}', encoding="utf-8")
    with pytest.raises(LibError, match="damaged") as caught:
        library.read("alpha§1")
    assert caught.value.action == "primarysource demo import"
    (root / "docs" / "00001.json").unlink()
    with pytest.raises(LibError, match="unreadable"):
        library.read("alpha§1")


def test_store_refuses_a_commit_that_is_not_hex_and_find_reports_ambiguity(tmp_path: Path) -> None:
    base = tmp_path / "b"
    with pytest.raises(LibError, match="not a commit id"):
        store.write_edition(base, "../evil", {}, [])
    doc = Doc("d", "D", Unit.BLOCK, (Sec("1", "S", 1, "s", ("x",)),))
    store.write_edition(base, "ab12" + "0" * 36, {"imported": "1"}, [doc])
    store.write_edition(base, "ab34" + "0" * 36, {"imported": "2"}, [doc])
    assert store.find(base, None, "demo", "h").commit.startswith("ab34")
    assert store.find(base, "ab12", "demo", "h").commit.startswith("ab12")
    with pytest.raises(LibError, match="matches more than one"):
        store.find(base, "ab", "demo", "h")
    with pytest.raises(LibError, match="no imported edition of demo"):
        store.find(base, "ff", "demo", "h")


def test_two_imports_in_the_same_second_are_ordered_by_install_not_by_commit_name(tmp_path: Path) -> None:
    base = tmp_path / "b"
    doc = Doc("d", "D", Unit.BLOCK, (Sec("1", "S", 1, "s", ("x",)),))
    older = store.write_edition(base, "aa" + "0" * 38, {"imported": "2026-01-01T00:00:00+00:00"}, [doc])
    newer = store.write_edition(base, "bb" + "0" * 38, {"imported": "2026-01-01T00:00:00+00:00"}, [doc])
    os.utime(older / store.RECORD, ns=(1_000_000_000, 1_000_000_000))
    os.utime(newer / store.RECORD, ns=(2_000_000_000, 2_000_000_000))
    assert [e.commit[:2] for e in store.installed(base)] == ["bb", "aa"]  # the newest install first, tie or not


def test_the_index_refuses_a_missing_file_and_a_different_schema(tmp_path: Path) -> None:
    edition = tmp_path / "demo" / "main" / "ab12"
    edition.mkdir(parents=True)
    with pytest.raises(LibError, match="no index at") as missing:
        index.search(edition / "gone.sqlite", "x")
    assert missing.value.action == "primarysource demo index"
    path = edition / "index.sqlite"
    doc = Doc("d", "D", Unit.BLOCK, (Sec("1", "S", 1, "s", ("hello world",)),))
    assert index.build(path, [doc]) == 1
    hits, relaxed = index.search(path, "hello")
    assert [(h.doc, h.section) for h in hits] == [("d", "1")] and not relaxed
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA user_version = 99")
    with pytest.raises(LibError, match="schema version 99") as older:
        index.search(path, "hello")
    assert older.value.action == "primarysource demo index"
    path.write_bytes(b"this is not a database" * 100)
    with pytest.raises(LibError, match="not a readable index") as broken:
        index.search(path, "hello")
    assert broken.value.action == "primarysource demo index"


def test_the_action_for_an_older_index_is_a_command_that_fixes_it_from_the_stored_documents(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    library = installed_library(tmp_path)
    path = tmp_path / "home" / "demo" / "main" / COMMIT / store.SEARCH
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA user_version = 1")
    with pytest.raises(LibError, match="schema version 1") as older:
        library.search("alpha")
    assert older.value.action == "primarysource demo index"
    assert serving.run(library.spec, ["index"], library) == 0
    assert "documents" in capsys.readouterr().out
    assert "demo:" in library.search("alpha")


def test_reindex_with_nothing_imported_names_the_import(tmp_path: Path) -> None:
    library = Library(make_spec(manifest_for(FILES, INCLUDE)), tmp_path / "home")
    with pytest.raises(LibError, match="nothing is imported") as caught:
        library.reindex()
    assert caught.value.action == "primarysource demo import"


def test_other_commits_are_listed_by_status_and_not_hidden(tmp_path: Path) -> None:
    library = installed_library(tmp_path)
    other = Library(make_spec(manifest_for(FILES, INCLUDE), commit=OTHER), tmp_path / "home")
    other.import_edition(opener=opener_for({URL: make_tar(FILES)}), throttle=no_wait())
    assert f"other imported commits: {COMMIT[:12]}" in other.status()
    assert fetch.manifest_digest({}) in {fetch.manifest_digest({})}
    assert library.read("alpha§1.1")


def test_search_over_several_editions_takes_turns_and_prefers_sections_with_every_word(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = installed_library(tmp_path)
    ((tree, edition),) = library._editions()
    monkeypatch.setattr(library, "_editions", lambda: [(tree, edition), (tree, edition)])

    def answers(*results: tuple[list[tuple[str, float]], bool]) -> None:
        queue = iter(results)

        def fake(*args: object, **kwargs: object) -> tuple[list[index.Hit], bool]:
            rows, relaxed = next(queue)
            return [index.Hit("alpha", section, "title", "words", score) for section, score in rows], relaxed

        monkeypatch.setattr(index, "search", fake)

    def sections(text: str) -> list[str]:
        return [line.split("§")[1].split(":")[0] for line in text.split("\n\n")[0].splitlines()]

    # the second index scores on a smaller scale: its best hit still comes before the first index's second
    answers(([("1", 9.0), ("1.1", 8.0)], False), ([("1.2", 0.5)], False))
    assert sections(library.search("x")) == ["1", "1.2", "1.1"]
    # windows follow on without a skip or a repeat
    both = ([("1", 9.0), ("1.1", 8.0)], False), ([("1.2", 0.5)], False)
    answers(*both)
    first = sections(library.search("x", limit=2))
    answers(*both)
    assert first + sections(library.search("x", limit=2, start=2)) == ["1", "1.2", "1.1"]
    answers(([("1", 9.0)], True), ([("1.2", 0.5)], False))
    found = library.search("x")
    assert sections(found) == ["1.2"] and not footer(found, "relaxed")
    answers(([("1", 9.0)], True), ([], False))
    assert footer(library.search("x"), "relaxed")


# -- first use: asking for something fetches the pinned edition when nothing is installed -------------------------


def first_use_library(tmp_path: Path, seen: list[str], *, served: bool = True) -> Library:
    archives = {URL: make_tar(FILES)} if served else {}
    return Library(
        make_spec(manifest_for(FILES, INCLUDE)),
        tmp_path / "home",
        opener=opener_for(archives, seen),
        throttle=no_wait(),
    )


def test_first_use_fetches_the_pinned_edition_and_then_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    seen: list[str] = []
    library = first_use_library(tmp_path, seen)
    assert "Text about gaskets and sprockets." in library.read("alpha§1.1")
    assert seen == [URL]
    assert (tmp_path / "home" / "demo" / "main" / COMMIT / "edition.json").is_file()
    assert not (tmp_path / "home" / "demo" / ".import.lock").exists(), "the lock is released"


def test_first_use_serves_every_verb_that_reads_and_a_second_call_does_not_fetch_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    seen: list[str] = []
    library = first_use_library(tmp_path, seen)
    assert library.docs().startswith("alpha  Alpha")
    assert library.outline("alpha") and library.search("gaskets") and library.cite("alpha§1.1")
    assert library.read("alpha§1.1")
    assert seen == [URL], "one download, however many calls"


def test_first_use_names_an_edition_the_pin_covers_and_ignores_one_it_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    seen: list[str] = []
    library = first_use_library(tmp_path, seen)
    with pytest.raises(LibError, match="no imported edition matches 'deadbeef'"):
        library.read("alpha@deadbeef§1.1")
    assert seen == [], "a commit no pin covers fetches nothing"
    assert "Text about gaskets" in library.read(f"alpha@{COMMIT[:8]}§1.1")
    assert seen == [URL]


@pytest.mark.parametrize("setting", ["PRIMARYSOURCE_NETWORK=offline", "PRIMARYSOURCE_READONLY=1"])
def test_first_use_does_nothing_offline_or_read_only_and_the_not_imported_error_stands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    name, _, value = setting.partition("=")
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.setenv(name, value)
    seen: list[str] = []
    library = first_use_library(tmp_path, seen)
    with pytest.raises(LibError, match="Demo documents is not imported") as caught:
        library.read("alpha§1")
    assert (
        caught.value.action == "primarysource demo import" and caught.value.hint == "demo_status says what is pinned"
    )
    assert seen == [] and not (tmp_path / "home").exists()


def test_the_settings_are_read_at_each_call_not_cached(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    library = first_use_library(tmp_path, seen)
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    with pytest.raises(LibError, match="is not imported"):
        library.docs()
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    assert library.docs().startswith("alpha  Alpha")


def test_a_failing_first_use_fetch_leaves_the_original_error_and_nothing_half_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    seen: list[str] = []
    library = first_use_library(tmp_path, seen, served=False)  # every request fails like a network
    with pytest.raises(LibError, match="Demo documents is not imported") as caught:
        library.read("alpha§1")
    assert caught.value.action == "primarysource demo import"
    assert seen, "the fetch was tried"
    assert store.installed(tmp_path / "home" / "demo" / "main") == []
    refused = Library(
        make_spec("0" * 64),  # the bytes do not match the pin: a refusal, swallowed the same way
        tmp_path / "home2",
        opener=opener_for({URL: make_tar(FILES)}),
        throttle=no_wait(),
    )
    with pytest.raises(LibError, match="is not imported"):
        refused.search("gaskets")
    unpinned = Library(
        make_spec(None), tmp_path / "home3", opener=opener_for({URL: make_tar(FILES)}), throttle=no_wait()
    )
    with pytest.raises(LibError, match="is not imported"):
        unpinned.docs()


def test_status_never_fetches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    seen: list[str] = []
    library = first_use_library(tmp_path, seen)
    assert "not imported" in library.status()
    assert seen == [] and not (tmp_path / "home").exists()


def test_a_gated_tree_is_not_fetched_until_its_terms_variable_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.delenv("PRIMARYSOURCE_DEMO_ACCEPT_TERMS", raising=False)
    seen: list[str] = []
    spec = replace(make_spec(manifest_for(FILES, INCLUDE)), gated_trees=frozenset({"main"}), publisher="Demo Org")
    library = Library(spec, tmp_path / "home", opener=opener_for({URL: make_tar(FILES)}, seen), throttle=no_wait())
    with pytest.raises(LibError, match="PRIMARYSOURCE_DEMO_ACCEPT_TERMS"):
        library.read("alpha§1")
    assert seen == []
    monkeypatch.setenv("PRIMARYSOURCE_DEMO_ACCEPT_TERMS", "1")
    assert "gaskets" in library.read("alpha§1.1")
    assert seen == [URL]


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)
