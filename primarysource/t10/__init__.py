"""T10 SCSI standards (SAM, SPC, SBC), from the owner's own copies of the PDFs.

A local-only volume on `primarysource.localpdf`, behind the terms-acknowledgement gate. The approved standards are
INCITS publications sold through ANSI and the INCITS store; T10's working drafts (`drafts.htm`) carry a notice that
only T10 members may access them, so the collection lists them as never fetched. The project pages
(`t10.org/members/w_<project>.htm`) list each draft revision with its size, which `docs/storage-protocol-sources.md`
records. `primarysource t10 fetch` therefore explains instead of downloading; `primarysource t10 import` takes the
PDF the owner holds. No T10 text is in this repository.
"""

from __future__ import annotations

import re

from primarysource.localpdf import LocalPdfSpec, LocalRefs
from primarysource.localpdf.sources import Source
from primarysource.localpdf.spec import DocId
from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.terms import Terms

TERMS = Terms("t10", "INCITS and the T10 Technical Committee", None)

FAMILIES = {
    "sam": "SCSI Architecture Model",
    "spc": "SCSI Primary Commands",
    "sbc": "SCSI Block Commands",
}
INCITS = {
    366: "sam-2",
    447: "sam-4",
    515: "sam-5",
    546: "sam-6",
    408: "spc-3",
    513: "spc-4",
    502: "spc-5",
    566: "spc-6",
    405: "sbc-2",
    514: "sbc-3",
    506: "sbc-4",
    571: "sbc-5",
}
"""INCITS number -> project, from T10's publications page (read 2026-12-19). Approved standards only."""

_DRAFT = re.compile(
    r"^(?P<fam>sam|spc|sbc)[-_ ]?(?P<n>\d)(?:[-_ ]?r(?P<rev>\d+[a-z]?))?(?:\b.*)?\.pdf$", re.IGNORECASE
)
_INCITS = re.compile(r"^(?:ansi[-_ ]?)?incits[-_ ]?(?P<num>\d{3})\b.*\.pdf$", re.IGNORECASE)


def name_file(name: str, digest: str) -> DocId | None:
    """`sam5r21.pdf` is the draft `sam-5-r21`; `sam-5.pdf` and `INCITS 515-2016.pdf` are the approved `sam-5`."""
    found = _INCITS.match(name)
    if found is not None:
        project = INCITS.get(int(found["num"]))
        if project is None:
            return None
        family, number = project.split("-")
        return DocId(project, project, f"{family.upper()}-{number}", FAMILIES[family])
    drafted = _DRAFT.match(name)
    if drafted is None:
        return None
    family, number, rev = drafted["fam"].lower(), drafted["n"], drafted["rev"]
    project = f"{family}-{number}"
    if rev is None:
        return DocId(project, project, f"{family.upper()}-{number}", FAMILIES[family])
    doc = f"{project}-r{rev.lower()}"
    return DocId(doc, doc, f"{family.upper()}-{number} r{rev.lower()} (draft)", FAMILIES[family])


_MEMBERS = (
    "t10.org/drafts.htm says only T10 members may access the working drafts, and the approved standards are sold "
    "by INCITS (ANSI webstore and the INCITS store that t10.org/pubs.htm links to); this tool does not fetch them"
)

SPEC = LocalPdfSpec(
    name="t10",
    title="T10 SCSI standards (SAM, SPC, SBC)",
    terms=TERMS,
    name_file=name_file,
    instructions=(
        "T10 SCSI Architecture Model, Primary Commands and Block Commands, from the user's own PDFs. Loop: "
        "t10_search('<words>') -> t10_read('<ref>'). Refs: 't10:sam-5§4.2' (a bookmarked clause of SAM-5), "
        "'t10:sam-5-r21§4.2' (a working-draft revision), '...¶3' (its 3rd sentence). t10_outline('sam-5') lists "
        "clauses as refs. Every tool refuses until the owner has set PRIMARYSOURCE_T10_ACCEPT_TERMS; the error says "
        "what to do. Check which revision a ref names before quoting: a draft is not the standard."
    ),
    ref_example="t10:sam-5§4.2¶2",
    sources=tuple(
        Source(
            key=f"{family}-{number}-r{rev}",
            file_name=f"{family}{number}r{rev}.pdf",
            label=f"{family.upper()}-{number} draft r{rev}",
            refusal=_MEMBERS,
        )
        for family, number, rev in (
            ("sam", 5, "21"),
            ("sam", 6, "08"),
            ("spc", 5, "22"),
            ("spc", 6, "13"),
            ("sbc", 4, "22"),
            ("sbc", 5, "08"),
        )
    ),
)

COLLECTION = Collection(
    name="t10",
    title="T10 SCSI standards (SAM, SPC, SBC) from the owner's own PDFs",
    prefix="t10_",
    unit=Unit.SENTENCE,
    grammar=LocalRefs(SPEC),
    server="primarysource.t10.server:server",
    cli="primarysource.t10.cli:main",
)
"""Refs: `t10:sam-5§4.2¶2`: the document (a project, or a project with a draft revision), a clause as the PDF's
bookmarks number it, and `¶n`, the nth sentence of the clause's span."""

__all__ = ["COLLECTION", "SPEC", "TERMS", "name_file"]
