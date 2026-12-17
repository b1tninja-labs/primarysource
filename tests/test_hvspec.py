"""hvspec: the shipped source list is pinned, from Microsoft's repository only, and none is behind the terms gate.

Checked for shape only, never fetched.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from primarysource import registry
from primarysource.hvspec import paths as hvspec_paths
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
