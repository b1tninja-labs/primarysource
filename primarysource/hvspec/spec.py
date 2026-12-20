"""The hvspec collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource import refdocs
from primarysource.fetch import Transport
from primarysource.hvspec import paths
from primarysource.hvspec.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

TRANSPORT: Transport | None = None
"""Replaces the network in tests; None is the real transport."""


def _autofetch() -> None:
    """The first use of the collection downloads its documents; none needs the owner's acceptance."""
    refdocs.autofetch(SPEC, paths.sources_file(), paths.home(), TRANSPORT)


SPEC = CorpusSpec(
    name="hvspec",
    server_name="hvspec",
    env_var="PRIMARYSOURCE_HVSPEC_CORPUS",
    fetch_command="primarysource hvspec fetch",
    index_command="primarysource hvspec index",
    autofetch=_autofetch,
    default_dir=corpus_dir,
    instructions=(
        "Microsoft Hypervisor specifications as PDFs, fetched by the user from Microsoft's "
        "Virtualization-Documentation repository: the Top Level Functional Specification (TLFS) versions 6.0b "
        "(tlfs-6.0b, February 2020, the last PDF), 5.0c, 4.0b, 3.0a and 2.0a, and 'Requirements for Implementing the "
        "Microsoft Hypervisor Interface' (hv1-requirements, June 2012: the minimal HV#1 interface a third-party "
        "hypervisor must implement). Tools are named hvspec_<tool>. search('<words>') -> read('<doc_id>§<section>') "
        "-> cite('<doc_id>§<section>'). A section is its printed number (tlfs-6.0b§2.4). Name the version you "
        "mean: search covers every document unless you pass doc. Microsoft says no new TLFS PDFs will be published "
        "and that its Learn pages are the main reference: the msdocs collection holds them (family tlfs), so "
        "compare before quoting a PDF. A table is read from the raw text with read('<doc_id>§table-<n>') where the "
        "document has captions. A missing corpus or index is an error whose 'action:' line is the command to run "
        "(`primarysource hvspec fetch`, `primarysource hvspec index`)."
    ),
    cite_example="Hypervisor Top Level Functional Specification v6.0b §2.4",
    ref_prefix="hvspec:",
)
