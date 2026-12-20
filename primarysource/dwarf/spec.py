"""The dwarf collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.dwarf.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="dwarf",
    server_name="dwarf",
    env_var="PRIMARYSOURCE_DWARF_CORPUS",
    fetch_command="primarysource dwarf fetch",
    index_command="primarysource dwarf index",
    default_dir=corpus_dir,
    instructions=(
        "DWARF standards and GNU debug-information notes, fetched by the user: DWARF 5, 4, 3, 2 and 1.1 from "
        "dwarfstd.org, the Arm DWARF supplements (aadwarf64, aadwarf32) and the GDB manual pages for "
        ".gnu_debuglink, build-id and the .gdb_index format. Tools are named dwarf_<tool>. search('<words>') "
        "-> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Documents are addressed by doc_id "
        "(dwarf5, dwarf4, dwarf3, dwarf2, dwarf1, aadwarf64, gdb-separate-debug-files) or by number; a "
        "section is its printed number (dwarf5§6.2). Name the version you mean: search covers every document "
        "unless you pass doc. info(doc) gives the version and status (dwarf5 is final, the earlier ones "
        "superseded). A missing corpus or index is an error whose 'action:' line is the command to run "
        "(`primarysource dwarf fetch`, `primarysource dwarf index`)."
    ),
    cite_example="DWARF Version 5 §6.2",
    blend_search=True,
    superseded_weight=0.3,
    ref_prefix="dwarf:",
)
