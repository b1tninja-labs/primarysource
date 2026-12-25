"""NVM Express Base Specification: the owner's own PDFs, and the revisions nvmexpress.org links.

A local-only volume on `primarysource.localpdf`, behind the terms-acknowledgement gate. nvmexpress.org links the
ratified 2.4 (current), 2.0, 1.4 and 1.4c base specifications as PDFs under nvmexpress.org/wp-content/uploads/. A
later revision is imported from the owner's copy or fetched with `--url`. `primarysource nvme fetch <key> --yes` asks
first and downloads only when the answer is a PDF. No NVMe text is in this repository.
"""

from __future__ import annotations

import re

from primarysource.localpdf import LocalPdfSpec, LocalRefs
from primarysource.localpdf.sources import Source
from primarysource.localpdf.spec import DocId
from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.terms import Terms

TERMS = Terms("nvme", "NVM Express, Inc.", "https://nvmexpress.org/specifications/")

_NVME = re.compile(r"^nvme[-_ ]?base[-_ ]?(?P<v>\d+[._]\d+[a-z]?)\.pdf$", re.IGNORECASE)


def name_file(name: str, digest: str) -> DocId | None:
    """`nvme-base-2.0.pdf` is the document `nvme-base-2.0`."""
    found = _NVME.match(name)
    if found is None:
        return None
    version = found["v"].replace("_", ".").lower()
    return DocId(
        f"nvme-base-{version}", f"nvme-base-{version}", f"NVMe Base {version}", "NVM Express Base Specification"
    )


_UPLOADS = "https://nvmexpress.org/wp-content/uploads/"
SPEC = LocalPdfSpec(
    name="nvme",
    title="NVM Express Base Specification",
    terms=TERMS,
    name_file=name_file,
    instructions=(
        "NVM Express Base Specification, from the user's own PDFs. Loop: nvme_search('<words>') -> "
        "nvme_read('<ref>'). Refs: 'nvme:nvme-base-2.0§5.1' (a bookmarked clause), '...¶3' (its 3rd sentence). "
        "nvme_outline('nvme-base-2.0') lists clauses as refs. Name the revision you mean: search covers every "
        "document unless you pass doc. Every tool refuses until the owner has set PRIMARYSOURCE_NVME_ACCEPT_TERMS."
    ),
    ref_example="nvme:nvme-base-2.0§5.1¶1",
    sources=tuple(
        Source(
            key=f"nvme-base-{version}",
            file_name=f"nvme-base-{version}.pdf",
            label=f"NVM Express Base Specification {version}",
            hosts=("nvmexpress.org",),
            url=_UPLOADS + remote,
            terms_note="linked from nvmexpress.org's specification pages; no licence wording found on the pages read",
        )
        for version, remote in (
            ("2.4", "NVM-Express-Base-Specification-Revision-2.4-Ratified-2026.07.31.pdf"),
            ("2.0", "NVM-Express-Base-Specification-2_0-2021.06.02-Ratified-5.pdf"),
            ("1.4c", "NVM-Express-1_4c-2021.06.28-Ratified.pdf"),
            ("1.4", "NVM-Express-1_4-2019.06.10-Ratified.pdf"),
        )
    ),
)

COLLECTION = Collection(
    name="nvme",
    title="NVM Express Base Specification from the owner's PDFs",
    prefix="nvme_",
    unit=Unit.SENTENCE,
    grammar=LocalRefs(SPEC),
    server="primarysource.nvme.server:server",
    cli="primarysource.nvme.cli:main",
)
"""Refs: `nvme:nvme-base-2.0§5.1¶1`: the document, a clause as the PDF's bookmarks number it, and `¶n`."""

__all__ = ["COLLECTION", "SPEC", "TERMS", "name_file"]
