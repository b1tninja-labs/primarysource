"""The tcg collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.tcg.paths import corpus_dir

SPEC = CorpusSpec(
    name="tcg",
    server_name="tcg",
    env_var="PRIMARYSOURCE_TCG_CORPUS",
    fetch_command="primarysource tcg fetch",
    index_command="primarysource tcg index",
    default_dir=corpus_dir,
    instructions=(
        "TCG specifications, fetched by the user from trustedcomputinggroup.org: the TPM 2.0 Library (Parts 1-4 and "
        "the code listings of Revision 01.38 and 01.83, Parts 0-3 of Version 185, with their errata), the PC Client "
        "Platform TPM Profile (PTP), the TCG Algorithm Registry and the EK Credential Profile. "
        "Tools are named tcg_<tool>. search('<words>') -> read('<doc_id>§<section>') -> "
        "cite('<doc_id>§<section>'). Name the revision you mean: search covers every document unless you pass doc, "
        "and info(doc) gives the revision, date and status (errata and superseded revisions are marked). The text "
        "is layout text: a table can detach a cell from its row, so read a table with read('<doc_id>§table-<n>'), "
        "which returns the raw-mode text of its page, before relying on a value. A missing corpus or index is an "
        "error whose 'action:' line is the command to run (`primarysource tcg fetch`, `primarysource tcg index`); "
        "a fetch needs PRIMARYSOURCE_TCG_ACCEPT_TERMS."
    ),
    cite_example="TCG TPM 2.0 Library Part 2 (Rev 01.38) §10.12.8",
    ref_prefix="tcg:",
)
