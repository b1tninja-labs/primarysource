"""Make the project root importable when pytest is run from anywhere."""

from __future__ import annotations

from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def _no_shipped_curated_registries(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """The iana tests count what is imported; the curated files shipped with the package must not join them. A test
    of the shipped files points `curation.DIR` back at the package (tests/test_iana_curated.py)."""
    from primarysource.iana import curation

    saved = curation.DIR
    curation.DIR = tmp_path_factory.mktemp("no-curated")
    curation.load.cache_clear()
    try:
        yield
    finally:
        curation.DIR = saved
        curation.load.cache_clear()
