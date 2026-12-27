"""Intel Serial ATA AHCI 1.3.1: the owner's own PDF, or the one Intel serves at a public address.

A local-only volume on `primarysource.localpdf`, behind the terms-acknowledgement gate. Intel publishes the
specification as a PDF on intel.com (its product page lists a 1.6 MB download). `primarysource ahci fetch ahci-1.3.1
--yes` asks first (robots.txt, then a HEAD), shows the file, source and size, and downloads only when the answer is a
PDF. No AHCI text is in this repository.
"""

from __future__ import annotations

import re

from primarysource.localpdf import LocalPdfSpec, LocalRefs
from primarysource.localpdf.sources import Source
from primarysource.localpdf.spec import DocId
from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.terms import Terms

TERMS = Terms(
    "ahci",
    "Intel Corporation",
    "https://www.intel.com/content/www/us/en/io/serial-ata/serial-ata-ahci-spec-rev1-3-1.html",
)

_AHCI = re.compile(r"^ahci[-_ ]?(?P<v>\d+(?:[._]\d+){1,2})\.pdf$", re.IGNORECASE)


def name_file(name: str, digest: str) -> DocId | None:
    """`ahci-1.3.1.pdf` is the document `ahci-1.3.1`."""
    found = _AHCI.match(name)
    if found is None:
        return None
    version = found["v"].replace("_", ".")
    return DocId(
        f"ahci-{version}", f"ahci-{version}", f"AHCI {version}", "Serial ATA Advanced Host Controller Interface"
    )


SPEC = LocalPdfSpec(
    name="ahci",
    title="Intel Serial ATA AHCI",
    terms=TERMS,
    name_file=name_file,
    instructions=(
        "Intel Serial ATA Advanced Host Controller Interface (AHCI) specification, from the user's own PDF. Loop: "
        "ahci_search('<words>') -> ahci_read('<ref>'). Refs: 'ahci:ahci-1.3.1§3.3' (a bookmarked clause), '...¶3' "
        "(its 3rd sentence). ahci_outline('ahci-1.3.1') lists clauses as refs. Every tool refuses until the owner "
        "has "
        "set PRIMARYSOURCE_AHCI_ACCEPT_TERMS; the error says what to do."
    ),
    ref_example="ahci:ahci-1.3.1§3.3¶1",
    sources=(
        Source(
            key="ahci-1.3.1",
            file_name="ahci-1.3.1.pdf",
            label="Serial ATA AHCI 1.3.1",
            hosts=("www.intel.com",),
            max_bytes=8 * 1024 * 1024,
            url="https://www.intel.com/content/dam/www/public/us/en/documents/technical-specifications/serial-ata-ahci-spec-rev1-3-1.pdf",
            terms_note="Intel's public specification page (a search result, not yet read for licence wording)",
        ),
    ),
)

COLLECTION = Collection(
    name="ahci",
    title="Intel Serial ATA AHCI from the owner's PDF",
    prefix="ahci_",
    unit=Unit.SENTENCE,
    grammar=LocalRefs(SPEC),
    server="primarysource.ahci.server:server",
    cli="primarysource.ahci.cli:main",
)
"""Refs: `ahci:ahci-1.3.1§3.3¶1`: the document, a clause as the PDF's bookmarks number it, and `¶n`."""

__all__ = ["COLLECTION", "SPEC", "TERMS", "name_file"]
