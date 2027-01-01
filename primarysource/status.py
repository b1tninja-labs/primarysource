"""`primarysource status`: which local indexes are current, without opening or changing any of them (PLAN.md §5.10).

An index is derived data stamped with `PRAGMA user_version`; when the core `index.SCHEMA_VERSION` moves, every index
built before it is refused by `index.open_read` until it is rebuilt, and without this report the only symptom is a
search that fails. This reads each registered collection's home folder, finds its index files, compares each file's
stamp with the version this code reads, and names the command that rebuilds what is stale or missing.

Read-only, offline, and it creates nothing: a file's version is read from the first 100 bytes of the file (the
SQLite header holds `user_version` at offset 60), not through a connection, because a connection to a WAL
database can create its `-shm` file. The one exception is the itu stamp in an edition index's `meta` table, read
through an `immutable` connection, which creates nothing. A
file with an unflushed `-wal` beside it whose header disagrees is reported as unreadable rather than guessed at.

Exit code: 0 when every index found is current, 1 when any is stale *and can be rebuilt*, 2 when a check could not
be made (a file that is not an index, an unknown collection, a pending journal). A collection with no index yet is
reported with its `action:` and does not change the exit code: nothing present is stale.

Two kinds of file are reported apart from the stale ones, because "run the rebuild command" is the wrong answer
for them and neither changes the exit code:

- `unrebuildable` (itu): the stale index belongs to an edition whose rebuild would fail, which the catalogue and
  the manifest on disk show without the network: the catalogue does not list it, lists it without details, or its
  PDF is not in the corpus. The report gives the reason and the command that fixes the cause (a catalogue sync or
  a fetch), not the index command.
- `orphan`: an index file the collection's own code never opens (a second `index.sqlite` beside the corpus in
  `bluetooth` and `gm`, which read `corpus/sections.sqlite`). It is reported as unused and safe to delete; status
  never deletes anything.

A collection behind the terms gate (`can`) whose variable is not set to a yes names the variable as a decision for
the owner, then the command, instead of printing the command alone.

Every collection in `registry.BUILTIN` is either in `INDEXED` (its home is scanned and a rebuild command is
recorded) or in `NO_INDEX` (with the reason); `tests/test_status.py` fails when a collection is in neither, so a
new collection cannot ship without its status probe.
"""

from __future__ import annotations

import importlib
import json
import os
import sqlite3
import struct
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource import index, registry, terms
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
    reindex: str = ""
    """What rebuilds an index file that is there but stale or unreadable, when `rebuild` (which also covers a home
    with no index) does more than that: `pkgdocs` reindexes its stored documents without fetching."""
    home: str = ""
    legacy: str | None = None
    per_file: Mapping[str, str] = field(default_factory=dict)
    note: str = ""
    orphans: Mapping[str, str] = field(default_factory=dict)
    """Home-relative `/` paths of index files the collection's code never opens, each with why."""
    terms: str = ""
    """`module:NAME` of the collection's `terms.Terms` when its rebuild is behind the terms gate."""
    serves_without_index: bool = False
    """Only search needs the index, so `mcp --collection auto` serves the collection without one."""


_PDFCORPUS_ORPHAN = (
    "unused: this collection reads corpus/sections.sqlite (primarysource.pdfcorpus) and never opens this file; "
    "it is safe to delete, and status does not delete it"
)


def _pkgdocs(name: str) -> Probe:
    return Probe(f"primarysource {name} import", reindex=f"primarysource {name} index")


INDEXED: dict[str, Probe] = {
    "iana": Probe("primarysource iana index", serves_without_index=True),
    "c2sp": Probe("primarysource c2sp index", serves_without_index=True),
    "nist": Probe("primarysource nist index", home="primarysource.nist.paths:data_dir", legacy="nistlib"),
    "usb": Probe("primarysource usb index", home="primarysource.usb.paths:data_dir", legacy="usblib"),
    "itu": Probe("primarysource itu index <edition>", home="primarysource.itu.corpus:home"),
    "posix": Probe("primarysource posix index"),
    "ieee802": Probe("primarysource ieee802 index", terms="primarysource.ieee.importer:TERMS"),
    "openspecs": Probe("primarysource openspecs index"),
    "msos": Probe("primarysource msos index"),
    "gitdocs": _pkgdocs("gitdocs"),
    "debpolicy": _pkgdocs("debpolicy"),
    "rpmdocs": _pkgdocs("rpmdocs"),
    "pms": _pkgdocs("pms"),
    "pep": _pkgdocs("pep"),
    "m17": _pkgdocs("m17"),
    "hackrf": _pkgdocs("hackrf"),
    "sigmf": _pkgdocs("sigmf"),
    "rtlsdr": _pkgdocs("rtlsdr"),
    "gnuradio": _pkgdocs("gnuradio"),
    "bladerf": _pkgdocs("bladerf"),
    "uhd": _pkgdocs("uhd"),
    "libiio": _pkgdocs("libiio"),
    "limesuiteng": _pkgdocs("limesuiteng"),
    "soapysdr": _pkgdocs("soapysdr"),
    "kconfig": _pkgdocs("kconfig"),
    "linuxhv": _pkgdocs("linuxhv"),
    "linuxdoc": _pkgdocs("linuxdoc"),
    "qemuspecs": Probe("primarysource qemuspecs fetch", reindex="primarysource qemuspecs index"),
    "multiboot": _pkgdocs("multiboot"),
    "mcpspec": _pkgdocs("mcpspec"),
    "ghidrahelp": _pkgdocs("ghidrahelp"),
    "linuxsrc": Probe("primarysource linuxsrc index", serves_without_index=False),
    "qemusrc": Probe("primarysource qemusrc index", serves_without_index=False),
    "edk2src": Probe("primarysource edk2src index", serves_without_index=False),
    "distdocs": _pkgdocs("distdocs"),
    "systemddocs": _pkgdocs("systemddocs"),
    "uapi": _pkgdocs("uapi"),
    "kerneldocs": _pkgdocs("kerneldocs"),
    "cdrom": _pkgdocs("cdrom"),
    "compfmt": _pkgdocs("compfmt"),
    "archfmt": _pkgdocs("archfmt"),
    "dtspec": _pkgdocs("dtspec"),
    "sysvabi": _pkgdocs("sysvabi"),
    "supplychain": _pkgdocs("supplychain"),
    "openssh": _pkgdocs("openssh"),
    "secureboot": _pkgdocs("secureboot"),
    "libyal": _pkgdocs("libyal"),
    "truststore": _pkgdocs("truststore"),
    "plan9": _pkgdocs("plan9"),
    "dotnet": _pkgdocs("dotnet"),
    "tianocore": _pkgdocs("tianocore"),
    "cfr": _pkgdocs("cfr"),
    "uefi": Probe("primarysource uefi index"),
    "man": _pkgdocs("man"),
    "info": _pkgdocs("info"),
    "iso": Probe("primarysource iso index"),
    "iec": Probe(
        "primarysource iec index",
        per_file={"webstore/catalog.sqlite": "python -m primarysource.iso.webstore --root {parent} index"},
    ),
    "gm": Probe("primarysource gm index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "bluetooth": Probe("primarysource bluetooth index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "can": Probe("primarysource can index", terms="primarysource.can:TERMS"),
    "t10": Probe("primarysource t10 index", terms="primarysource.t10:TERMS"),
    "c706": Probe("primarysource c706 index", terms="primarysource.c706:TERMS"),
    "t13": Probe("primarysource t13 index", terms="primarysource.t13:TERMS"),
    "nvme": Probe("primarysource nvme index", terms="primarysource.nvme:TERMS"),
    "ahci": Probe("primarysource ahci index", terms="primarysource.ahci:TERMS"),
    "dmtf": Probe("primarysource dmtf index", terms="primarysource.dmtf:TERMS"),
    "cimschema": Probe("primarysource cimschema index"),
    "sae": Probe("primarysource sae index"),
    "sdkheaders": Probe("primarysource sdkheaders index", terms="primarysource.sdkheaders:TERMS"),
    "cve": Probe("primarysource cve sync --full", home="primarysource.cve.config:home", legacy="cvelib"),
    "chm": Probe("primarysource chm index"),
    "fido": Probe("primarysource fido index"),
    "w3c": Probe("primarysource w3c index"),
    "msdocs": Probe(
        "primarysource msdocs index",
        note="a fixed catalogue fetched by id or `--family` (pe, arm, mi-api, mi-guide, hyperv-wmi, ...): "
        "`primarysource msdocs info` says which documents are stored",
    ),
    "tcg": Probe("primarysource tcg index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "card": Probe("primarysource card index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "hvspec": Probe("primarysource hvspec index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "nicdocs": Probe("primarysource nicdocs index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "e1000docs": Probe("primarysource e1000docs index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "amd": Probe("primarysource amd index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "intel": Probe("primarysource intel index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "smbios": Probe("primarysource smbios index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "arm": Probe(
        "primarysource arm index",
        per_file={"mrs/index.sqlite": "primarysource arm mrs index"},
        orphans={"index.sqlite": _PDFCORPUS_ORPHAN},
    ),
    "mips": Probe("primarysource mips index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "riscv": Probe("primarysource riscv index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "x86platform": Probe("primarysource x86platform index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "pmci": Probe("primarysource pmci index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "dmtfmgmt": Probe("primarysource dmtfmgmt index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "redfish": Probe(
        "primarysource redfish index",
        per_file={"schema/index.sqlite": "primarysource redfish schema index"},
        orphans={"index.sqlite": _PDFCORPUS_ORPHAN},
    ),
    "pcsc": Probe("primarysource pcsc index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "pkcs11": Probe("primarysource pkcs11 index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "globalplatform": Probe("primarysource globalplatform index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "openid": Probe("primarysource openid index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "saml": Probe("primarysource saml index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "mailbcp": Probe("primarysource mailbcp index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
    "virtio": Probe("primarysource virtio index"),
    "elf": Probe(
        "primarysource elf index",
        home="primarysource.elf.paths:probe_home",
        orphans={"index.sqlite": _PDFCORPUS_ORPHAN},
    ),
    "dwarf": Probe(
        "primarysource dwarf index",
        home="primarysource.dwarf.paths:probe_home",
        orphans={"index.sqlite": _PDFCORPUS_ORPHAN},
    ),
    "itur": Probe(
        "primarysource itur index",
        home="primarysource.itur.paths:probe_home",
        terms="primarysource.itur:TERMS",
        orphans={"index.sqlite": _PDFCORPUS_ORPHAN},
    ),
    "unicode": Probe(
        "primarysource unicode index",
        orphans={"index.sqlite": _PDFCORPUS_ORPHAN},
        terms="primarysource.unicode.terms:TERMS",
    ),
    "nicsrc": Probe("primarysource nicsrc index", orphans={"index.sqlite": _PDFCORPUS_ORPHAN}),
}

NO_INDEX: dict[str, str] = {
    "rfc": "keeps its own database (rfclib.db, its own schema); `primarysource rfc index status` reports it",
    "oid": "reads the imported itu, iso and iec documents directly; no index of its own",
    "cavp": "a JSON catalogue (index.json) with its own schema number, not the core index",
    "usbids": "reads the imported usb.ids file directly; no search index",
    "ethertypes": "reads the imported eth.txt and ieee-802-numbers.txt files directly; no search index",
    "pciids": "reads the imported pci.ids file directly; no search index",
    "draft": "reads its own stored drafts and tracked list; no core index",
    "bbf": "reads its imported data-model files directly; no search index",
    "ecma": "reads its extracted PDFs directly; no search index",
    "zim": "reads ZIM archives directly; no core index",
    "yubico": "converts the fetched pages on every read; no search index",
    "gnupg": "reads the fetched pages and extracted PDF sections directly; no search index",
}

_LEGACY = {"rfc": "rfclib", "zim": "zimlore"}


@dataclass(frozen=True, slots=True)
class IndexFile:
    """One index file. `state` is `current`, `stale` (another schema version), `unrebuildable` (stale, and the rebuild
    would fail: `group` names the cause and `action` is what fixes it), `orphan` (the collection never opens it) or
    `unreadable` (`detail` says why)."""

    path: Path
    relative: str
    state: str
    version: int | None
    expected: int
    mtime: datetime | None
    action: str = ""
    detail: str = ""
    group: str = ""


@dataclass(frozen=True, slots=True)
class CollectionStatus:
    """One collection. `state`: `ok` (every index current), `stale`, `unrebuildable` (only stale indexes whose rebuild
    would fail), `missing` (a home with no index file), `absent` (no home folder), `unreadable`, `no-index` (see
    `NO_INDEX`) or `no-probe` (an installed plugin). An orphan file does not change the state."""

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


def _itu_key(path: Path) -> str:
    """`X.690#2021-02` from `index/X.690-2021-02.sqlite3`, or "" when the name is not an edition's."""
    stem = path.name.removesuffix(".sqlite3")
    number, dash, edition = stem.rpartition("-")
    head, _, year = number.rpartition("-")
    if dash and head and year.isdigit() and len(year) == 4:
        return f"{head}#{year}-{edition}"
    return ""


def _itu_outdated(path: Path) -> str:
    """Why `itu.index` would refuse this edition index although the database format is current, else ""."""
    from primarysource.itu.index import META_KEY, SCHEMA

    try:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
        try:
            meta = json.loads(index.read_meta(conn).get(META_KEY) or "{}")
        finally:
            conn.close()
    except (sqlite3.Error, ValueError):
        meta = {}
    if isinstance(meta, dict) and meta.get("schema") == SCHEMA:
        return ""
    return "built by an older itulib or primarysource (its itu stamp is not the one this code reads)"


def _quoted(path: Path) -> str:
    text = str(path)
    return f'"{text}"' if " " in text else text


def _action_for(name: str, probe: Probe, relative: str, path: Path) -> str:
    for suffix, command in probe.per_file.items():
        if relative.replace(os.sep, "/").endswith(suffix):
            return command.format(parent=_quoted(path.parent))
    if name == "itu" and (key := _itu_key(path)):
        return f"primarysource itu index {key}"
    return probe.reindex or probe.rebuild


def _itu_blocker(key: str) -> tuple[str, str, str] | None:
    """(group, why, the command that removes the cause) when `primarysource itu index <key>` cannot work, found from
    the catalogue and the manifest on disk alone (no network, no PDF parsing), else None."""
    from primarysource.itu import admit, corpus, sources

    try:
        edition = sources.resolve(key)
    except KeyError:
        pass
    except (LibError, OSError, ValueError):
        return None  # a catalogue that cannot be read is its own error; the plain command will say so
    else:
        if corpus.has(edition):
            return None
        return (
            "its PDF is not in the corpus",
            f"{key} is registered but its PDF is not in the corpus now",
            f"primarysource itu fetch {key}",
        )
    reason, action = admit.explain_action(key)
    letter = key[:1]
    if "is not listed in the series" in reason:
        return ("not in the series catalogue", reason, f"primarysource itu catalog sync {letter}")
    if "details were not synced" in reason:
        return ("listed, details not synced", reason, action or f"primarysource itu catalog sync {letter} --details")
    return ("not admitted", reason, action)


def _gated(probe: Probe, home: Path, action: str) -> str:
    """`action`, led by the owner's decision when the collection's terms variable is not a yes."""
    if not probe.terms or not action:
        return action
    module_name, _, attr = probe.terms.partition(":")
    gate: terms.Terms = getattr(importlib.import_module(module_name), attr)
    try:
        if terms.accepted(gate):
            return action
        hint = terms.refusal(gate, home, "the rebuild").hint
    except LibError as exc:
        hint = exc.hint
    return f"a decision for the owner first, not a command to run blindly ({hint}). Then: {action}"


def _inspect(name: str, probe: Probe, home: Path, path: Path) -> IndexFile:
    relative = str(path.relative_to(home))
    version, why = _stamp(path)
    try:
        mtime = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    except OSError:
        mtime = None
    action = _gated(probe, home, _action_for(name, probe, relative, path))
    if version is None:
        return IndexFile(path, relative, "unreadable", None, index.SCHEMA_VERSION, mtime, action, why)
    orphan = probe.orphans.get(relative.replace(os.sep, "/"))
    if orphan is not None:
        return IndexFile(path, relative, "orphan", version, index.SCHEMA_VERSION, mtime, "", orphan)
    key = _itu_key(path) if name == "itu" else ""
    outdated = ""
    if version == index.SCHEMA_VERSION:
        outdated = _itu_outdated(path) if key else ""
        if not outdated:
            return IndexFile(path, relative, "current", version, index.SCHEMA_VERSION, mtime)
    if key and (blocked := _itu_blocker(key)):
        group, why_not, remedy = blocked
        detail = f"rebuilding it would fail: {why_not}"
        return IndexFile(path, relative, "unrebuildable", version, index.SCHEMA_VERSION, mtime, remedy, detail, group)
    return IndexFile(path, relative, "stale", version, index.SCHEMA_VERSION, mtime, action, outdated)


def _one(name: str) -> CollectionStatus:
    if name in NO_INDEX:
        home = _resolve_home(name, None)
        return CollectionStatus(name, home, home.is_dir(), "no-index", note=NO_INDEX[name])
    probe = INDEXED.get(name)
    if probe is None:
        return CollectionStatus(name, None, False, "no-probe", note="an installed collection with no status probe")
    home = _resolve_home(name, probe)
    if not home.is_dir():
        action = _gated(probe, home, probe.rebuild)
        return CollectionStatus(name, home, False, "absent", action=action, note=probe.note)
    files = tuple(_inspect(name, probe, home, path) for path in _walk(home))
    states = {f.state for f in files if f.state != "orphan"}
    if not states:
        state = "missing"
    elif "unreadable" in states:
        state = "unreadable"
    elif "stale" in states:
        state = "stale"
    elif "unrebuildable" in states:
        state = "unrebuildable"
    else:
        state = "ok"
    action = _gated(probe, home, probe.rebuild) if state == "missing" else ""
    return CollectionStatus(name, home, True, state, files, action, probe.note)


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
    """2 when a check could not be made, else 1 when any index is stale and can be rebuilt, else 0. Indexes that
    cannot be rebuilt (`unrebuildable`) and orphans are reported but do not count: a rebuild fixes neither."""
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
    lines = [f"  {f.state:<13} {f.relative}  ({schema}, this code reads {f.expected}; {_age(f.mtime, now)})"]
    if f.detail:
        lines.append(f"                {f.detail}")
    if f.action:
        lines.append(f"                action: {f.action}")
    return lines


def _rank(f: IndexFile) -> int:
    return {"current": 2, "orphan": 1}.get(f.state, 0)


def _unrebuildable_block(files: Sequence[IndexFile]) -> list[str]:
    """The files whose rebuild would fail, grouped by cause: one entry per cause with its remedy."""
    lines = [f"  cannot be rebuilt by the index command: {len(files)} index file(s), grouped by cause"]
    causes: dict[tuple[str, str], list[IndexFile]] = {}
    for f in files:
        causes.setdefault((f.group, f.action), []).append(f)
    for (group, action), members in sorted(causes.items(), key=lambda item: (-len(item[1]), item[0])):
        names = [f.path.name.removesuffix(".sqlite3") for f in members]
        lines.append(f"    {len(members)} x {group}: {', '.join(names[:4])}{', ...' if len(names) > 4 else ''}")
        lines.append(f"      remedy: {action}")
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
        stuck = [f for f in s.files if f.state == "unrebuildable"]
        ordered = sorted((f for f in s.files if f.state != "unrebuildable"), key=lambda f: (_rank(f), f.relative))
        for f in ordered[:_SHOWN]:
            lines.extend(_describe(f, stamp))
        if len(ordered) > _SHOWN:
            rest = ordered[_SHOWN:]
            kinds = ("stale", "unreadable", "orphan", "current")
            counts = ", ".join(f"{n} {k}" for k in kinds if (n := sum(f.state == k for f in rest)))
            lines.append(f"  ... and {len(rest)} more index files ({counts})")
        if stuck:
            lines.extend(_unrebuildable_block(stuck))
    stale = sum(f.state == "stale" for s in statuses for f in s.files)
    stuck_total = sum(f.state == "unrebuildable" for s in statuses for f in s.files)
    orphans = sum(f.state == "orphan" for s in statuses for f in s.files)
    bad = sum(s.state == "unreadable" for s in statuses)
    present = sum(len(s.files) for s in statuses)
    lines.append(
        f"{len(statuses)} collections, {present} index files; {stale} stale (rebuildable), "
        f"{stuck_total} unrebuildable, {orphans} orphan, {bad} unreadable. "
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
            "group": f.group,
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
