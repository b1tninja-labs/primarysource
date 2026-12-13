"""The bluetooth collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from collections.abc import Mapping

from primarysource.bluetooth import catalogue
from primarysource.bluetooth.paths import corpus_dir, home
from primarysource.errors import LibError
from primarysource.pdfcorpus.models import Document
from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.standing import Edition, warning


def _order(revision: str) -> int:
    """`1.10` is later than `1.9`, and `1.0.1` later than `1.0`. Zero when the revision is not dotted numbers."""
    pieces = revision.split(".")
    if len(pieces) > 4 or not all(piece.isdigit() for piece in pieces):
        return 0
    order = 0
    for part in [int(piece) for piece in pieces] + [0] * (4 - len(pieces)):
        order = order * 1000 + min(part, 999)
    return order


def later_version(document: Document, defaults: Mapping[str, str]) -> str:
    """A later adopted version of the same title, from the cached catalogue. A draft is not the text that replaces
    an adopted one. A version that was never fetched is still named."""
    try:
        entries = catalogue.read(home() / "catalogue.json")
    except LibError:
        return ""
    mine = next((entry for entry in entries if entry.slug == document.doc_id), None)
    if mine is None or not _order(mine.revision):
        return ""
    texts = SPEC.corpus_dir() / "text"
    family = [
        Edition(
            f"bluetooth:{entry.slug}",
            _order(entry.revision),
            current=entry.status.lower() in ("adopted", "approved") and not entry.withdrawal,
            imported=(texts / f"{entry.slug}.txt").is_file(),
        )
        for entry in entries
        if entry.title == mine.title and _order(entry.revision)
    ]
    reading = next(item for item in family if item.ref == f"bluetooth:{mine.slug}")
    return warning(reading, family)


SPEC = CorpusSpec(
    name="bluetooth",
    server_name="bluetooth",
    env_var="PRIMARYSOURCE_BLUETOOTH_CORPUS",
    fetch_command="primarysource bluetooth fetch",
    index_command="primarysource bluetooth index",
    default_dir=corpus_dir,
    instructions=(
        "Bluetooth SIG specifications (Core, profiles, services, mesh, assigned-number supplements), fetched by the "
        "user from bluetooth.com. Tools are named bluetooth_<tool>. search('<words>') -> "
        "read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Documents are addressed by doc_id, the last part "
        "of the spec's page address (core-specification-6-3, battery-service, hands-free-profile-1-10), or by "
        "number. Refs look like bluetooth:battery-service§3.1; the bluetooth: prefix is optional. Check info(doc) "
        "for status (adopted, draft, deprecated, withdrawn) before quoting. A missing corpus or index is an error "
        "whose 'action:' line is the command to run (`primarysource bluetooth fetch` or `... index`)."
    ),
    cite_example="Bluetooth Battery Service 1.1 §3.1",
    ref_prefix="bluetooth:",
    standing=later_version,
)
