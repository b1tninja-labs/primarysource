"""The nicsrc collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.nicsrc.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="nicsrc",
    server_name="nicsrc",
    env_var="PRIMARYSOURCE_NICSRC_CORPUS",
    fetch_command="primarysource nicsrc fetch",
    index_command="primarysource nicsrc index",
    default_dir=corpus_dir,
    instructions=(
        "Linux kernel network-driver source and documentation, fetched by the user at one pinned commit of "
        "torvalds/linux (GPL-2.0 family, each file's SPDX tag is in `list`): the vmxnet3 device definitions "
        "(vmxnet3-defs, vmxnet3-int), the Hyper-V netvsc driver (hyperv-net header, netvsc, rndis-filter), "
        "include/linux/rndis.h (rndis), and the kernel's Intel e1000 and e1000e driver guides. Tools are named "
        "nicsrc_<tool>. search('<words>') -> read('<doc_id>§<name>') -> cite('<doc_id>§<name>'). In a C file a "
        "section is one function, struct, union, enum, typedef or #define, named by its identifier "
        "(netvsc§netvsc_send, rndis§RNDIS_MSG_INIT); a name declared twice gets -2. The lines before the first "
        "declaration are `preamble`. outline('<doc_id>') lists the names. A missing corpus or index is an error "
        "whose 'action:' line is the command to run (`primarysource nicsrc fetch`, `primarysource nicsrc index`)."
    ),
    cite_example="nicsrc:netvsc§netvsc_send",
    ref_prefix="nicsrc:",
)
