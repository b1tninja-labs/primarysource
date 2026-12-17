"""OASIS PKCS #11 specifications (v3.1 and v3.2), fetched by the user.

`primarysource pkcs11 fetch` downloads the documents listed in `data/sources.toml` from the publisher's own
host, pins each by sha256, extracts and indexes them into the collection's home (`$PRIMARYSOURCE_PKCS11_HOME`).
No terms gate: the OASIS notice allows copying and furnishing the unmodified document. No document text is in
this repository. `docs/pkcs11.md` is the user-facing description."""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="pkcs11",
    title="OASIS PKCS #11 Cryptographic Token Interface specifications, fetched by the user",
    prefix="pkcs11_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.pkcs11.server:mcp",
    cli="primarysource.pkcs11.cli:main",
)
"""Refs: `pkcs11:<doc_id>§<section>`, a table `<doc_id>§table-<n>` (read from the raw-mode text), or a line range
`<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
