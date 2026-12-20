"""DMTF specifications (CIM and WBEM), from the user's own downloaded PDFs.

A local-only volume on the shared `primarysource.localpdf` mechanism, behind the terms-acknowledgement gate
(`primarysource.terms`): `primarysource dmtf import` refuses unless `PRIMARYSOURCE_DMTF_ACCEPT_TERMS` says the owner
has read DMTF's terms for the files and accepts them (`docs/dmtf.md` records what is and is not known about them).
This package ships no DMTF text and fetches nothing: dmtf.org refused automated requests when asked on 2026-12-06,
so the owner downloads the files in a browser.
"""

from __future__ import annotations

import re

from primarysource.localpdf import LocalPdfSpec, LocalRefs
from primarysource.localpdf.spec import DocId
from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.terms import Terms

TERMS = Terms("dmtf", "DMTF", None)

TITLES = {
    "DSP0004": "CIM Infrastructure",
    "DSP0200": "CIM Operations over HTTP",
    "DSP0201": "Representation of CIM in XML",
    "DSP0207": "WBEM URI Mapping",
}

_FILE = re.compile(r"^(DSP\d{4})[ _-]?v?(\d+\.\d+(?:\.\d+)?[a-z]?)(?:[ _-][^.]*)?(?: \(\d+\))?\.pdf$", re.IGNORECASE)


def name_file(name: str, digest: str) -> DocId | None:
    """`DSP0004_2.8.0.pdf` is `DSP0004-2.8.0`: the number and the version are both in the id, so two versions of a
    document stand side by side. A file name without a version is not accepted. `digest` is not needed."""
    match = _FILE.match(name)
    if match is None:
        return None
    number, version = match[1].upper(), match[2]
    doc = f"{number}-{version}"
    return DocId(doc, doc, f"DMTF {number} {version}", TITLES.get(number, ""))


SPEC = LocalPdfSpec(
    name="dmtf",
    title="DMTF CIM and WBEM specification",
    terms=TERMS,
    name_file=name_file,
    instructions=(
        "DMTF specifications (CIM and WBEM), from the user's own PDFs. Loop: dmtf_search('<words>') -> "
        "dmtf_read('<ref>'). Refs: 'dmtf:DSP0004-2.8.0§5.2' (the document with its version, then a clause as the "
        "PDF's bookmarks number it), '...¶3' (from its 3rd sentence). dmtf_docs lists what is imported and "
        "dmtf_outline('<doc>') its clauses. Every tool refuses until the owner has set "
        "PRIMARYSOURCE_DMTF_ACCEPT_TERMS; the error says what to do."
    ),
    ref_example="dmtf:DSP0004-2.8.0§5.2¶2",
    owner_download="dmtf.org",
    front_matter=True,
)

DMTF = Collection(
    name="dmtf",
    title="DMTF CIM and WBEM specifications from the user's own PDFs",
    prefix="dmtf_",
    unit=Unit.SENTENCE,
    grammar=LocalRefs(SPEC),
    server="primarysource.dmtf.server:server",
    cli="primarysource.dmtf.cli:main",
    identify="primarysource.dmtf.identify:identify",
)
"""Refs: `dmtf:DSP0004-2.8.0§5.2¶2`: the document and version, a clause, and `¶n`, the nth sentence of its span."""

__all__ = ["DMTF", "SPEC", "TERMS", "TITLES"]
