"""Where the imported files live and how they are read back.

`$PRIMARYSOURCE_HOME/ethertypes/` holds each file exactly as served (`eth.txt`, `ieee-802-numbers.txt`) and
`manifest.json`, which records per source its URL, sha256, size, when it was fetched, the server's validators and
whether the digest was the pinned one, and (for the gated IEEE file) the owner's recorded terms acknowledgement.
Reading parses once per (path, mtime, size) and refuses a file whose sha256 no longer matches the manifest.

Placement: the files stay in the collection home, never in the repository; IEEE's terms were not read, so a built
image must not carry `eth.txt`.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from primarysource.errors import LibError
from primarysource.ethertypes.parse import Limits, Table
from primarysource.ethertypes.sources import SOURCES
from primarysource.home import collection_home

MANIFEST = "manifest.json"
IMPORT = "primarysource ethertypes import"


def home() -> Path:
    return collection_home("ethertypes")


def read_manifest(base: Path) -> dict[str, Any]:
    """The whole manifest (`{"schema": 1, "sources": {...}, "terms_acknowledgement": {...}}`), or {} if none."""
    path = base / MANIFEST
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise LibError(f"{path} is not a readable manifest", "", f"delete {path}, then {IMPORT} --force") from exc
    if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
        raise LibError(f"{path} is not a readable manifest", "", f"delete {path}, then {IMPORT} --force")
    return dict(data)


@dataclass(frozen=True, slots=True)
class Loaded:
    source: str
    table: Table
    manifest: dict[str, Any]
    sha256: str
    path: Path

    @property
    def retrieved(self) -> str:
        """The date the file was fetched (YYYY-MM-DD), or 'unknown'."""
        return str(self.manifest.get("fetched", "unknown"))[:10] or "unknown"


@lru_cache(maxsize=4)
def _load(source: str, path: str, mtime_ns: int, size: int) -> tuple[Table, str]:
    data = Path(path).read_bytes()
    return SOURCES[source].parse(data, Limits()), hashlib.sha256(data).hexdigest()


def load(source: str, base: Path | None = None) -> Loaded:
    """One imported source, or a `LibError` that names the import command."""
    if source not in SOURCES:
        raise LibError(f"unknown source {source!r}", "one of " + ", ".join(SOURCES))
    root = base or home()
    spec = SOURCES[source]
    path = root / spec.filename
    if not path.is_file():
        raise LibError(f"{spec.filename} is not imported (looked in {root})", "", f"{IMPORT} --source {source}")
    stat = path.stat()
    table, digest = _load(source, str(path), stat.st_mtime_ns, stat.st_size)
    manifest = dict(read_manifest(root).get("sources", {}).get(source, {}))
    recorded = manifest.get("sha256")
    if recorded and recorded != digest:
        raise LibError(
            f"{path} has sha256 {digest}, but the manifest recorded {recorded}: the file changed after import",
            "",
            f"{IMPORT} --source {source} --force",
        )
    if not table.records:
        raise LibError(f"{path} holds no records", "", f"{IMPORT} --source {source} --force")
    return Loaded(source, table, manifest, digest, path)


def available(base: Path | None = None) -> list[Loaded]:
    """Every imported source, in `SOURCES` order. An empty list means nothing is imported."""
    root = base or home()
    return [load(key, root) for key, spec in SOURCES.items() if (root / spec.filename).is_file()]
