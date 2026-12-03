"""Read what `importer.import_pdf` stored for an 802 standard: its clause outline from the PDF's bookmarks, and
a clause's sentences (`802.1Q-2022§5.4¶2`).

The clause cutting is the core's `readers.bookmarks.cut` (`cl.segment_bookmarks`) run over the stored page text and
bookmarks, so a standard imported before reading existed reads without a re-import. A clause's span is its own
text, up to the next bookmark; a subclause is read by its own ref.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from primarysource import budget, cursor
from primarysource.errors import LibError
from primarysource.ieee import IEEE802
from primarysource.ieee.catalogue import edition
from primarysource.ieee.importer import INSTALL_RECORD, collection_home, normalise_designation
from primarysource.model import span_hash
from primarysource.readers.bookmarks import cut
from primarysource.refs import Ref
from primarysource.render import render


def installed(designation: str, home: Path | None = None) -> Path:
    """The directory of an imported 802 standard, or a LibError that says how to import it."""
    pinned = edition("ieee802", normalise_designation(designation))
    root = collection_home("ieee802", home) / pinned.id
    if not (root / INSTALL_RECORD).is_file():
        raise LibError(
            f"{pinned.id} is not imported",
            "",
            f"obtain the PDF yourself from {pinned.page_url} (IEEE GET Program terms, see docs/ieee.md), then run "
            f"primarysource ieee802 import <file.pdf> {pinned.id}",
        )
    return root


def outline(designation: str, *, home: Path | None = None) -> str:
    """The PDF's bookmarks, indented by depth, with a ref for each numbered clause and its PDF page."""
    root = installed(designation, home)
    pinned = edition("ieee802", normalise_designation(designation))
    entries = json.loads((root / "outline.json").read_text(encoding="utf-8"))
    lines = []
    for entry in entries:
        ref = IEEE802.grammar.format(Ref(pinned.id, entry["clause"])) if entry["clause"] else ""
        where = f"p. {entry['page']}" if entry["page"] else "no page"
        parts = [entry["title"], ref, f"({where})"]
        lines.append("  " * (entry["depth"] - 1) + "  ".join(part for part in parts if part))
    body = "\n".join(lines) if lines else f"{pinned.id} has no bookmarks"
    return render(body, {"cite": f"{pinned.designations[0]}, {pinned.title}", "unit": IEEE802.unit})


def sections(designation: str, *, home: Path | None = None) -> list[dict[str, Any]]:
    """The stored standard cut into clauses: `{"id", "title", "depth", "page", "text"}`, a sentence a line."""
    root = installed(designation, home)
    entries = json.loads((root / "outline.json").read_text(encoding="utf-8"))
    pages = json.loads((root / "pages.json").read_text(encoding="utf-8"))
    if not pages:
        raise LibError(f"{root.name} has no stored page text", "import the PDF again: primarysource ieee802 import")
    marks = []
    last = 0
    for entry in entries:
        last = (entry["page"] - 1) if entry["page"] else last
        marks.append((entry["title"], last, max(entry["depth"] - 1, 0)))
    found, _ = cut(pages, marks)
    return found


def read(ref_text: str, max_tokens: int = 2000, *, home: Path | None = None) -> str:
    """The sentences of a clause, cut at sentence boundaries within `max_tokens`. `802.1Q-2022§5.4` reads from the
    first sentence, `802.1Q-2022§5.4¶3` from the third; `next:` is the ref that reads on."""
    ref = IEEE802.grammar.parse(ref_text)
    if ref.doc is None or ref.section is None:
        raise LibError(
            f"{ref_text}: a clause needs a standard and a section", "write 802.1Q-2022§5.4, see ieee802_outline"
        )
    pinned = edition("ieee802", normalise_designation(ref.doc))
    wanted = [s for s in sections(pinned.id, home=home) if s["id"] == ref.section]
    if not wanted:
        raise LibError(f"{ref_text}: {pinned.id} has no clause {ref.section}", "ieee802_outline lists the clauses")
    section = wanted[0]
    units = [line for line in section["text"].splitlines() if line]
    if not units:
        raise LibError(f"{ref_text}: that clause has no text of its own", "read its subclauses, see ieee802_outline")
    first = cursor.first_unit(ref.para, len(units), "sentences", ref_text)
    chosen = budget.page(units, start=first, max_tokens=max_tokens)
    body = "\n".join(chosen.units)
    scope = f"{pinned.id}§{section['id']}"
    label = cursor.para_label(ref.para, chosen)
    footer = {
        "cite": f"{pinned.designations[0]}, {pinned.title}, {section['title']}" + (f" ¶{label}" if label else ""),
        "unit": IEEE802.unit,
        "span": span_hash(body),
        "next": cursor.read_next(scope, chosen),
    }
    return render(body, footer)
