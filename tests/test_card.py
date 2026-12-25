"""card: the shipped source list and which of its documents sit behind the terms gate, with no network and no text.

The list is checked for shape only, never fetched; the gate itself is tested in `test_terms.py` and `test_tcg.py`.
"""

from __future__ import annotations

from primarysource import registry
from primarysource.card import paths as card_paths
from primarysource.refdocs import load_sources


def test_the_shipped_source_list_is_pinned_and_only_the_unread_licence_is_gated() -> None:
    listed = load_sources(card_paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert {
        "pcsc3",
        "pcsc10",
        "pkcs11-3.1",
        "pkcs11-3.2",
        "pkcs11-base-3.0",
        "pkcs11-curr-3.0",
        "pkcs11-hist-3.0",
        "pkcs11-profiles-3.0",
        "gp-card-2.3.1",
    } <= set(by_id)
    for source in listed.sources:
        assert len(source.sha256) == 64, source.doc_id  # pinned: fetch refuses other bytes
        assert source.licence and source.publisher, source.doc_id
    # GlobalPlatform's licence agreement was not read, so the document is gated; PC/SC and OASIS download freely.
    assert [s.doc_id for s in listed.sources if s.restricted] == ["gp-card-2.3.1"]


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("card")
    assert (collection.prefix, collection.server, collection.cli) == (
        "card_",
        "primarysource.card.server:mcp",
        "primarysource.card.cli:main",
    )
