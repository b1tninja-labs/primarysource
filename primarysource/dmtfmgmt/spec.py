"""The dmtfmgmt collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.dmtfmgmt.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="dmtfmgmt",
    server_name="dmtfmgmt",
    env_var="PRIMARYSOURCE_DMTFMGMT_CORPUS",
    fetch_command="primarysource dmtfmgmt fetch",
    index_command="primarysource dmtfmgmt index",
    default_dir=corpus_dir,
    instructions=(
        "Other DMTF management standards, fetched by the user from dmtf.org: the Open Virtualization Format dsp0243 "
        "(envelope, VirtualHardwareSection, the core metadata sections) and its deployment profile dsp0265; "
        "WS-Management dsp0226 (Get, Put, Enumerate, Pull, Subscribe) and the WS-CIM mapping dsp0230; CIM-RS "
        "dsp0210; "
        "the CIM Query Language dsp0202; Cloud Auditing (CADF) dsp0262; CIMI dsp0263 and CIMI-CIM dsp0264; DASH "
        "implementation requirements dsp0232; the management profile usage guide dsp1001 and the virtualization "
        "profiles dsp1042 and dsp1057; Alert Standard Format dsp0136; CMDBf dsp0252; "
        "NC-SI dsp0222 (a manual import: dmtf.org disallows automated fetching of it, so it is "
        "read from the owner's own copy with `fetch dsp0222 --file dsp0222=PATH`). The CIM core specifications are "
        "in the `dmtf` collection, the schema in `cimschema`, SMBIOS in `smbios`, PMCI in `pmci` and Redfish in "
        "`redfish`. Tools are named dmtfmgmt_<tool>. search('<words>') -> read('<doc_id>§<section>') -> "
        "cite('<doc_id>§<section>'). A section is its printed number (dsp0243§8.1 is VirtualHardwareSection); an "
        "annex is dsp0243§annexD, its headings dsp0262§annexA.2, and a table in a long section is dsp0226§14.6.T39. "
        "Search covers every document unless you pass doc. Check the version with "
        "info/docs before quoting: each document is the newest published edition on the day it was fetched, and "
        "several (ASF, CQL, CMDBf, the 2010 profiles) are old and no longer revised. A missing corpus or index is an "
        "error whose 'action:' line is the command to run (`primarysource dmtfmgmt fetch`, "
        "`primarysource dmtfmgmt index`)."
    ),
    also="redfish",
    cite_example="Open Virtualization Format Specification (DSP0243) §8.1",
    ref_prefix="dmtfmgmt:",
)
