"""The riscv collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.riscv.paths import corpus_dir

SPEC = CorpusSpec(
    name="riscv",
    server_name="riscv",
    env_var="PRIMARYSOURCE_RISCV_CORPUS",
    fetch_command="primarysource riscv fetch",
    index_command="primarysource riscv index",
    default_dir=corpus_dir,
    instructions=(
        "RISC-V specifications, fetched by the user from the publishers' GitHub releases (CC-BY-4.0): the ISA "
        "manual (riscv-spec: unprivileged, privileged and hypervisor, a commit snapshot and not a ratified "
        "edition: instruction encodings, extension names such as Zicsr and Svinval, CSRs such as hstatus, hgatp "
        "and vsatp, H-extension instructions such as HFENCE.GVMA and HLV.W), the ELF psABI (riscv-abi, v2.0-rc1, "
        "a pre-release), the Supervisor Binary Interface (riscv-sbi, v3.0), the Advanced Interrupt Architecture "
        "(riscv-aia: APLIC, IMSIC), the IOMMU (riscv-iommu), the RVA23 profile (rva23-profile), the server "
        "platform (riscv-server-platform), the Boot and Runtime Services spec (riscv-brs) and the UEFI protocol "
        "spec (riscv-uefi). Tools are named riscv_<tool>. search('<words>') -> read('<doc_id>§<section>') -> "
        "cite('<doc_id>§<section>'). An instruction or CSR name finds its section: search('HFENCE.GVMA'), "
        "search('hgatp'). Name the document you mean: search covers every document unless you pass doc. Check "
        "the version and status with info/docs before quoting. A missing corpus or index is an error whose "
        "'action:' line is the command to run (`primarysource riscv fetch`, `primarysource riscv index`)."
    ),
    cite_example="The RISC-V Instruction Set Manual (riscv-spec) §18.5",
    ref_prefix="riscv:",
    blend_search=True,
)
