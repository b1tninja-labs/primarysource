"""The itur collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.itur import TERMS
from primarysource.itur.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="itur",
    server_name="itur",
    env_var="PRIMARYSOURCE_ITUR_CORPUS",
    fetch_command="primarysource itur fetch",
    index_command="primarysource itur index",
    default_dir=corpus_dir,
    instructions=(
        "ITU-R (radiocommunication) Recommendations and Reports, fetched by the user from itu.int: emission "
        "designators and necessary bandwidth (SM.1138, SM.853, SM.328), unwanted emissions (SM.329, SM.1541), "
        "band names (V.431), Morse code (M.1677), amateur qualifications (M.1544) and the IMT-2020 minimum "
        "requirements (Report M.2410). ITU-T is a different collection (itu). Tools are named itur_<tool>. "
        "search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Documents are addressed "
        "by doc_id (sm.1138, m.2410) or by number. sm.1138 is one table, so its sections are PDF pages (p5) and "
        "a column can slip a line in extraction: check the PDF before pairing an emission designator with its "
        "row. info(doc) gives the version: cite it, because a later version replaces the whole document. A "
        "missing corpus or index is an error whose 'action:' line is the command to run (`primarysource itur "
        "fetch`, `primarysource itur index`)."
    ),
    cite_example="Rec. ITU-R SM.1138-3 §p5",
    ref_prefix="itur:",
    terms=TERMS,
    network=True,
)
