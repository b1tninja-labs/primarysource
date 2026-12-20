"""T13 ATA/ATAPI Command Set (ATA8-ACS, ACS-2 ... ACS-7): the owner's own PDFs, and the project drafts t13.org links.

A local-only volume on `primarysource.localpdf`, behind the terms-acknowledgement gate. The approved standards are
INCITS publications sold through ANSI, so they are only ever imported from the owner's copy. t13.org says downloads
need a subscription and login, and every page is "All rights reserved"; `primarysource t13 fetch <key> --yes`
therefore asks the publisher first (robots.txt, then a HEAD) and downloads only when it answers with a PDF, refusing
any login or subscription answer. A draft is stored under its project and labelled a draft. No T13 text is in this
repository.
"""

from __future__ import annotations

import re

from primarysource.localpdf import LocalPdfSpec, LocalRefs
from primarysource.localpdf.sources import Source
from primarysource.localpdf.spec import DocId
from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.terms import Terms

TERMS = Terms("t13", "INCITS and the T13 Technical Committee", "https://www.t13.org/")

INCITS = {452: "ata8-acs", 482: "acs-2"}
"""INCITS number -> project, from t13.org's published-standards page (read 2026-12-20). Approved standards only."""
_PROJECT = re.compile(r"^(?P<p>ata8-acs|acs-\d)(?:-(?P<rev>[a-z0-9]+))?\.pdf$", re.IGNORECASE)
_INCITS = re.compile(r"^(?:ansi[-_ ]?)?incits[-_ ]?(?P<num>\d{3})\b.*\.pdf$", re.IGNORECASE)
_TITLE = "ATA/ATAPI Command Set"


def _label(project: str) -> str:
    return "ATA8-ACS" if project == "ata8-acs" else project.upper()


def name_file(name: str, digest: str) -> DocId | None:
    """`acs-4-di529r8.pdf` is a draft; `acs-4.pdf` and `INCITS 482-2012.pdf` are the approved standards."""
    found = _INCITS.match(name)
    if found is not None:
        project = INCITS.get(int(found["num"]))
        return None if project is None else DocId(project, project, _label(project), _TITLE)
    named = _PROJECT.match(name)
    if named is None:
        return None
    project, rev = named["p"].lower(), named["rev"]
    if rev is None:
        return DocId(project, project, _label(project), _TITLE)
    doc = f"{project}-{rev.lower()}"
    return DocId(doc, doc, f"{_label(project)} {rev.lower()} (draft)", _TITLE)


_ROOT = "https://www.t13.org/system/files/Project%20Drafts/"
SPEC = LocalPdfSpec(
    name="t13",
    title="T13 ATA/ATAPI Command Set (ACS)",
    terms=TERMS,
    name_file=name_file,
    instructions=(
        "T13 ATA/ATAPI Command Set (ATA8-ACS, ACS-2 through ACS-7), from the user's own PDFs. Loop: "
        "t13_search('<words>') -> t13_read('<ref>'). Refs: 't13:acs-4-di529r8§7.12' (a clause of a draft), "
        "'t13:acs-2§7.12' (the approved standard), '...¶3' (its 3rd sentence). t13_outline('acs-4-di529r8') lists "
        "clauses as refs. A draft is not the standard: check which one a ref names. Every tool refuses until the "
        "owner "
        "has set PRIMARYSOURCE_T13_ACCEPT_TERMS; the error says what to do."
    ),
    ref_example="t13:acs-4-di529r8§7.12¶1",
    sources=tuple(
        Source(
            key=key,
            file_name=f"{key}.pdf",
            label=label,
            hosts=("www.t13.org",),
            url=_ROOT + remote,
            terms_note="t13.org: downloads need a subscription and login; all rights reserved (read 2026-12-20)",
        )
        for key, label, remote in (
            ("ata8-acs-d1699r6", "ATA8-ACS draft D1699r6 (2008)", "2008/D1699r6-ATA8-ACS_2.pdf"),
            (
                "acs-2-d2015r6",
                "ACS-2 draft d2015r6 (2011)",
                "2011/d2015r6-ATA/ATAPI%20Command%20Set%20-%202%20%28ACS-2%29_2.pdf",
            ),
            (
                "acs-3-d2161r4r",
                "ACS-3 draft d2161r4r (2013)",
                "2013/d2161r4r-ATA/ATAPI%20Command%20Set%20-%203_1.pdf",
            ),
            ("acs-4-di529r8", "ACS-4 draft di529r8 (2015)", "2015/di529r8-ATA/ATAPI%20Command%20Set%20-%204_1.pdf"),
            (
                "acs-5-di558r9",
                "ACS-5 draft di558r9 (2021)",
                "2021/di558r9-ATA%20Command%20Set%20-5%20%28ACS-5%29.pdf",
            ),
            ("acs-6-d574r13", "ACS-6 draft d574r13 (2025)", "2025/d574r13-ACS-6.pdf"),
            (
                "acs-7-di590r3",
                "ACS-7 working draft di590r3 (2026)",
                "2026/di590r3-ACS-7%20%28ATA%20Command%20Set%20-%207%29.pdf",
            ),
        )
    ),
)

COLLECTION = Collection(
    name="t13",
    title="T13 ATA/ATAPI Command Set (ACS) from the owner's own PDFs",
    prefix="t13_",
    unit=Unit.SENTENCE,
    grammar=LocalRefs(SPEC),
    server="primarysource.t13.server:server",
    cli="primarysource.t13.cli:main",
)
"""Refs: `t13:acs-4-di529r8§7.12¶1`: the document (a project, or a project with a draft revision), a clause as the
PDF's bookmarks number it, and `¶n`, the nth sentence of the clause's span."""

__all__ = ["COLLECTION", "SPEC", "TERMS", "name_file"]
