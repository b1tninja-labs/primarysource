"""The globalplatform collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.globalplatform.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="globalplatform",
    server_name="globalplatform",
    env_var="PRIMARYSOURCE_GLOBALPLATFORM_CORPUS",
    fetch_command="primarysource globalplatform fetch",
    index_command="primarysource globalplatform index",
    default_dir=corpus_dir,
    instructions=(
        "GlobalPlatform Card Specification Version 2.3.1 (Public Release), fetched by the user from "
        "globalplatform.org. Tools are named globalplatform_<tool>. search('<words>') -> "
        "read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). The text is layout text: read a table with "
        "read('<doc_id>§table-<n>'). A missing corpus or index is an error whose 'action:' line is the "
        "command to run (`primarysource globalplatform fetch`, `primarysource globalplatform index`); a fetch "
        "needs PRIMARYSOURCE_GLOBALPLATFORM_ACCEPT_TERMS."
    ),
    cite_example="GlobalPlatform Card Specification 2.3.1 §11.1",
    ref_prefix="globalplatform:",
)
