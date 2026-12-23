"""The x86platform collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.x86platform.paths import corpus_dir

SPEC = CorpusSpec(
    name="x86platform",
    server_name="x86platform",
    env_var="PRIMARYSOURCE_X86PLATFORM_CORPUS",
    fetch_command="primarysource x86platform fetch [--file DOC_ID=PATH] [--accept-terms]",
    index_command="primarysource x86platform index",
    default_dir=corpus_dir,
    instructions=(
        "x86 platform documents. Fetched from cdrdv2.intel.com behind the terms gate: Intel VT-d (vt-d), Intel TDX "
        "(tdx-module, tdx-1.0) and the Intel 100 and 200 series PCH datasheets volume 2 (pch-100-vol2, "
        "pch-200-vol2: LPC, RTC, SMBus, SPI, GPIO and the other register sets). The TI TL16C550C UART "
        "(tl16c550c) is import-only, from the user's own copy. Fetched from unofficial university-course mirrors "
        "the user approved (check the revision on each title page): the 82093AA I/O APIC (ioapic-82093aa), the "
        "MultiProcessor Specification 1.4 (mp-spec-1.4), the 8259A PIC (8259a), the 82C54 PIT (82c54), the "
        "PC16550D UART (pc16550d), the M48T86 RTC (m48t86, a stand-in for the MC146818, which has no available "
        "datasheet) and HPET 1.0a (hpet-1.0a). The BIOS Boot Specification 1.01 (bios-boot-1.01, a course-page "
        "mirror) and Plug and Play BIOS 1.0A (pnp-bios-1.0a, import-only) are listed with their notices unread. "
        "The 8042 keyboard controller has no official document; the PCIe "
        "base specification is PCI-SIG members only and is not here. Tools are named x86platform_<tool>. "
        "search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Name the document you mean: "
        "search covers every document unless you pass doc. A missing corpus or index is an error whose 'action:' "
        "line is the command to run (`primarysource x86platform fetch`, `primarysource x86platform index`)."
    ),
    cite_example="82093AA I/O APIC Datasheet §3.2",
    ref_prefix="x86platform:",
)
