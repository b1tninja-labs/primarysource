"""The pcsc collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pcsc.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="pcsc",
    server_name="pcsc",
    env_var="PRIMARYSOURCE_PCSC_CORPUS",
    fetch_command="primarysource pcsc fetch",
    index_command="primarysource pcsc index",
    default_dir=corpus_dir,
    instructions=(
        "PC/SC Workgroup specifications for smart card readers, fetched by the user from pcscworkgroup.com: "
        "Parts 1-10 (architecture, ICC-IFD interface, IFD requirements, resource manager, service provider, "
        "secure PIN entry) with the amendments, supplements and the ISO addendum. Tools are named "
        "pcsc_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). "
        "info(doc) gives the version and status. The text is layout text: read a table with "
        "read('<doc_id>§table-<n>'). A missing corpus or index is an error whose 'action:' line is the "
        "command to run (`primarysource pcsc fetch`, `primarysource pcsc index`); a fetch needs "
        "PRIMARYSOURCE_PCSC_ACCEPT_TERMS."
    ),
    cite_example="PC/SC Part 10 (2.02.09) §5.2",
    ref_prefix="pcsc:",
)
