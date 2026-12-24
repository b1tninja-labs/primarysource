"""The smbios collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.smbios.paths import corpus_dir
from primarysource.x86docs.smbios import type_adjust

SPEC = CorpusSpec(
    name="smbios",
    server_name="smbios",
    env_var="PRIMARYSOURCE_SMBIOS_CORPUS",
    fetch_command="primarysource smbios fetch",
    index_command="primarysource smbios index",
    default_dir=corpus_dir,
    instructions=(
        "The DMTF System Management BIOS (SMBIOS) Reference Specification, DSP0134, fetched by the user from "
        "dmtf.org: the entry points, the structure header and string rules, and every structure type that "
        "`dmidecode` prints (Type 0 firmware, 1 system, 2 baseboard, 3 chassis, 4 processor, 7 cache, 9 slots, "
        "16/17 memory, 41 onboard devices ...) with its offsets, lengths and enumerations. Tools are named "
        "smbios_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). A section is "
        "its printed number (dsp0134§7.18 is Memory Device, Type 17; §7.18.2 its Type field values). Check the "
        "version with info/docs before quoting: structure fields are added in each release and the `Spec. Version` "
        "column of a table says which. A missing corpus or index is an error whose 'action:' line is the command "
        "to run (`primarysource smbios fetch`, `primarysource smbios index`)."
    ),
    cite_example="SMBIOS Reference Specification (DSP0134) §7.18",
    ref_prefix="smbios:",
    blend_search=True,
    rank_adjust=type_adjust,
)
