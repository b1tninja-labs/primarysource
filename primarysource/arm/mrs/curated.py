"""What the open-source Arm data leaves out and a reader asks for first: the names of the exception classes, and which
register or feature a plain-language phrase means.

This is written for this library, not read from the data. The release has no titles, no descriptions and no value
meanings (`docs/arm.md`), so `ESR_EL2.EC` is a list of bit patterns, and a search for "thread pointer" finds
nothing. The exception-class numbers are architectural and every one listed here is checked against the patterns
the data allows for `ESR_EL2.EC`; the names are short paraphrases, and the Arm ARM is the authority.
"""

from __future__ import annotations

import re

ESR_REGISTERS = frozenset({"ESR_EL1", "ESR_EL2", "ESR_EL3"})

ESR_EC: dict[int, str] = {
    0x00: "unknown reason",
    0x01: "trapped WFI or WFE",
    0x03: "trapped MCR or MRC, coprocessor 15 (AArch32)",
    0x04: "trapped MCRR or MRRC, coprocessor 15 (AArch32)",
    0x05: "trapped MCR or MRC, coprocessor 14 (AArch32)",
    0x06: "trapped LDC or STC (AArch32)",
    0x07: "trapped access to SVE, Advanced SIMD or floating point",
    0x08: "trapped VMRS (AArch32)",
    0x09: "trapped pointer authentication instruction or key access",
    0x0A: "trapped LD64B, ST64B, ST64BV or ST64BV0",
    0x0C: "trapped MRRC, coprocessor 14 (AArch32)",
    0x0D: "branch target exception (BTI)",
    0x0E: "illegal execution state",
    0x11: "SVC in AArch32",
    0x12: "HVC in AArch32",
    0x13: "SMC in AArch32",
    0x15: "SVC in AArch64",
    0x16: "HVC in AArch64",
    0x17: "SMC in AArch64",
    0x18: "trapped MSR, MRS or system instruction in AArch64",
    0x19: "trapped access to SVE",
    0x1A: "trapped ERET, ERETAA or ERETAB",
    0x1C: "pointer authentication failure (FPAC)",
    0x1D: "trapped access to SME",
    0x20: "instruction abort from a lower exception level",
    0x21: "instruction abort from the same exception level",
    0x22: "PC alignment fault",
    0x24: "data abort from a lower exception level",
    0x25: "data abort from the same exception level",
    0x26: "SP alignment fault",
    0x27: "memory operation (FEAT_MOPS) exception",
    0x28: "trapped floating-point exception (AArch32)",
    0x2C: "trapped floating-point exception (AArch64)",
    0x2D: "guarded control stack exception",
    0x2F: "SError interrupt",
    0x30: "breakpoint from a lower exception level",
    0x31: "breakpoint from the same exception level",
    0x32: "software step from a lower exception level",
    0x33: "software step from the same exception level",
    0x34: "watchpoint from a lower exception level",
    0x35: "watchpoint from the same exception level",
    0x38: "BKPT in AArch32",
    0x3A: "vector catch (AArch32)",
    0x3C: "BRK in AArch64",
}


def ec_unit(register: str) -> str | None:
    """A unit listing the exception classes for `ESR_ELx`, or None for any other register."""
    if register not in ESR_REGISTERS:
        return None
    rows = [f"  0x{code:02X} (0b{code:06b})  {name}" for code, name in sorted(ESR_EC.items())]
    return (
        f"EC (bits [31:26]) values by name: written for this library, not in the Arm data; "
        f"{register}.EC holds one of these, and the Arm ARM is the authority; the ISS layout of each class is in "
        f"arm:reg/{register}.ISS\n" + "\n".join(rows)
    )


CONCEPTS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("thread pointer", "tls register", "thread id"), ("TPIDR_EL0", "TPIDRRO_EL0", "TPIDR_EL1", "TPIDR_EL2")),
    (("virtual timer",), ("CNTV_CTL_EL0", "CNTV_CVAL_EL0", "CNTV_TVAL_EL0", "CNTVOFF_EL2")),
    (("physical timer",), ("CNTP_CTL_EL0", "CNTP_CVAL_EL0", "CNTP_TVAL_EL0", "CNTHCTL_EL2")),
    (("hypervisor timer", "el2 timer"), ("CNTHP_CTL_EL2", "CNTHP_CVAL_EL2", "CNTHP_TVAL_EL2")),
    (("timer frequency", "counter frequency"), ("CNTFRQ_EL0",)),
    (("system counter", "counter value"), ("CNTVCT_EL0", "CNTPCT_EL0")),
    (("exception syndrome", "syndrome register", "exception class"), ("ESR_EL1", "ESR_EL2")),
    (("fault address",), ("FAR_EL1", "FAR_EL2", "HPFAR_EL2")),
    (("vector base", "exception vector", "vector table"), ("VBAR_EL1", "VBAR_EL2")),
    (
        ("translation table base", "page table base", "page table root"),
        ("TTBR0_EL1", "TTBR1_EL1", "TTBR0_EL2", "VTTBR_EL2"),
    ),
    (("stage 2", "stage-2", "second stage"), ("VTTBR_EL2", "VTCR_EL2", "HPFAR_EL2")),
    (("translation control",), ("TCR_EL1", "TCR_EL2", "VTCR_EL2")),
    (("memory attribute", "memory attributes"), ("MAIR_EL1", "MAIR_EL2")),
    (("system control register",), ("SCTLR_EL1", "SCTLR_EL2")),
    (("hypervisor configuration", "hypervisor control", "trap configuration"), ("HCR_EL2",)),
    (("saved program status", "saved status"), ("SPSR_EL1", "SPSR_EL2")),
    (("exception link", "exception return address"), ("ELR_EL1", "ELR_EL2")),
    (("current exception level", "current el"), ("CurrentEL",)),
    (("stack pointer",), ("SP_EL0", "SP_EL1", "SP_EL2")),
    (("cpu affinity", "core id", "processor affinity", "cpu id"), ("MPIDR_EL1", "VMPIDR_EL2")),
    (("main id", "cpu model", "processor id"), ("MIDR_EL1", "VPIDR_EL2")),
    (("interrupt acknowledge",), ("ICC_IAR1_EL1", "ICC_IAR0_EL1")),
    (("end of interrupt",), ("ICC_EOIR1_EL1", "ICC_EOIR0_EL1", "ICC_DIR_EL1")),
    (("list register", "virtual interrupt injection"), ("ICH_LR_EL2", "ICH_HCR_EL2")),
    (("priority mask",), ("ICC_PMR_EL1",)),
    (("interrupt mask", "mask interrupts"), ("DAIF",)),
    (("condition flags",), ("NZCV",)),
    (("pointer authentication", "pointer signing"), ("FEAT_PAuth", "FEAT_PAuth2", "FEAT_FPAC", "APIAKeyLo_EL1")),
    (("branch target identification", "branch target"), ("FEAT_BTI", "BTI")),
    (("memory tagging", "memory tag"), ("FEAT_MTE", "FEAT_MTE2", "FEAT_MTE3")),
    (("nested virtualization", "nested virtualisation"), ("FEAT_NV", "FEAT_NV2", "VNCR_EL2")),
    (("virtualization host extensions", "host extensions"), ("FEAT_VHE",)),
    (("scalable vector",), ("FEAT_SVE", "FEAT_SVE2")),
    (("scalable matrix",), ("FEAT_SME", "FEAT_SME2")),
    (("large system extensions", "atomic instructions", "atomics"), ("FEAT_LSE", "CASAL", "LDADD")),
    (("52-bit", "large physical address", "large va"), ("FEAT_LPA", "FEAT_LPA2")),
    (("realm management", "confidential compute"), ("FEAT_RME",)),
    (("secure el2",), ("FEAT_SEL2",)),
    (("random number",), ("FEAT_RNG", "RNDR")),
    (("hardware dirty", "dirty bit", "access flag"), ("FEAT_HAFDBS",)),
    (("permission indirection",), ("FEAT_S1PIE", "FEAT_S2PIE")),
    (("guarded control stack", "shadow stack"), ("FEAT_GCS",)),
    (("fine-grained trap", "fine grained trap"), ("FEAT_FGT", "HFGRTR_EL2", "HFGWTR_EL2", "HFGITR_EL2")),
    (("counter virtualization", "counter virtualisation"), ("FEAT_ECV", "CNTPOFF_EL2")),
    (("forced write-back", "stage 2 cacheability"), ("FEAT_S2FWB",)),
    (("hypervisor call",), ("HVC",)),
    (("secure monitor call",), ("SMC",)),
    (("supervisor call", "system call"), ("SVC",)),
    (("exception return",), ("ERET",)),
    (("wait for interrupt",), ("WFI",)),
    (("wait for event",), ("WFE",)),
    (("barrier", "memory barrier"), ("DSB", "DMB", "ISB")),
    (("exclusive load", "exclusive store", "load exclusive"), ("LDXR", "STXR", "LDAXR", "STLXR", "CLREX")),
    (("compare and swap",), ("CAS", "CASAL")),
    (("zero block", "zero a cache line", "cache zero"), ("DC ZVA", "DCZID_EL0")),
    (("tlb invalidate", "invalidate tlb", "tlb maintenance"), ("TLBI VMALLE1", "TLBI VAE1", "TLBI ALLE1")),
    (("address translation instruction", "translate address"), ("AT S1E1R", "AT S12E1R", "PAR_EL1")),
    (("cache maintenance",), ("DC CIVAC", "DC CVAC", "DC ISW", "IC IALLU")),
)
"""(phrases, names): a query holding one of the phrases also names these registers, features and instructions.
Each name was checked against the 2026-12 release; a name the data lacks is skipped, not an error."""


def _plain(text: str) -> str:
    """Lower case words separated by single spaces: `Virtual-timer?` and `virtual timer` are the same phrase."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def concept_names(query: str) -> list[str]:
    """The names for every phrase of `CONCEPTS` found in `query`, in table order, each once."""
    text = f" {_plain(query)} "
    found: list[str] = []
    for phrases, names in CONCEPTS:
        if any(f" {_plain(p)} " in text for p in phrases):
            found.extend(n for n in names if n not in found)
    return found
