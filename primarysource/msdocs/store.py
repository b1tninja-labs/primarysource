"""The collection's files in its home (`$PRIMARYSOURCE_MSDOCS_HOME`, else `$PRIMARYSOURCE_HOME/msdocs`).

<home>/raw/<doc>.md | .docx    each document as fetched (the source of every re-extraction; never in a repository)
<home>/extracted/<doc>.json    one document's sections, which is what serving reads
<home>/install.json            per document: address, dates, sha256 as first fetched, size, sections, warnings
<home>/index.sqlite            the full-text index, rebuilt atomically after an import
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from primarysource import index
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write
from primarysource.model import Document, Section, Unit
from primarysource.msdocs.extract import Topic

INSTALL_RECORD = "install.json"
INDEX_FILE = "index.sqlite"
EXTRACTED = "extracted"
RAW = "raw"
REBUILD = "primarysource msdocs index"


def read_record(home: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((home / INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"documents": {}}
    if isinstance(loaded, dict) and isinstance(loaded.get("documents"), dict):
        return loaded
    return {"documents": {}}


def write_record(home: Path, record: dict[str, Any]) -> None:
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def record_documents(home: Path, changed: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Write `changed` into the record as it is on disk now, and return the record. A bulk fetch or reparse holds
    its own copy for minutes, and a first-use fetch (`autofetch`) may have recorded a page meanwhile: writing the
    whole stale copy back would drop that page, so only the documents this run touched are merged in."""
    record = read_record(home)
    record["documents"].update(changed)
    write_record(home, record)
    return record


def raw_path(home: Path, doc: str, kind: str) -> Path:
    return home / RAW / f"{doc}.{'docx' if kind == 'docx' else 'md'}"


def write_topics(home: Path, doc: str, topics: tuple[Topic, ...]) -> None:
    stored = {"topics": [{"id": t.id, "title": t.title, "depth": t.depth, "blocks": list(t.blocks)} for t in topics]}
    atomic_write(home / EXTRACTED / f"{doc}.json", (json.dumps(stored, ensure_ascii=False) + "\n").encode("utf-8"))


def load_topics(home: Path, doc: str) -> tuple[Topic, ...]:
    try:
        raw = json.loads((home / EXTRACTED / f"{doc}.json").read_text(encoding="utf-8"))
        return tuple(
            Topic(str(t["id"]), str(t["title"]), int(t["depth"]), tuple(str(b) for b in t["blocks"]))
            for t in raw["topics"]
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise LibError(
            f"the extraction of msdocs:{doc} is unreadable: {exc}", "", "re-extract it: primarysource msdocs reparse"
        ) from exc


def documents(home: Path) -> Iterator[Document]:
    for doc, entry in sorted(read_record(home)["documents"].items()):
        sections = tuple(Section(t.id, t.title, t.blocks, t.depth) for t in load_topics(home, doc))
        yield Document(doc, f"{entry['title']} [{entry['status']}]", Unit.BLOCK, sections)


def rebuild_index(home: Path) -> int:
    return index.rebuild(home / INDEX_FILE, documents(home), rebuild_command=REBUILD)
