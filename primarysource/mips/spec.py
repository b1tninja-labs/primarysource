"""The mips collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.mips.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="mips",
    server_name="mips",
    env_var="PRIMARYSOURCE_MIPS_CORPUS",
    fetch_command="primarysource mips fetch --file DOC_ID=PATH",
    index_command="primarysource mips index",
    default_dir=corpus_dir,
    instructions=(
        "MIPS architecture documents, imported by the user from their own copies of the PDFs (the publisher's "
        "document site is gone; only md00086 and md00090 can be fetched, from an unofficial course mirror): "
        "the MIPS32 and MIPS64 Architecture for Programmers "
        "volumes (md00086 and md00087, Vol. II the instruction set; md00090, Vol. III the privileged resource "
        "architecture), microMIPS32 (md00582), the DSP, MSA, VZ and MT modules (md00374, md00868, md00846, "
        "md00452) and the MIPS ABIs Described document (md00305). Tools are named "
        "mips_<tool>. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Name the "
        "document you mean: search covers every document unless you pass doc. Check the revision with info/docs "
        "before quoting: release 6 removed and renamed instructions that release 5 has. A missing corpus or index "
        "is an error whose 'action:' line is the command to run (`primarysource mips fetch --file DOC_ID=PATH`, "
        "`primarysource mips index`)."
    ),
    cite_example="MIPS32 Architecture for Programmers Vol. II, ADD",
    ref_prefix="mips:",
    blend_search=True,
)
