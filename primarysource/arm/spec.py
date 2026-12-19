"""The arm collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.arm.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="arm",
    server_name="arm",
    env_var="PRIMARYSOURCE_ARM_CORPUS",
    fetch_command="primarysource arm fetch",
    index_command="primarysource arm index",
    default_dir=corpus_dir,
    instructions=(
        "Arm documents and data. Fetched from github.com/ARM-software/abi-aa (CC BY-SA 4.0 and a patent "
        "licence): the Application Binary Interface for the Arm Architecture, document ids aapcs64 (procedure call "
        "standard: argument and return registers, stack, alignment), aaelf64 (ELF, relocations), aadwarf64, "
        "sysvabi64, cppabi64, pauthabielf64, memtagabielf64, buildattr64, vfabia64, atomicsabi64, and the 32-bit "
        "aapcs32, aaelf32, ehabi32. Imported from the user's own copies, because Arm's document site refuses "
        "automated clients: the Arm Architecture Reference Manual (arm-arm, DDI 0487), GIC (gic, IHI 0069), SMMU "
        "(smmu, IHI 0070), PSCI (psci, DEN 0022), SMCCC (smccc, DEN 0028), SBSA (sbsa), ACPI for Arm (acpi-arm, "
        "DEN 0093), FF-A (ffa, DEN 0077); a manual is absent until `primarysource arm fetch --file DOC_ID=PATH`. "
        "Tools are named arm_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). "
        "A section is its printed number (aapcs64§6.8). Name the document you mean: search covers every document "
        "unless you pass doc. For registers, instructions and features use data_search('<words>') and "
        "data_read('arm:reg/HCR_EL2'), 'arm:reg/HCR_EL2.TWI' (one field), 'arm:insn/ADD' (all encodings of a "
        "mnemonic) or 'arm:insn/ADD_32_addsub_imm' (one encoding), 'arm:feat/FEAT_VHE': bit ranges, "
        "op0/op1/CRn/CRm/op2 "
        "encodings, instruction bit layouts and the conditions that define each field, from Arm's machine-readable "
        "A-profile data (BSD 3-clause); data_search also takes an encoding ('S3_4_C1_C1_0', 'op0=3 op1=4 CRn=1 "
        "CRm=1 op2=0'), an instruction word ('0xd4000002') or a phrase ('thread pointer'). It has no descriptive "
        "prose or value meanings, which are in the Arm ARM (ESR_ELx.EC class names are added by this library). "
        "Check the revision with info/docs before quoting. A missing corpus or index is an error whose 'action:' "
        "line is the command to run "
        "(`primarysource arm fetch`, `primarysource arm mrs fetch`, `primarysource arm index`)."
    ),
    cite_example="Procedure Call Standard for the Arm 64-bit Architecture §6.8",
    ref_prefix="arm:",
)
