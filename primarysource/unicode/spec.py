"""The unicode collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.unicode.paths import corpus_dir
from primarysource.unicode.terms import TERMS

SPEC = CorpusSpec(
    name="unicode",
    server_name="unicode",
    env_var="PRIMARYSOURCE_UNICODE_CORPUS",
    fetch_command="primarysource unicode fetch",
    index_command="primarysource unicode index",
    default_dir=corpus_dir,
    instructions=(
        "Unicode Technical Standards and Reports, fetched or saved by the owner from unicode.org: UTS #46 (IDNA "
        "compatibility processing: the validity criteria, ToASCII, ToUnicode, the IDNA mapping table). Tools are "
        "named unicode_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). "
        "Documents are addressed by doc_id (tr46) or by number (UTS #46); sections by the heading's number "
        "(tr46§4.1) or, for an unnumbered heading, a slug (see outline). info(doc) gives the version and revision: "
        "a Technical Standard is revised, so cite the revision. Every tool refuses until the owner has set "
        "PRIMARYSOURCE_UNICODE_ACCEPT_TERMS; the error says what to do. A missing corpus or index is an error "
        "whose 'action:' line is the command to run (`primarysource unicode fetch`, `primarysource unicode index`)."
    ),
    cite_example="UTS #46 §4.1",
    ref_prefix="unicode:",
    terms=TERMS,
)
