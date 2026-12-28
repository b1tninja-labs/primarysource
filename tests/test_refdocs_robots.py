"""Shipped source lists that have `robots.txt` read before a fetch. An invented transport: nothing is requested."""

from __future__ import annotations

from urllib.parse import urlsplit

import pytest

from primarysource import refdocs
from primarysource.amd import paths as amd_paths
from primarysource.card import paths as card_paths
from primarysource.errors import LibError
from primarysource.globalplatform import paths as globalplatform_paths
from primarysource.itur import paths as itur_paths
from primarysource.mips import paths as mips_paths
from primarysource.pcsc import paths as pcsc_paths
from primarysource.pkcs11 import paths as pkcs11_paths
from primarysource.tcg import paths as tcg_paths
from primarysource.unicode import paths as unicode_paths

LISTS = {
    "amd": amd_paths.sources_file,
    "card": card_paths.sources_file,
    "globalplatform": globalplatform_paths.sources_file,
    "itur": itur_paths.sources_file,
    "mips": mips_paths.sources_file,
    "pcsc": pcsc_paths.sources_file,
    "pkcs11": pkcs11_paths.sources_file,
    "tcg": tcg_paths.sources_file,
    "unicode": unicode_paths.sources_file,
}


@pytest.mark.parametrize("name", LISTS)
def test_the_shipped_list_has_robots_txt_read_first_and_a_disallowed_address_is_not_requested(name: str) -> None:
    listed = refdocs.load_sources(LISTS[name]())
    requested: list[str] = []

    def transport(url: str, limit: int) -> bytes:
        requested.append(url)
        return b"User-agent: *\nDisallow: /\n"

    fetcher = refdocs.new_fetcher(listed.hosts, name, transport, 0, listed.robots, listed.robots_open)
    first = {urlsplit(s.urls[0]).hostname: s.urls[0] for s in reversed(listed.sources) if s.urls}
    assert first
    for url in first.values():
        with pytest.raises(LibError, match="robots.txt disallows"):
            fetcher.get(url, 1000)
    assert requested == [f"https://{host}/robots.txt" for host in first]
