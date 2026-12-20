"""The pmci collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.pmci.paths import corpus_dir

SPEC = CorpusSpec(
    name="pmci",
    server_name="pmci",
    env_var="PRIMARYSOURCE_PMCI_CORPUS",
    fetch_command="primarysource pmci fetch",
    index_command="primarysource pmci index",
    default_dir=corpus_dir,
    instructions=(
        "The DMTF Platform Management Components Intercommunication (PMCI) standards, fetched by the user from "
        "dmtf.org. MCTP: base dsp0236 (packet header, message types, control messages), bindings dsp0237 "
        "(SMBus/I2C), "
        "dsp0238 (PCIe VDM), dsp0253 (serial), dsp0254 (KCS), dsp0233 (I3C), dsp0283 (USB), dsp0284 (MMBI), IDs and "
        "codes dsp0239, host interface dsp0256, NVMe-MI binding dsp0235. PLDM: base dsp0240, over MCTP dsp0241, IDs "
        "and codes dsp0245, SMBIOS transfer dsp0246, BIOS control dsp0247, platform monitoring and control dsp0248, "
        "state sets dsp0249, FRU data dsp0257, firmware update dsp0267, Redfish Device Enablement dsp0218. SPDM: "
        "dsp0274, over MCTP dsp0275, secured messages dsp0277 and over MCTP dsp0276, storage binding dsp0286. NC-SI: "
        "dsp0222 and over MCTP dsp0261. The architecture white paper is dsp2015. Tools are named pmci_<tool>. "
        "search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). A section is its printed "
        "number (dsp0236§8.2 is the MCTP packet fields); an annex is dsp0236§annexA, its headings "
        "dsp0257§annexA.2, and a table in a long section is dsp0249§6.3.T4 (Table 4 of "
        "§6.3). Search covers every document unless you pass doc. Check the version with info/docs before "
        "quoting: each document is the newest published edition on the day it was fetched, and codes are added in "
        "each release. A missing corpus or "
        "index is an error whose 'action:' line is the command to run (`primarysource pmci fetch`, "
        "`primarysource pmci index`)."
    ),
    also="redfish",
    cite_example="MCTP Base Specification (DSP0236) §8.2",
    ref_prefix="pmci:",
)
