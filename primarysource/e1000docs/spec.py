"""The e1000docs collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.e1000docs.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="e1000docs",
    server_name="e1000docs",
    env_var="PRIMARYSOURCE_E1000DOCS_CORPUS",
    fetch_command="primarysource e1000docs fetch",
    index_command="primarysource e1000docs index",
    default_dir=corpus_dir,
    instructions=(
        "Intel e1000 family programming manuals as PDFs, fetched by the user: the PCI/PCI-X Family of Gigabit "
        "Ethernet Controllers software developer's manual (intel-8254x-sdm: 82540EP/EM, 82541xx, 82544GC/EI, "
        "82545GM/EM, 82546GB/EB, 82547xx, the e1000 driver's hardware) and the PCIe GbE Controllers Open Source "
        "Software Developer's Manual (intel-8257x-osdm: 82571EB/82572EI, 82573, 631xESB/632xESB, 82563EB/82564EB, "
        "the e1000e driver's hardware). Tools are named e1000docs_<tool>. search('<words>') -> "
        "read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). A section is its printed number "
        "(intel-8254x-sdm§13.4). Name the document you mean: search covers every document unless you pass doc. "
        "Check the version and notes with info/docs before quoting. A table is read with "
        "read('<doc_id>§table-<n>'). A missing corpus or index is an error whose 'action:' line is the command to "
        "run (`primarysource e1000docs fetch`, `primarysource e1000docs index`); every document is behind the "
        "terms gate and says which variable to set."
    ),
    cite_example="Intel 8254x Software Developer's Manual §13.4",
    ref_prefix="e1000docs:",
)
