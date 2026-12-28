"""OASIS SAML V2.0 (the eight-part standard, Errata 05, later profiles) and Kantara SAML2int, fetched by the user.

`primarysource saml fetch` downloads the documents listed in `data/sources.toml` from their publishers, pins
each by sha256, extracts and indexes them into the collection's home (`$PRIMARYSOURCE_SAML_HOME`). No terms gate:
the OASIS notice allows copying and furnishing the unmodified document. No document text is in this repository.
`docs/saml.md` is the user-facing description."""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="saml",
    title="OASIS SAML V2.0 standard, Errata 05 and later SAML profiles, fetched by the user",
    prefix="saml_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.saml.server:mcp",
    cli="primarysource.saml.cli:main",
)
"""Refs: `saml:<doc_id>§<section>` (`saml:saml-core§2.5.1.1`, `saml:saml-errata05§E12`) or a line range of the
stored text, `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
