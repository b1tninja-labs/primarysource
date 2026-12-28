"""A tree that is not one archive (`TreeSpec.fetch_tar`) is fetched and packed by every import, not only by its
command line: first use, `Library.import_edition`, and under the network settings. Invented text only."""

from __future__ import annotations

import io
import urllib.request
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import IO

import pytest

from primarysource.archfmt import cli as archfmt_cli
from primarysource.archfmt import sources as archfmt_sources
from primarysource.archfmt.catalogue import SPEC as ARCHFMT
from primarysource.dotnet import catalogue as dotnet_catalogue
from primarysource.dotnet import cli as dotnet_cli
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch, store
from primarysource.pkgdocs.runtime import Library, Spec
from primarysource.sysvabi import cli as sysvabi_cli
from primarysource.sysvabi import gabi
from primarysource.sysvabi.catalogue import SPEC as SYSVABI
from primarysource.truststore import catalogue, cli, sources

HEADER = b"""/*!
    @function WidgetCopyCertificates
    @abstract Lists widgets.
 */
int WidgetCopyCertificates(void);
"""
FILES = {path: HEADER for path in sources.FILES["apple"][2]}


def _library(home: Path, seen: list[str]) -> Library:
    served = dict.fromkeys(sources.urls("apple"), HEADER)

    def open_url(request: urllib.request.Request) -> IO[bytes]:
        seen.append(request.full_url)
        return io.BytesIO(served[request.full_url])

    tree = catalogue.SPEC.trees[0]
    pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(FILES))
    spec = replace(catalogue.SPEC, trees=(replace(tree, pins=(pin,)),))
    return Library(spec, home, opener=open_url, throttle=fetch.Throttle(interval=0, sleep=lambda _: None))


def test_first_use_of_a_packed_tree_fetches_each_file_and_installs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    seen: list[str] = []
    library = _library(tmp_path, seen)
    assert "Lists widgets." in library.read("truststore:SecTrustSettings§WidgetCopyCertificates")
    assert seen == sources.urls("apple")
    assert store.installed(tmp_path / "truststore" / "apple")


@pytest.mark.parametrize("setting", ["PRIMARYSOURCE_NETWORK=offline", "PRIMARYSOURCE_READONLY=1"])
def test_the_import_command_of_a_packed_tree_obeys_the_network_settings(
    monkeypatch: pytest.MonkeyPatch, setting: str, capsys: pytest.CaptureFixture[str]
) -> None:
    name, _, value = setting.partition("=")
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.setenv(name, value)
    monkeypatch.setattr(sources, "fetch_tar", lambda tree, *args: pytest.fail(f"fetched {tree}"))
    assert cli.main(["import", "--tree", "apple"]) == 1
    assert "truststore" in capsys.readouterr().err


def test_a_packed_fetch_that_fails_is_reported_and_installs_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")

    def down(request: urllib.request.Request) -> IO[bytes]:
        raise OSError("down")

    library = _library(tmp_path, [])
    library._opener = down
    with pytest.raises(LibError, match="is not imported"):
        library.docs()
    assert store.installed(tmp_path / "truststore" / "apple") == []


MARKDOWN = b"# Widget format\n\nA widget is three bytes.\n"
PAGE = b"<html><body><h1>Widgets</h1><p>A widget is three bytes.</p></body></html>"


def _snappy() -> tuple[Spec, str, dict[str, bytes], dict[str, bytes]]:
    paths = archfmt_sources.FILES["snappy"][2]
    files = dict.fromkeys(paths, MARKDOWN)
    return ARCHFMT, "snappy", files, dict(zip(archfmt_sources.urls("snappy"), files.values(), strict=True))


def _dotnet() -> tuple[Spec, str, dict[str, bytes], dict[str, bytes]]:
    base = f"{dotnet_catalogue.REPOSITORY}/{dotnet_catalogue.COMMIT}/"
    paths = {name: f"{dotnet_catalogue.DIRECTORY}/{name}" for name in dotnet_catalogue.DOCUMENTS}
    paths[dotnet_catalogue.LICENCE_FILE] = dotnet_catalogue.LICENCE_FILE
    files = dict.fromkeys(paths, MARKDOWN)
    return dotnet_catalogue.SPEC, "specs", files, {base + path: MARKDOWN for path in paths.values()}


def _gabi() -> tuple[Spec, str, dict[str, bytes], dict[str, bytes]]:
    files = {
        "contents.html": b'<a href="ch4.intro.html">Widgets</a>',
        "ch4.intro.html": PAGE,
        "revision.html": PAGE,
    }
    return SYSVABI, "gabi", files, {gabi.BASE + name: data for name, data in files.items()}


@pytest.mark.parametrize("case", [_snappy, _dotnet, _gabi])
def test_first_use_installs_each_other_packed_tree(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: Callable[[], tuple[Spec, str, dict[str, bytes], dict[str, bytes]]],
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.setenv("PRIMARYSOURCE_SYSVABI_ACCEPT_TERMS", "1")
    spec, name, files, served = case()
    seen: list[str] = []

    def open_url(request: urllib.request.Request) -> IO[bytes]:
        seen.append(request.full_url)
        return io.BytesIO(served[request.full_url])

    tree = next(t for t in spec.trees if t.name == name)
    pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(files))
    spec = replace(spec, trees=(replace(tree, pins=(pin,)),))
    throttle = fetch.Throttle(interval=0, sleep=lambda _: None)
    library = Library(spec, tmp_path, opener=open_url, throttle=throttle)
    assert library.docs()
    assert sorted(seen) == sorted(served)
    assert store.installed(tmp_path / spec.name / name)


@pytest.mark.parametrize("setting", ["PRIMARYSOURCE_NETWORK=offline", "PRIMARYSOURCE_READONLY=1"])
@pytest.mark.parametrize(
    ("main", "argv"),
    [
        (archfmt_cli.main, ["import", "--tree", "snappy"]),
        (dotnet_cli.main, ["import"]),
        (sysvabi_cli.main, ["import", "--tree", "gabi"]),
    ],
)
def test_the_other_packed_imports_make_no_request(
    monkeypatch: pytest.MonkeyPatch,
    setting: str,
    main: Callable[[list[str]], int],
    argv: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    name, _, value = setting.partition("=")
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    monkeypatch.setenv("PRIMARYSOURCE_SYSVABI_ACCEPT_TERMS", "1")
    monkeypatch.setenv(name, value)

    def refuse(source: fetch.Source) -> fetch.Opener:
        pytest.fail(f"asked for {source.url}")

    monkeypatch.setattr(fetch, "_default_opener", refuse)
    assert main([*argv, "--allow-unpinned"]) == 1
    assert "source" in capsys.readouterr().err
