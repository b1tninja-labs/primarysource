"""dotnet: the fetch of the .NET runtime's ECMA-335 specifications and their import, over invented text."""

from __future__ import annotations

import io
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import IO

import pytest

from primarysource import registry
from primarysource.dotnet import catalogue, specs
from primarysource.dotnet.cli import import_specs
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library

FILES = {
    name: f"# Invented {name}\n\n## Widget table\n\nA widget has two cogs.\n".encode() for name in catalogue.DOCUMENTS
}
FILES[catalogue.LICENCE_FILE] = b"\xef\xbb\xbfInvented licence\n\nDo as you like.\n"
NO_WAIT = fetch.Throttle(interval=0, sleep=lambda _: None)


def _url(name: str) -> str:
    path = name if name == catalogue.LICENCE_FILE else f"{catalogue.DIRECTORY}/{name}"
    return f"{catalogue.REPOSITORY}/{catalogue.COMMIT}/{path}"


def _opener(served: dict[str, bytes]):  # type: ignore[no-untyped-def]
    def open_url(request: urllib.request.Request) -> IO[bytes]:
        if request.full_url not in served:
            raise urllib.error.URLError("no route")
        return io.BytesIO(served[request.full_url])

    return open_url


def test_the_fetch_reads_each_file_at_the_pinned_commit() -> None:
    served = {_url(name): data for name, data in FILES.items()}
    assert specs.fetch_files(_opener(served), NO_WAIT) == FILES
    assert len(catalogue.COMMIT) == 40 and catalogue.DIGEST is not None


def test_a_missing_or_huge_file_is_named() -> None:
    with pytest.raises(LibError, match="Ecma-335-Augments.md"):
        specs.fetch_files(_opener({}), NO_WAIT)
    big = {_url(name): b"x" * (specs.MAX_FILE_BYTES + 1) for name in FILES}
    with pytest.raises(LibError, match="over"):
        specs.fetch_files(_opener(big), NO_WAIT)


def test_the_files_import_through_the_shared_importer_and_read_by_ref(tmp_path: Path) -> None:
    tree = catalogue.SPEC.trees[0]
    pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(FILES))
    library = Library(replace(catalogue.SPEC, trees=(replace(tree, pins=(pin,)),)), tmp_path)
    [report] = import_specs(library, files=FILES)
    assert report.pinned and report.docs == len(catalogue.DOCUMENTS) + 1
    assert "two cogs" in library.read("dotnet:ecma-335-augments§Widget table")
    assert "dotnet:portable-pdb" in library.search("cogs")
    assert "Do as you like." in library.read("licence")


def test_files_that_are_not_the_pin_are_refused(tmp_path: Path) -> None:
    with pytest.raises(LibError, match="digest|sha256|pin"):
        import_specs(Library(catalogue.SPEC, tmp_path), files=FILES)


def test_the_collection_is_registered() -> None:
    assert registry.BUILTIN["dotnet"] == "primarysource.dotnet:COLLECTION"


def test_asking_for_help_with_import_fetches_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    from primarysource.dotnet import cli

    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("fetched")

    monkeypatch.setattr(cli, "import_specs", fail)
    with pytest.raises(SystemExit) as stopped:
        cli.main(["import", "--help"])
    assert stopped.value.code == 0
