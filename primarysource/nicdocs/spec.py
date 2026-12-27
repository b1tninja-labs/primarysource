"""The nicdocs collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.nicdocs.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="nicdocs",
    server_name="nicdocs",
    env_var="PRIMARYSOURCE_NICDOCS_CORPUS",
    fetch_command="primarysource nicdocs fetch",
    index_command="primarysource nicdocs index",
    default_dir=corpus_dir,
    instructions=(
        "Ethernet controller programming documents as PDFs, fetched by the user: the Intel 8254x (Gigabit "
        "Ethernet controllers, e1000) software developer's manual (intel-8254x-sdm), the Intel 82599 10 GbE "
        "controller datasheet (intel-82599-ds), the AMD Am79C970A PCnet-PCI II datasheet (amd-am79c970a, "
        "AMD's own file; amd-am79c970a-bitsavers, publication 19436 Rev. C, an OCR scan whose sections are "
        "its pages p1 ... p222), Microsoft's [MS-RNDIS] (ms-rndis, v20140501, archived) and the DMTF Network "
        "Controller Sideband Interface specification (dsp0222, NC-SI 1.2.1, its own home). Tools are named "
        "nicdocs_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). A "
        "section is its printed number (intel-8254x-sdm§13.4). Name the document you mean: search covers "
        "every document unless you pass doc. Check the version and notes with info/docs before quoting. Use "
        "dotted ids (intel-82599-ds§7.1.6); a bare 1 to 8 in the 82599 is a list item, not a chapter. A table "
        "is read with read('<doc_id>§table-<n>') (intel-8254x-sdm§table-13-67). A missing corpus or index is "
        "an error whose 'action:' line is the command to run (`primarysource nicdocs fetch`, `primarysource "
        "nicdocs index`); every document but dsp0222 is behind the terms gate and says which variable to set."
    ),
    cite_example="Intel 8254x Software Developer's Manual §13.4",
    ref_prefix="nicdocs:",
)
