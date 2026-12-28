"""The mailbcp collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.mailbcp.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="mailbcp",
    server_name="mailbcp",
    env_var="PRIMARYSOURCE_MAILBCP_CORPUS",
    fetch_command="primarysource mailbcp fetch",
    index_command="primarysource mailbcp index",
    default_dir=corpus_dir,
    instructions=(
        "Guidance on protecting domains that send no mail, fetched by the user from its publishers: "
        "m3aawg-parked-domains (M3AAWG Protecting Parked Domains Best Common Practices, June 2022) and "
        "uk-domains-no-email (GOV.UK, Protect domains that do not send email). Both are advice, not standards: the "
        "record formats they use are defined by RFCs. Tools are named mailbcp_<tool>. search('<words>') -> "
        "read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). The M3AAWG paper is read by page "
        "(m3aawg-parked-domains§p4); a section of the GOV.UK page is a slug of its heading "
        "(uk-domains-no-email§create-a-null-mx-record). info('<doc_id>') gives each document's version and licence. "
        "A missing corpus or index is an error whose 'action:' line is the command to run "
        "(`primarysource mailbcp fetch`, `primarysource mailbcp index`)."
    ),
    cite_example="M3AAWG Protecting Parked Domains p. 4",
    ref_prefix="mailbcp:",
)
