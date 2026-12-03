"""The nist collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from primarysource.errors import LibError
from primarysource.nist.paths import corpus_dir
from primarysource.pdfcorpus.models import Document
from primarysource.pdfcorpus.spec import CorpusSpec


def publication_name(key: str) -> str:
    """A reference with its issuer stripped: "nist sp 800-53 low" -> "800-53 low", "nist csf" -> "csf"."""
    name = re.sub(r"^nist ", "", key)
    name = re.sub(r"^(special publication|sp|csrc) ", "", name)
    # "csf v2.0", "csf version 2.0", "csf-2.0" are "csf 2.0".
    return re.sub(r"^([a-z][a-z-]*?)[ -](?:v|version )(?=\d)", r"\g<1> ", name)


_REVISION = re.compile(r"^(?P<pub>\d+-\d+[a-z]?)\s*[ -]?\s*(?:revision|rev\.?|r)\s*(?P<rev>\d+)$")


def pin_revision(key: str, documents: tuple[Document, ...], defaults: Mapping[str, str]) -> Document | None:
    """Pick the edition a reference names: "800-53 rev 4", "sp 800-53r5", "800-53 revision 5".

    None when the reference names no revision. A revision the corpus does not hold is an error that lists the
    ones it does. Of the documents carrying that revision (the PDF and its OSCAL catalogue, a baseline profile),
    the publication's default wins when it is one of them, then the PDF, then the first in the index.
    """
    from primarysource.nist.ingest.status import csrc_number_for, publication_key

    match = _REVISION.match(publication_name(key))
    if match is None:
        return None
    publication, revision = match["pub"], match["rev"]
    wanted = f"{publication} rev. {revision}"
    held: dict[str, list[Document]] = {}
    for document in documents:
        number = csrc_number_for(document.doc_id)
        if number and publication_key(number).lower() == publication:
            held.setdefault(number, []).append(document)
    candidates = next((docs for number, docs in held.items() if number.lower() == wanted), [])
    if not candidates:
        if not held:
            return None  # not a publication this corpus holds at all: the usual unknown-document error
        revisions = ", ".join(sorted(n.rsplit(" ", 1)[-1] for n in held if " Rev. " in n)) or "none"
        raise LibError(
            f"{publication} has no revision {revision} in the corpus (revisions held: {revisions})",
            "nist_search('<words>') finds what the corpus does hold",
        )
    preferred = defaults.get(publication) or defaults.get(publication.upper())
    ordered = sorted(candidates, key=lambda d: (d.doc_id != preferred, d.doc_id.endswith("-oscal"), len(d.doc_id)))
    return ordered[0]


def _read_defaults(root: Path) -> Mapping[str, str]:
    from primarysource.nist.ingest.status import read_defaults

    return read_defaults(root)


SPEC = CorpusSpec(
    name="nist",
    server_name="nistlib",
    env_var="NISTLIB_CORPUS",
    fetch_command="primarysource nist fetch",
    index_command="primarysource nist index",
    default_dir=corpus_dir,
    instructions=(
        "NIST publications (SP 800-73 PIV, SP 800-78, SP 800-76, FIPS 201) from a locally fetched corpus. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Search hits start with that ref; a read's 'next:' line is a ref to pass back to read. Documents are addressed by doc_id or by number. Check info(doc) for status before quoting. A missing corpus or search index is an error whose 'action:' line is the command to run (`primarysource nist fetch`, `primarysource nist index`)."
    ),
    cite_example='NIST SP 800-73pt2-5 §3.2.4',
    read_defaults=_read_defaults,
    alias=publication_name,
    pin=pin_revision,
)
