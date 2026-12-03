"""Repair a catalog written before a page was assigned to the specification whose directory holds it.

The first crawl read the specification from a `[MS-NLMP]` tag in the title before it read the URL, so a page
of `ms-authsod` titled `3.3.2 Using the NTLM Protocol [MS-NLMP]` became section 3.3.2 of MS-NLMP, and the real
`3.3.2 NTLM v2 Authentication` was pushed to `3.3.2-2`. `repair_catalog` replays the crawl's assignment over the
catalog rows in their stored order: every row goes to the specification its URL names, and every section id is
derived again with `section_id`, so a number that was only taken by a foreign page is the plain number again. It
rewrites `catalog.json` and moves the stored page files to match. It needs no network, and a second run finds
nothing to change. The search index is not touched here; the command rebuilds it afterwards.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from primarysource.errors import LibError
from primarysource.fsutil import atomic_write
from primarysource.openspecs.site import DOC_ID, SUPPLEMENTS, section_id, url_owner
from primarysource.openspecs.sync import CATALOG, FETCH, _page, _prefer_title, page_file


@dataclass(frozen=True, slots=True)
class Change:
    """One catalog row whose document or section id changes."""

    url: str
    old_doc: str
    old_section: str
    doc: str
    section: str

    @property
    def moved(self) -> bool:
        """True when the page leaves the specification it was filed under."""
        return self.old_doc != self.doc

    def line(self) -> str:
        return f"{self.old_doc}§{self.old_section} -> {self.doc}§{self.section}"


@dataclass(slots=True)
class RepairResult:
    pages: int = 0
    changes: list[Change] = field(default_factory=list)
    retitled: list[tuple[str, str, str]] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    files_moved: int = 0
    dry_run: bool = False

    @property
    def moved(self) -> int:
        return sum(1 for change in self.changes if change.moved)

    @property
    def renamed(self) -> int:
        return len(self.changes) - self.moved

    def report(self) -> str:
        verb = "would change" if self.dry_run else "changed"
        lines = [
            f"{self.pages} catalog pages: {verb} {len(self.changes)} "
            f"({self.moved} moved to the specification their URL names, {self.renamed} renumbered), "
            f"{len(self.retitled)} document titles, {len(self.dropped)} documents with no page left"
        ]
        counts = Counter(change.old_doc for change in self.changes)
        lines += [f"  from {doc}: {count}" for doc, count in sorted(counts.items())]
        lines += [f"  {change.line()}" for change in self.changes]
        lines += [f"  title {doc}: {old!r} -> {new!r}" for doc, old, new in self.retitled]
        lines += [f"  drop document {doc}" for doc in self.dropped]
        if not self.dry_run:
            lines.append(f"{self.files_moved} stored page files moved")
        return "\n".join(lines)


def repair_catalog(home: Path, *, dry_run: bool = False) -> RepairResult:
    """Correct the document and section ids in `catalog.json` and the stored pages. Nothing is downloaded."""
    path = home / CATALOG
    if not path.is_file():
        raise LibError(f"no Open Specifications catalog in {home}", action=FETCH)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LibError(f"{path} is not a readable catalog", action=FETCH) from exc
    rows = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise LibError(f"{path} has no pages", action=FETCH)
    result = RepairResult(pages=len(rows), dry_run=dry_run)
    own_docs = {item.doc for item in SUPPLEMENTS}
    used: dict[str, set[str]] = {}
    for row in rows:
        page = _page(row) if isinstance(row, dict) else None
        if page is None or page.doc in own_docs:
            continue
        doc = url_owner(page.url) or page.doc
        taken = used.setdefault(doc, set())
        section = section_id(page.title, taken)
        taken.add(section)
        if (doc, section) != (page.doc, page.section):
            result.changes.append(Change(page.url, page.doc, page.section, doc, section))
            row["doc"], row["section"] = doc, section
    documents = data.get("documents") if isinstance(data.get("documents"), dict) else {}
    _fix_titles(documents, rows, result)
    if dry_run or not (result.changes or result.retitled or result.dropped):
        return result
    data["documents"] = documents
    result.files_moved = _move_files(home, result.changes)
    atomic_write(path, (json.dumps(data, indent=2) + "\n").encode())
    return result


def _fix_titles(documents: dict[str, str], rows: Sequence[object], result: RepairResult) -> None:
    """A document's title is a title of one of its own pages, and its own heading when the document has one."""
    titles: dict[str, list[str]] = {}
    for row in rows:
        page = _page(row) if isinstance(row, dict) else None
        if page is not None:
            titles.setdefault(page.doc, []).append(page.title)
    for doc in list(documents):
        own = titles.get(doc)
        if own is None:
            if doc not in {item.doc for item in SUPPLEMENTS} and DOC_ID.fullmatch(doc):
                result.dropped.append(doc)
                del documents[doc]
            continue
        current = documents[doc]
        if current in own and (current.startswith(f"[{doc}]") or not any(t.startswith(f"[{doc}]") for t in own)):
            continue
        chosen: dict[str, str] = {}
        for title in own:
            _prefer_title(chosen, doc, title)
        if chosen[doc] != current:
            result.retitled.append((doc, current, chosen[doc]))
            documents[doc] = chosen[doc]


def _move_files(home: Path, changes: Sequence[Change]) -> int:
    """Move each stored page to its corrected name. A file is taken only when it holds the page's own URL.

    Every page is read before any is written, and a file that another page is about to leave is overwritten
    last, so a chain such as `3.3.2` going out and `3.3.2-2` coming in loses nothing. An interrupted run leaves
    the catalog as it was, and the rerun finds each page at either name.
    """
    loaded: dict[Change, dict[str, object]] = {}
    for change in changes:
        old = page_file(home, change.old_doc, change.old_section)
        new = page_file(home, change.doc, change.section)
        stored = _read(old, change.url) or _read(new, change.url)
        if stored is not None:
            loaded[change] = {**stored, "doc": change.doc, "section": change.section}
    pending = dict(loaded)
    while pending:
        ready = [change for change in pending if not _held(pending, change)]
        for change in ready or list(pending):
            target = page_file(home, change.doc, change.section)
            target.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(target, (json.dumps(pending.pop(change)) + "\n").encode())
    targets = {page_file(home, change.doc, change.section) for change in loaded}
    for change in loaded:
        old = page_file(home, change.old_doc, change.old_section)
        if old not in targets and old.is_file():
            old.unlink()
    return len(loaded)


def _held(pending: dict[Change, dict[str, object]], change: Change) -> bool:
    """True when another page still waiting to be written was read from the file this change would overwrite."""
    return any(
        other is not change and (other.old_doc, other.old_section) == (change.doc, change.section)
        for other in pending
    )


def _read(path: Path, url: str) -> dict[str, object] | None:
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(stored, dict) and stored.get("url") == url and isinstance(stored.get("blocks"), list):
        return stored
    return None
