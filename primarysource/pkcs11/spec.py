"""The pkcs11 collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.pkcs11.paths import corpus_dir

SPEC = CorpusSpec(
    name="pkcs11",
    server_name="pkcs11",
    env_var="PRIMARYSOURCE_PKCS11_CORPUS",
    fetch_command="primarysource pkcs11 fetch",
    index_command="primarysource pkcs11 index",
    default_dir=corpus_dir,
    instructions=(
        "OASIS PKCS #11 Cryptographic Token Interface specifications, fetched by the user from docs.oasis- "
        "open.org: Version 3.1 (OASIS Standard, 2023) and Version 3.2 (OASIS Standard, 2026). Tools are named "
        "pkcs11_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Name "
        "the version you mean: search covers both unless you pass doc. The text is layout text: read a table "
        "with read('<doc_id>§table-<n>'). A missing corpus or index is an error whose 'action:' line is the "
        "command to run (`primarysource pkcs11 fetch`, `primarysource pkcs11 index`)."
    ),
    cite_example="PKCS #11 v3.1 §5.2",
    ref_prefix="pkcs11:",
)
