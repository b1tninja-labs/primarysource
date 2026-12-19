"""DCE 1.1: Remote Procedure Call (The Open Group C706), from a PDF the owner holds or fetches after confirming.

A local-only volume on `primarysource.localpdf`, behind the terms-acknowledgement gate. The Open Group's page for
C706 offers a free PDF edition next to a login option, and the HTML edition's notice says no part may be reproduced
without the copyright owners' prior permission. So `primarysource c706 fetch` never runs on its own: it needs the
terms accepted, a URL the owner took from the publisher's page (`--url`), a passed robots.txt, a PDF answer to a
HEAD request (a login or registration page is refused), and `--yes` after the file, source and size are shown.
No C706 text is in this repository.
"""

from __future__ import annotations

import re

from primarysource.localpdf import LocalPdfSpec, LocalRefs
from primarysource.localpdf.sources import Source
from primarysource.localpdf.spec import DocId
from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.terms import Terms

TERMS = Terms("c706", "The Open Group", None)

_C706 = re.compile(r"^c706\b.*\.pdf$", re.IGNORECASE)


def name_file(name: str, digest: str) -> DocId | None:
    """`c706.pdf` (the publisher's own document number) is `c706`."""
    if _C706.match(name):
        return DocId("c706", "c706", "DCE 1.1: Remote Procedure Call (C706)", "DCE 1.1: Remote Procedure Call")
    return None


SPEC = LocalPdfSpec(
    name="c706",
    title="The Open Group C706, DCE 1.1: Remote Procedure Call",
    terms=TERMS,
    name_file=name_file,
    instructions=(
        "DCE 1.1: Remote Procedure Call (Open Group C706, CAE specification, 1997), from the user's own PDF. Loop: "
        "c706_search('<words>') -> c706_read('<ref>'). Refs: 'c706:c706§12.2' (a bookmarked clause), '...¶3' (its "
        "3rd sentence). c706_outline('c706') lists clauses as refs. Every tool refuses until the owner has set "
        "PRIMARYSOURCE_C706_ACCEPT_TERMS; the error says what to do."
    ),
    ref_example="c706:c706§12.2¶1",
    sources=(
        Source(
            key="c706",
            file_name="c706.pdf",
            label="DCE 1.1: Remote Procedure Call (C706)",
            hosts=("publications.opengroup.org", "pubs.opengroup.org"),
            terms_note=(
                "The Open Group's notice says no part may be reproduced without the copyright owners' prior "
                "permission; the publisher page shows a free PDF edition and a login option"
            ),
        ),
    ),
)

COLLECTION = Collection(
    name="c706",
    title="The Open Group C706 (DCE 1.1: Remote Procedure Call) from the owner's PDF",
    prefix="c706_",
    unit=Unit.SENTENCE,
    grammar=LocalRefs(SPEC),
    server="primarysource.c706.server:server",
    cli="primarysource.c706.cli:main",
)
"""Refs: `c706:c706§12.2¶1`: the document, a clause as the PDF's bookmarks number it, and `¶n`, the nth sentence."""

__all__ = ["COLLECTION", "SPEC", "TERMS", "name_file"]
