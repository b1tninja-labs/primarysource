"""The amd collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.amd.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="amd",
    server_name="amd",
    env_var="PRIMARYSOURCE_AMD_CORPUS",
    fetch_command="primarysource amd fetch",
    index_command="primarysource amd index",
    default_dir=corpus_dir,
    instructions=(
        "AMD64 architecture documents as PDFs, fetched by the user from AMD's docs.amd.com: the AMD64 Architecture "
        "Programmer's Manual volumes 1-5 (apm-1-5, publication 40332, whose volumes are also published singly: "
        "apm-2 System Programming with SVM, APIC and the MSRs; apm-3 instructions with the CPUID appendix), the "
        "Processor Programming Reference for Family 1Ah Models 00h-0Fh (ppr-1ah-00h, the nearest public one to the "
        "Zen 5 desktop parts, Models 40h-4Fh, which have no public PPR), the Zen 5 Software Optimization Guide, "
        "performance counters, the Family 1Ah revision guide, the IOMMU specification and the SEV-SNP firmware ABI. "
        "Tools are named amd_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). "
        "A section is its printed number (apm-2§15.2). Name the document you mean: search covers every document "
        "unless you pass doc. Check the revision with info/docs before quoting. A table is read from the raw text "
        "with read('<doc_id>§table-<n>') where the document has captions. A missing corpus or index is an error "
        "whose 'action:' line is the command to run (`primarysource amd fetch`, `primarysource amd index`)."
    ),
    cite_example="AMD64 Architecture Programmer's Manual Vol. 2 §15.2",
    ref_prefix="amd:",
    blend_search=True,
)
