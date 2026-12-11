"""The collection's files in its home (`$PRIMARYSOURCE_CIMSCHEMA_HOME`, else `$PRIMARYSOURCE_HOME/cimschema`).

<home>/<version>/<Class>.xml   each class file as fetched
<home>/install.json            the active version, and per version each class's sha256, size and superclass
<home>/index.sqlite            the full-text index of the active version
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from primarysource import index
from primarysource.cimschema import render_class, xmlclass
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write, sha256
from primarysource.model import Document, Section, Unit

INSTALL_RECORD = "install.json"
INDEX_FILE = "index.sqlite"
REBUILD = "primarysource cimschema index"
OVERVIEW = "_class"


def read_record(home: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((home / INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"active": "", "versions": {}}
    if isinstance(loaded, dict) and isinstance(loaded.get("versions"), dict):
        return loaded
    return {"active": "", "versions": {}}


def write_record(home: Path, record: dict[str, Any]) -> None:
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def class_path(home: Path, version: str, name: str) -> Path:
    return home / version / f"{name}.xml"


def load(home: Path, version: str, name: str, digest: str) -> xmlclass.CimClass:
    """One stored class, its bytes checked against the recorded sha256."""
    remedy = f"fetch it again: primarysource cimschema fetch {name} --force"
    try:
        data = class_path(home, version, name).read_bytes()
    except OSError as exc:
        raise LibError(f"cannot read {name}.xml: {exc}", "", remedy) from exc
    if sha256(data) != digest:
        raise LibError(f"{name}.xml does not match its recorded sha256", "", remedy)
    return xmlclass.parse(data)


def documents(home: Path) -> Iterator[Document]:
    """One document per class: its overview, then the members it declares itself (an inherited member is indexed
    once, under the class that declares it)."""
    record = read_record(home)
    version = record["active"]
    for name, entry in sorted(record["versions"].get(version, {}).items()):
        found = load(home, version, name, entry["sha256"])
        sections = [Section(OVERVIEW, name, render_class.overview(found, ()))]
        sections += [
            Section(m.name, f"{name}.{m.name}", render_class.member(found, m, ""), 2)
            for m in found.members
            if not m.inherited
        ]
        yield Document(name, f"{name} (CIM Schema {version})", Unit.BLOCK, tuple(sections))


def rebuild_index(home: Path) -> int:
    return index.rebuild(home / INDEX_FILE, documents(home), rebuild_command=REBUILD)
