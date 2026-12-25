"""A tree that is not one archive (`TreeSpec.fetch_tar`) is fetched and packed by every import, not only by its
command line: first use, `Library.import_edition`, and under the network settings. Invented text only."""

from __future__ import annotations

import io
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import IO

import pytest

from primarysource.errors import LibError
from primarysource.pkgdocs import fetch, store
from primarysource.pkgdocs.runtime import Library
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
