"""`primarysource status`: which local indexes are current, without opening or changing any of them (PLAN.md §5.10).

An index is derived data stamped with `PRAGMA user_version`; when the core `index.SCHEMA_VERSION` moves, every index
built before it is refused by `index.open_read` until it is rebuilt, and without this report the only symptom is a
search that fails. This reads each registered collection's home folder, finds its index files, compares each file's
stamp with the version this code reads, and names the command that rebuilds what is stale or missing.

Read-only, offline, and it creates nothing: a file's version is read from the first 100 bytes of the file (the
SQLite header holds `user_version` at offset 60), never through a connection, because a connection to a WAL
database can create its `-shm` file. A file with an unflushed `-wal` beside it whose header disagrees is reported
as unreadable rather than guessed at.

Exit code: 0 when every index found is current, 1 when any is stale, 2 when a check could not be made (a file that
is not an index, an unknown collection, a pending journal). A collection with no index yet is reported with its
`action:` and does not change the exit code: nothing present is stale.

Every collection in `registry.BUILTIN` is either in `INDEXED` (its home is scanned and a rebuild command is
recorded) or in `NO_INDEX` (with the reason); `tests/test_status.py` fails when a collection is in neither, so a
new collection cannot ship without its status probe.
"""

from __future__ import annotations

import importlib
import json
import os
import struct
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource import index, registry
from primarysource.errors import LibError
from primarysource.home import collection_home

__all__ = ["INDEXED", "NO_INDEX", "CollectionStatus", "IndexFile", "Probe", "check", "exit_code", "render", "to_json"]

SUFFIXES = (".sqlite", ".sqlite3")
MAX_DEPTH = 4
"""How many folders below a collection's home an index may sit (`pkgdocs`: home/<tree>/<edition>/index.sqlite)."""
SKIP_DIRS = frozenset(
    {"extracted", "pages", "text", "pdf", "pdfs", "raw", "mirror", "artifacts", "stubs", "models", "eval"}
)
"""Folders of imported documents that never hold an index; skipped so a large corpus is not walked."""
_MAGIC = b"SQLite format 3\x00"
_SHOWN = 6
"""Files listed per collection in the text report before the rest are counted (itu has one index per edition)."""


@dataclass(frozen=True, slots=True)
class Probe:
    """How to find and rebuild one collection's index.

    `rebuild` is the collection's own command (the `action:` of the `LibError` its open path raises). `home` is a
    `module:function` returning the home when the collection has a setting of its own (`NISTLIB_DATA`), else the
    home is `collection_home(name, legacy)`. `per_file` maps a path suffix to a command for a file the collection's
    main command does not rebuild; an empty command says no command exists for that file.
    """

    rebuild: str
    home: str = ""
    legacy: str | None = None
    per_file: Mapping[str, str] = field(default_factory=dict)
    note: str = ""


def _pkgdocs(name: str) -> Probe:
    return Probe(f"primarysource {name} import")


INDEXED: dict[str, Probe] = {
    "nist": Probe("primarysource nist index", home="primarysource.nist.paths:data_dir", legacy="nistlib"),
    "usb": Probe("primarysource usb index", home="primarysource.usb.paths:data_dir", legacy="usblib"),
    "itu": Probe("primarysource itu index <edition>", home="primarysource.itu.corpus:home"),
    "posix": Probe("primarysource posix index"),
    "ieee802": Probe("primarysource ieee802 index"),
    "openspecs": Probe("primarysource openspecs index"),
    "gitdocs": _pkgdocs("gitdocs"),
    "debpolicy": _pkgdocs("debpolicy"),
    "rpmdocs": _pkgdocs("rpmdocs"),
    "pms": _pkgdocs("pms"),
    "pep": _pkgdocs("pep"),
    "kconfig": _pkgdocs("kconfig"),
    "iso": Probe("primarysource iso index"),
    "iec": Probe(
        "",
        per_file={"webstore/catalog.sqlite": "python -m primarysource.iso.webstore index --root {parent}"},
        note="iec has no index command of its own: only the webstore catalogue is rebuilt from its stubs",
    ),
    "gm": Probe("primarysource gm index"),
    "bluetooth": Probe("primarysource bluetooth index"),
    "can": Probe("primarysource can index"),
    "sae": Probe("primarysource sae index"),
    "cve": Probe("primarysource cve sync --full", home="primarysource.cve.config:home", legacy="cvelib"),
    "chm": Probe("primarysource chm index"),
    "fido": Probe("primarysource fido index"),
    "w3c": Probe("primarysource w3c index"),
}

NO_INDEX: dict[str, str] = {
    "rfc": "keeps its own database (rfclib.db, its own schema); `primarysource rfc index status` reports it",
    "iana": "reads the imported registries directly; no search index",
    "cavp": "a JSON catalogue (index.json) with its own schema number, not the core index",
    "usbids": "reads the imported usb.ids file directly; no search index",
    "draft": "reads its own stored drafts and tracked list; no core index",
    "c2sp": "reads its imported markdown directly; no search index",
    "bbf": "reads its imported data-model files directly; no search index",
    "ecma": "reads its extracted PDFs directly; no search index",
    "zim": "reads ZIM archives directly; no core index",
}

_LEGACY = {"rfc": "rfclib", "zim": "zimlore"}


@dataclass(frozen=True, slots=True)
class IndexFile:
    """One index file. `state` is `current`, `stale` (another schema version) or `unreadable` (`detail` says why)."""

    path: Path
    relative: str
    state: str
    version: int | None
    expected: int
    mtime: datetime | None
    action: str = ""
    detail: str = ""


@dataclass(frozen=True, slots=True)
class CollectionStatus:
    """One collection. `state`: `ok` (every index current), `stale`, `missing` (a home with no index file),
    `absent` (no home folder), `unreadable`, `no-index` (see `NO_INDEX`) or `no-probe` (an installed plugin)."""

    name: str
    home: Path | None
    home_exists: bool
    state: str
    files: tuple[IndexFile, ...] = ()
    action: str = ""
    note: str = ""
    details: tuple[str, ...] = ()
    """Extra report lines a collection adds (openspecs: documents catalogued but never synced)."""
    data: Mapping[str, Any] = field(default_factory=dict)
    error: str = ""
    """Why a check could not run; it makes the exit code 2."""


def _resolve_home(name: str, probe: Probe | None) -> Path:
    if probe is not None and probe.home:
        module_name, _, function = probe.home.partition(":")
        try:
            return Path(getattr(importlib.import_module(module_name), function)())
        except (ImportError, AttributeError, OSError):
            pass  # an uninstalled extra: fall back to the default location of the same collection
    legacy = probe.legacy if probe is not None else _LEGACY.get(name)
    return collection_home(name, legacy).expanduser()


def _walk(home: Path) -> list[Path]:
    """Index-looking files below `home`, sorted, without following links and without creating anything."""
    found: list[Path] = []

    def visit(folder: Path, depth: int) -> None:
        try:
            with os.scandir(folder) as entries:
                listing = sorted(entries, key=lambda e: e.name)
        except OSError:
            return
        for entry in listing:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if depth < MAX_DEPTH and entry.name not in SKIP_DIRS:
                        visit(Path(entry.path), depth + 1)
                elif entry.name.endswith(SUFFIXES) and entry.is_file(follow_symlinks=False):
                    found.append(Path(entry.path))
            except OSError:
                continue

    visit(home, 1)
    return found


def _stamp(path: Path) -> tuple[int | None, str]:
    """(`user_version`, "") from the file header, or (None, why it cannot be read)."""
    try:
        with path.open("rb") as handle:
            header = handle.read(100)
    except OSError as exc:
        return None, f"cannot read the file ({exc.strerror or type(exc).__name__})"
    if len(header) < 100 or not header.startswith(_MAGIC):
        return None, "not a SQLite database"
    version = int(struct.unpack(">I", header[60:64])[0])
    journal = path.with_name(path.name + "-wal")
    try:
        pending = journal.stat().st_size > 0
    except OSError:
        pending = False
    if pending and version != index.SCHEMA_VERSION:
        return None, "a write-ahead journal is pending, so the header may lag; let the writer finish and run again"
    return version, ""


def _action_for(name: str, probe: Probe, relative: str, path: Path) -> str:
    for suffix, command in probe.per_file.items():
        if relative.replace(os.sep, "/").endswith(suffix):
            return command.format(parent=path.parent)
    if name == "itu":
        stem = path.name.removesuffix(".sqlite3")
        number, dash, edition = stem.rpartition("-")
        head, _, year = number.rpartition("-")
        if dash and head and year.isdigit() and len(year) == 4:
            return f"primarysource itu index {head}#{year}-{edition}"
    return probe.rebuild


def _inspect(name: str, probe: Probe, home: Path, path: Path) -> IndexFile:
    relative = str(path.relative_to(home))
    version, why = _stamp(path)
    try:
        mtime = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    except OSError:
        mtime = None
    action = _action_for(name, probe, relative, path)
    if version is None:
        return IndexFile(path, relative, "unreadable", None, index.SCHEMA_VERSION, mtime, action, why)
    state = "current" if version == index.SCHEMA_VERSION else "stale"
    return IndexFile(
        path, relative, state, version, index.SCHEMA_VERSION, mtime, "" if state == "current" else action
    )


def _one(name: str) -> CollectionStatus:
    if name in NO_INDEX:
        home = _resolve_home(name, None)
        return CollectionStatus(name, home, home.is_dir(), "no-index", note=NO_INDEX[name])
    probe = INDEXED.get(name)
    if probe is None:
        return CollectionStatus(name, None, False, "no-probe", note="an installed collection with no status probe")
    home = _resolve_home(name, probe)
    if not home.is_dir():
        return CollectionStatus(name, home, False, "absent", action=probe.rebuild, note=probe.note)
    files = tuple(_inspect(name, probe, home, path) for path in _walk(home))
    states = {f.state for f in files}
    if not files:
        state = "missing"
    elif "unreadable" in states:
        state = "unreadable"
    elif "stale" in states:
        state = "stale"
    else:
        state = "ok"
    return CollectionStatus(name, home, True, state, files, probe.rebuild if state == "missing" else "", probe.note)


def _openspecs(
    found: CollectionStatus,
    upstream: bool,
    transport: Callable[[str, int], bytes] | None,
    environ: Mapping[str, str] | None,
) -> CollectionStatus:
    """Add what the catalogue says against what was synced, and with `upstream` against Learn."""
    from primarysource.openspecs import audit, sync

    if found.home is None or not (found.home / sync.CATALOG).is_file():
        return found
    lines: list[str] = []
    data: dict[str, Any] = {}
    error = ""
    try:
        report = audit.unsynced(found.home)
    except LibError as exc:
        return replace(found, error=exc.message, action=exc.action)
    data["catalogued_documents"] = report.documents
    data["unsynced_documents"] = list(report.unsynced)
    data["families"] = [{"family": f.name, "catalogued": f.catalogued, "synced": f.synced} for f in report.families]
    lines.append(
        f"{len(report.unsynced)} of {report.documents} catalogued documents have no synced page "
        f"(catalogued but never downloaded, not missing from Learn)"
    )
    if report.unsynced:
        lines.append(f"  first {len(report.shown)}: {', '.join(report.shown)}")
        lines.append(f"  action: {audit.SYNC_ONE.format(doc=report.unsynced[0])}   (one document; add --only per id)")
    for fam in report.families:
        lines.append(f"  pages synced/catalogued  {fam.name}: {fam.synced}/{fam.catalogued}")
    state = found.state
    action = found.action
    if upstream:
        try:
            diff = audit.upstream(found.home, transport=transport, environ=environ)
        except LibError as exc:
            error = f"upstream check failed: {exc.message}" + (f" ({exc.hint})" if exc.hint else "")
        else:
            data["upstream"] = {
                "tables": list(diff.checked),
                "in_learn_not_in_catalogue": list(diff.in_learn_only),
                "in_catalogue_not_in_learn_tables": list(diff.in_catalogue_only),
            }
            lines.append(f"upstream: read {len(diff.checked)} tables of contents")
            lines.append(f"  in Learn but not in the catalogue: {', '.join(diff.in_learn_only) or 'none'}")
            lines.append(f"  in the catalogue but not in those tables: {len(diff.in_catalogue_only)}")
            if diff.in_learn_only:
                state, action = "stale", sync.FETCH
                lines.append(f"  action: {sync.FETCH}")
    return replace(found, state=state, action=action, details=tuple(lines), data=data, error=error)


def check(
    names: Sequence[str] = (),
    *,
    upstream: bool = False,
    transport: Callable[[str, int], bytes] | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[CollectionStatus]:
    """The status of `names`, or of every registered collection when none are named. `upstream` adds the opt-in
    network comparison for openspecs; `transport` replaces the network (tests)."""
    known = registry.available()
    if names:
        unknown = [n for n in names if n not in known]
        if unknown:
            raise LibError(
                f"no collection named {', '.join(unknown)} (registered: {', '.join(known)})",
                "primarysource collections",
            )
    out: list[CollectionStatus] = []
    for name in dict.fromkeys(names or known):
        found = _one(name)
        out.append(_openspecs(found, upstream, transport, environ) if name == "openspecs" else found)
    return out


def exit_code(statuses: Sequence[CollectionStatus]) -> int:
    """2 when a check could not be made, else 1 when any index is stale, else 0."""
    if any(s.state == "unreadable" or s.error for s in statuses):
        return 2
    return 1 if any(s.state == "stale" for s in statuses) else 0


# --- output ----------------------------------------------------------------------------------------------------


def _age(mtime: datetime | None, now: datetime) -> str:
    if mtime is None:
        return "age unknown"
    seconds = max(0, int((now - mtime).total_seconds()))
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            return f"{seconds // size}{unit} old"
    return f"{seconds}s old"


def _describe(f: IndexFile, now: datetime) -> list[str]:
    schema = "unreadable" if f.version is None else f"schema {f.version}"
    lines = [f"  {f.state:<10} {f.relative}  ({schema}, this code reads {f.expected}; {_age(f.mtime, now)})"]
    if f.detail:
        lines.append(f"             {f.detail}")
    if f.action:
        lines.append(f"             action: {f.action}")
    return lines


def render(statuses: Sequence[CollectionStatus], now: datetime | None = None) -> str:
    """The text report: one block per collection, then a summary line."""
    stamp = now or datetime.now(UTC)
    lines: list[str] = []
    for s in statuses:
        where = "no home known" if s.home is None else f"home {s.home}" + ("" if s.home_exists else " (absent)")
        lines.append(f"{s.name}: {s.state}  {where}")
        if s.note:
            lines.append(f"  note: {s.note}")
        if s.action:
            lines.append(f"  action: {s.action}")
        if s.error:
            lines.append(f"  error: {s.error}")
        lines.extend(f"  {d}" for d in s.details)
        # what needs attention comes first; a long list of current files is counted, not printed
        ordered = sorted(s.files, key=lambda f: (f.state == "current", f.relative))
        for f in ordered[:_SHOWN]:
            lines.extend(_describe(f, stamp))
        if len(ordered) > _SHOWN:
            rest = ordered[_SHOWN:]
            counts = ", ".join(f"{sum(f.state == k for f in rest)} {k}" for k in ("stale", "unreadable", "current"))
            lines.append(f"  ... and {len(rest)} more index files ({counts.replace('0 stale, ', '')})")
    stale = sum(s.state == "stale" for s in statuses)
    bad = sum(s.state == "unreadable" for s in statuses)
    present = sum(len(s.files) for s in statuses)
    lines.append(
        f"{len(statuses)} collections, {present} index files; {stale} stale, {bad} unreadable. "
        f"The core index reads schema {index.SCHEMA_VERSION}."
    )
    return "\n".join(lines)


def to_json(statuses: Sequence[CollectionStatus], now: datetime | None = None) -> str:
    stamp = now or datetime.now(UTC)

    def file_json(f: IndexFile) -> dict[str, Any]:
        return {
            "path": str(f.path),
            "state": f.state,
            "schema": f.version,
            "expected": f.expected,
            "mtime": f.mtime.isoformat() if f.mtime else None,
            "age_seconds": int((stamp - f.mtime).total_seconds()) if f.mtime else None,
            "action": f.action,
            "detail": f.detail,
        }

    payload = {
        "schema_expected": index.SCHEMA_VERSION,
        "exit": exit_code(statuses),
        "collections": [
            {
                "name": s.name,
                "state": s.state,
                "home": None if s.home is None else str(s.home),
                "home_exists": s.home_exists,
                "action": s.action,
                "note": s.note,
                "error": s.error,
                "details": dict(s.data),
                "indexes": [file_json(f) for f in s.files],
            }
            for s in statuses
        ],
    }
    return json.dumps(payload, indent=2)


def run(
    names: Sequence[str],
    as_json: bool,
    out: Callable[[str], object] = print,
    *,
    upstream: bool = False,
    transport: Callable[[str, int], bytes] | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    """The command: print the report and return the exit code."""
    statuses = check(names, upstream=upstream, transport=transport, environ=environ)
    out(to_json(statuses) if as_json else render(statuses))
    return exit_code(statuses)
