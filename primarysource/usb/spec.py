"""The usb collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

import re

from primarysource.usb.paths import corpus_dir
from primarysource.pdfcorpus.models import Document
from primarysource.pdfcorpus.spec import CorpusSpec

_DATE = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def provenance(document: Document) -> str:
    """The file a usb citation quotes: slug, document date and the PDF's sha256, as the corpus index records them.

    A date or digest that is not one (the index holds any non-empty string) is left out, never filled in.
    """
    parts = [document.doc_id]
    if _DATE.fullmatch(document.date):
        parts.append(f"dated {document.date}")
    if _SHA256.fullmatch(document.sha256):
        parts.append(f"sha256 {document.sha256}")
    return ", ".join(parts)


SPEC = CorpusSpec(
    name="usb",
    server_name="usblib",
    env_var="USBLIB_CORPUS",
    fetch_command="primarysource usb fetch",
    index_command="primarysource usb index",
    default_dir=corpus_dir,
    instructions=(
        "USB-IF specifications from a locally fetched corpus. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Search hits start with that ref; a read's 'next:' line is a ref to pass back to read. Documents are addressed by doc_id or by number. A ref pinned to the PDF, '<doc_id>@<sha256 prefix>§<section>' (cite gives one), is refused when the file has since been re-issued. Check info(doc) for status before quoting. A missing corpus or search index is an error whose 'action:' line is the command to run (`primarysource usb fetch`, `primarysource usb index`)."
    ),
    cite_example='USB-IF CCID Rev 1.1 §6.1.1',
    provenance=provenance,
    pinned_refs=True,
    ref_prefix="usb:",
)
