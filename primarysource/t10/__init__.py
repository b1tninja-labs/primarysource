"""T10 SCSI standards (SAM, SPC, SBC): the owner's own PDFs, and the working drafts T10 serves as PDFs.

A local-only volume on `primarysource.localpdf`, behind the terms-acknowledgement gate. The approved standards are
INCITS publications sold through ANSI and the INCITS store, so they are only ever imported from the owner's copy.
`drafts.htm` says only T10 members may access the working drafts, while the project pages
(`t10.org/members/w_<project>.htm`) state no access rule; `primarysource t10 fetch <key> --yes` therefore asks the
publisher first (robots.txt, then a HEAD) and downloads only when it answers with a PDF, refusing any sign-in or
membership answer. A draft is stored under its revision (`sam-5-r21`) and labelled a draft. No T10 text is in this
repository.
"""

from __future__ import annotations

import re

from primarysource.localpdf import LocalPdfSpec, LocalRefs
from primarysource.localpdf.sources import GuestForm, Source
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


_NOTICE = (
    "t10.org/drafts.htm says only T10 members may access the working drafts, and INCITS lets guests read most "
    "T10 documents after a sign-in and agreement; the address answers with that guest form (2026-12-19), which "
    "is completed only from your own PRIMARYSOURCE_T10_GUEST_* variables and your agreement variable"
)
HOST = "www.t10.org"
DRAFT_URL = "https://www.t10.org/cgi-bin/ac.pl?t=f&f={file}"
GUEST_FORM = GuestForm(
    action="https://www.t10.org/cgi-bin/ac.pl",
    marker='name="VisitorAgree"',
    fixed=(("Seq", "1"), ("t", "f"), ("f", "{file}")),
    personal=(
        ("Honorific", "PRIMARYSOURCE_T10_GUEST_HONORIFIC", False),
        ("FirstN", "PRIMARYSOURCE_T10_GUEST_FIRST_NAME", True),
        ("LastN", "PRIMARYSOURCE_T10_GUEST_LAST_NAME", True),
        ("Org", "PRIMARYSOURCE_T10_GUEST_ORG", True),
        ("Em", "PRIMARYSOURCE_T10_GUEST_EMAIL", True),
        ("Ph", "PRIMARYSOURCE_T10_GUEST_PHONE", False),
    ),
    agree_field="VisitorAgree",
    agree_env="PRIMARYSOURCE_T10_ACCEPT_GUEST_NOTIFICATION",
    notice_url="https://www.t10.org/incits_guest.htm",
)
"""T10's File Access Monitor (read 2026-12-19): guests may sign in with a name, organization and email and agree to
the INCITS Guest Notification. The owner supplies every value; nothing is invented."""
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
            hosts=(HOST,),
            form=GUEST_FORM,
            url=DRAFT_URL.format(file=f"{family}{number}r{rev}.pdf"),
            terms_note=_NOTICE,
        )
        for family, number, rev in (
            ("sam", 2, "24"),
            ("sam", 4, "14"),
            ("sam", 5, "21"),
            ("sam", 6, "08"),
            ("spc", 2, "20"),
            ("spc", 3, "23"),
            ("spc", 4, "37"),
            ("spc", 5, "22"),
            ("spc", 6, "13"),
            ("spc", 7, "05"),
            ("sbc", 2, "16"),
            ("sbc", 3, "36"),
            ("sbc", 4, "22"),
            ("sbc", 5, "08"),
            ("sbc", 6, "02"),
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
