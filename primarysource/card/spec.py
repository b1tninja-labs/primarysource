"""The card collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.card.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="card",
    server_name="card",
    env_var="PRIMARYSOURCE_CARD_CORPUS",
    fetch_command="primarysource card fetch",
    index_command="primarysource card index",
    default_dir=corpus_dir,
    instructions=(
        "Smart-card and token interface specifications, fetched by the user from their publishers: the PC/SC "
        "Workgroup's Parts 1-10 (pcsc1 ... pcsc10, Part 3's amendment pcsc3-amd1), PKCS #11 3.2 and 3.1 "
        "(OASIS) and the GlobalPlatform Card Specification 2.3.1. Tools are named card_<tool>. "
        "search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Documents are addressed by "
        "doc_id (pcsc3, pkcs11-3.2, gp-card-2.3.1) or by number; a section is its printed number "
        "(pkcs11-3.2§5.2). Name the version you mean: search covers every document unless you pass doc, and "
        "info(doc) gives the version and status (pkcs11-3.1 is superseded). A table is read from the raw text with "
        "read('<doc_id>§table-<n>') where the document has captions. A missing corpus or index is an error whose "
        "'action:' line is the command to run (`primarysource card fetch`, `primarysource card index`); a "
        "document behind the terms gate says which variable to set."
    ),
    cite_example="PKCS #11 Version 3.2 §5.2",
    ref_prefix="card:",
)
