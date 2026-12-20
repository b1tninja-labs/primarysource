"""The control splitter against NIST's OSCAL catalogues, over the fetched corpus (docs/validation.md). Read-only.

A publication is compared when the corpus holds `<doc_id>-oscal.xml` beside its text. The splitter runs on the
stored text without the catalogue, so this measures what it finds alone. Ids and counts are printed, no text.
"""

from __future__ import annotations

from primarysource.nist.ingest.controls import split_control_sections
from primarysource.nist.ingest.oscal_controls import catalogue_from_oscal
from primarysource.nist.paths import corpus_dir
from primarysource.pdfcorpus.index import read_index


def main() -> int:
    corpus = corpus_dir()
    if not (corpus / "index.json").is_file():
        print(f"{corpus} is not fetched: run `primarysource nist fetch`")
        return 1
    found = listed = split = 0
    for document in read_index(corpus / "index.json"):
        catalogue_file = corpus / f"{document.doc_id}-oscal.xml"
        text_file = corpus / document.text_file
        if document.doc_id.endswith("-oscal") or not (catalogue_file.is_file() and text_file.is_file()):
            continue
        wanted = {control for control, _title in catalogue_from_oscal(catalogue_file.read_bytes())}
        with text_file.open(encoding="utf-8", newline="") as handle:
            have = {section.id for section in split_control_sections(handle.read())}
        missing = sorted(wanted - have)
        print(f"{document.doc_id}: {len(wanted & have)}/{len(wanted)} controls, first missing: {missing[:5]}")
        found += len(wanted & have)
        listed += len(wanted)
        split += len(have)
    if not listed:
        print(f"a publication with an OSCAL catalogue is not fetched in {corpus}")
        return 1
    print(f"catalogue controls found {found}/{listed}, split controls the catalogue has {found}/{split}")
    return 0


raise SystemExit(main())
