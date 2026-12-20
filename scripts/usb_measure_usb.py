"""Compare what ``split_sections`` finds in the fetched USB-IF texts with each PDF's numbered bookmarks.

The bookmarks are a list of sections made independently of the splitter, so unlike a count of the sections found
they show a cascade (one missed heading dropping what follows it). Reads the corpus the usb collection serves
(``$USBLIB_CORPUS``), writes nothing, and prints one line per document that has a numbered outline, then a total.
``primarysource validate usb`` runs it.
"""

from __future__ import annotations

import sys

from primarysource.errors import LibError
from primarysource.pdfcorpus import crosscheck
from primarysource.pdfcorpus.split import sequence_errors, split_sections
from primarysource.usb.server.corpus import load_corpus


def main() -> int:
    try:
        import pypdf  # noqa: F401 - without it every outline reads as empty
    except ImportError:
        print("pypdf is not installed, so no PDF outline can be read", file=sys.stderr)
        return 2
    try:
        corpus = load_corpus()
    except LibError as error:
        print(f"usb corpus not fetched: {error.message}", file=sys.stderr)
        return 2
    expected = found = graded = stale = disordered = 0
    for document in corpus.documents:
        text = (corpus.root / document.text_file).read_text(encoding="utf-8")
        sections = split_sections(text)
        stale += sections != document.sections
        disordered += bool(sequence_errors(sections))
        score = crosscheck.score(sections, crosscheck.outline_titles(corpus.root / f"{document.doc_id}.pdf"))
        if score is None:
            continue
        graded += 1
        expected += score.expected
        found += score.found
        print(score.message(document.doc_id))
    total = len(corpus.documents)
    print(f"{stale} of {total} stored indexes differ from the splitter; {disordered} have ids out of order")
    print(f"total: bookmarks found {found}/{expected} in {graded} of {total} documents with a numbered outline")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
