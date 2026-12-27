"""T10 SCSI standards (SAM, SPC, SBC, MMC): the owner's own PDFs, and the two drafts T10 still opens to guests.

A local-only volume on `primarysource.localpdf`, behind the terms-acknowledgement gate. The approved standards are
INCITS publications that are sold, so they are only ever imported from the owner's copy. `t10.org/drafts.htm` marks
the final working draft of every published standard "Only T10 members are permitted to access this document" (read
2026-12-27), so those are listed with that refusal and never fetched; a member imports their own copy. The drafts
of standards still in development (SPC-7, SBC-6) carry no such line, and `primarysource t10 fetch <key> --yes` asks
for those. A draft is stored under its revision (`sam-5-r21`) and labelled a draft. No T10 text is in this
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
    "mmc": "SCSI Multi-Media Commands",
}
INCITS = {
    351: "spc-2",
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
    430: "mmc-5",
    468: "mmc-6",
}
"""INCITS number -> project, from T10's drafts and publications pages (read 2026-12-27). Approved standards only."""

_DRAFT = re.compile(
    r"^(?P<fam>sam|spc|sbc|mmc)[-_ ]?(?P<n>\d)(?:[-_ ]?r(?P<rev>\d+[a-z]?))?(?:\b.*)?\.pdf$", re.IGNORECASE
)
_INCITS = re.compile(r"^(?:ansi[-_ +]?)?incits[-_ +]?(?P<num>\d{3})\b(?P<rest>.*)\.pdf$", re.IGNORECASE)
_AMENDMENT = re.compile(r"(?<![a-z])am(?:d|endment)?[-_ +]?(?P<n>\d)(?!\d)", re.IGNORECASE)


def name_file(name: str, digest: str) -> DocId | None:
    """`sam5r21.pdf` is the draft `sam-5-r21`; `sam-5.pdf` and `INCITS 515-2017.pdf` are the approved `sam-5`;
    `INCITS 468-2010 AM1.pdf` is the amendment `mmc-6-am1`, kept apart from the standard it amends."""
    found = _INCITS.match(name)
    if found is not None:
        project = INCITS.get(int(found["num"]))
        if project is None:
            return None
        family, number = project.split("-")
        label = f"{family.upper()}-{number}"
        amended = _AMENDMENT.search(found["rest"])
        if amended is not None:
            doc = f"{project}-am{amended['n']}"
            return DocId(doc, doc, f"{label} Amendment {amended['n']}", FAMILIES[family])
        return DocId(project, project, label, FAMILIES[family])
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
    "a working draft still in development, which may change without notice; T10 lets guests read it after they "
    "sign in and agree to the INCITS Guest Notification, and that form is completed only from your own "
    "PRIMARYSOURCE_T10_GUEST_* variables and your agreement variable"
)
_MEMBERS_ONLY = (
    "t10.org/drafts.htm says only T10 members are permitted to access this final draft (read 2026-12-27); "
    "buy the approved standard, or save it yourself as a T10 member"
)
_IN_DEVELOPMENT = frozenset({("spc", 7), ("sbc", 6)})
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
    title="T10 SCSI standards (SAM, SPC, SBC, MMC)",
    terms=TERMS,
    name_file=name_file,
    instructions=(
        "T10 SCSI Architecture Model, Primary, Block and Multi-Media Commands, from the user's own PDFs. Loop: "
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
            refusal="" if (family, number) in _IN_DEVELOPMENT else _MEMBERS_ONLY,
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
    title="T10 SCSI standards (SAM, SPC, SBC, MMC) from the owner's own PDFs",
    prefix="t10_",
    unit=Unit.SENTENCE,
    grammar=LocalRefs(SPEC),
    server="primarysource.t10.server:server",
    cli="primarysource.t10.cli:main",
)
"""Refs: `t10:sam-5§4.2¶2`: the document (a project, or a project with a draft revision), a clause as the PDF's
bookmarks number it, and `¶n`, the nth sentence of the clause's span."""

__all__ = ["COLLECTION", "SPEC", "TERMS", "name_file"]
