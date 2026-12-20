"""hvspec: the shipped source list is pinned, from Microsoft's repository only, and none is behind the terms gate.

Checked for shape only, never fetched.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

import pytest

from primarysource import registry
from primarysource.hvspec import paths as hvspec_paths
from primarysource.pdfcorpus.corpus import CorpusError
from primarysource.refdocs import load_sources


def test_the_shipped_source_list_is_pinned_and_names_the_tlfs_and_the_requirements_paper() -> None:
    listed = load_sources(hvspec_paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert {"tlfs-6.0b", "tlfs-5.0c", "tlfs-4.0b", "tlfs-3.0", "tlfs-2.0", "hv1-requirements"} == set(by_id)
    for source in listed.sources:
        assert len(source.sha256) == 64, source.doc_id
        assert source.licence and source.publisher == "Microsoft Corporation", source.doc_id
        assert urlsplit(source.urls[0]).path.startswith("/MicrosoftDocs/Virtualization-Documentation/raw/live/tlfs/")
        assert not source.restricted
    # only the newest TLFS is `final`; the older ones say what supersedes them
    assert [s.doc_id for s in listed.sources if s.status == "superseded"] == [
        "tlfs-5.0c",
        "tlfs-4.0b",
        "tlfs-3.0",
        "tlfs-2.0",
    ]


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("hvspec")
    assert (collection.prefix, collection.server, collection.cli) == (
        "hvspec_",
        "primarysource.hvspec.server:mcp",
        "primarysource.hvspec.cli:main",
    )


def test_the_first_use_fetch_runs_once_when_the_corpus_is_missing_and_not_when_the_network_is_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from primarysource import refdocs
    from primarysource.hvspec import spec as hvspec_spec
    from primarysource.pdfcorpus.server import CorpusServer

    monkeypatch.setenv("PRIMARYSOURCE_HVSPEC_CORPUS", str(tmp_path / "corpus"))
    monkeypatch.setenv("PRIMARYSOURCE_HVSPEC_HOME", str(tmp_path))
    assert hvspec_spec.SPEC.autofetch is not None
    calls: list[tuple[str, ...]] = []

    def fake(spec: object, sources_file: Path, home: Path, transport: object = None) -> None:
        calls.append((sources_file.name, home.name))

    monkeypatch.setattr(refdocs, "autofetch", fake)
    with pytest.raises(CorpusError) as raised:
        CorpusServer(hvspec_spec.SPEC).outline("tlfs-6.0b")
    assert calls == [("sources.toml", tmp_path.name)]
    assert "primarysource hvspec fetch" in str(raised.value.action)  # the hook fetched nothing here: the error stays


def test_the_real_first_use_fetch_stands_down_when_the_network_is_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from primarysource import refdocs
    from primarysource.hvspec import spec as hvspec_spec

    monkeypatch.setenv("PRIMARYSOURCE_HVSPEC_NETWORK", "offline")

    def never(url: str, max_bytes: int) -> bytes:
        raise AssertionError(f"asked for {url}")

    refdocs.autofetch(hvspec_spec.SPEC, hvspec_paths.sources_file(), tmp_path, never)
    assert not (tmp_path / "raw").exists()
