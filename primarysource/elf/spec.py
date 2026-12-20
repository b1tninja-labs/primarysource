"""The elf collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.elf.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="elf",
    server_name="elf",
    env_var="PRIMARYSOURCE_ELF_CORPUS",
    fetch_command="primarysource elf fetch",
    index_command="primarysource elf index",
    default_dir=corpus_dir,
    instructions=(
        "ELF and ABI documents from their publishers, fetched by the user: the System V gABI (ELF header, "
        "sections, symbols, relocations, program headers, dynamic section), the x86-64, i386, RISC-V and Arm "
        "(AAELF, AAPCS) processor supplements and the Itanium C++ ABI. Tools are named elf_<tool>. "
        "search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Documents are "
        "addressed by doc_id (gabi, x86-64-psabi, riscv-psabi, aaelf64, itanium-cxx-abi) or by number. HTML "
        "documents (gabi, itanium-cxx-abi) have ids like gabi§4.eheader.elf-identification or itanium-cxx-"
        "abi§5.1; PDFs use the printed numbers. info(doc) gives the version and status: gabi is a 2013 draft,"
        " x86-64-psabi a rolling build; check before quoting. A missing corpus or index is an error whose "
        "'action:' line is the command to run (`primarysource elf fetch`, `primarysource elf index`)."
    ),
    cite_example="System V gABI §4.eheader",
    blend_search=True,
    superseded_weight=0.3,
    ref_prefix="elf:",
)
