"""The intel collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.intel.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="intel",
    server_name="intel",
    env_var="PRIMARYSOURCE_INTEL_CORPUS",
    fetch_command="primarysource intel fetch",
    index_command="primarysource intel index",
    default_dir=corpus_dir,
    instructions=(
        "Intel 64 and IA-32 architecture documents as PDFs, fetched by the user from Intel's download service: the "
        "Software Developer's Manual, all volumes combined (sdm, order number 325462: volume 1 basic architecture, "
        "2A-2D instruction set reference, 3A-3D system programming including the APIC and virtualization chapters, "
        "4 model-specific registers), 'Intel 64 Architecture Processor Topology Enumeration' "
        "(topology-enumeration: CPUID leaves 0BH and 1FH) and the CPUID passthrough virtualization paper. Tools are "
        "named intel_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). "
        "A section is its printed number. Name the document you mean: search covers every document unless you "
        "pass doc. A table is read from the raw text with read('<doc_id>§table-<n>') where the document has "
        "captions. A missing corpus or index is an error whose 'action:' line is the command to run "
        "(`primarysource intel fetch`, `primarysource intel index`). The AMD side of the same facts is the amd "
        "collection; the two differ."
    ),
    cite_example="Intel SDM Vol. 3A §10.11",
    ref_prefix="intel:",
    blend_search=True,
)
