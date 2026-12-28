"""Import a folder of headers into the collection's home: `headers.sqlite` (each file's text and declarations) and
the core FTS5 index over the declarations.

Headers are read where the owner's SDK or WDK installed them and nothing is fetched. A version is one import of one
folder, labelled with the version number in its path (`...\\Include\\10.0.26100.0`); importing that label again
replaces it and leaves the others. Every entry point passes the terms gate first: the SDK's licence is the owner's to
read, and a copy of its headers never leaves their machine.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import zipfile
import zlib
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource import index, terms
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write, replace
from primarysource.home import collection_home
from primarysource.model import Document, Section, Unit
from primarysource.sdkheaders import structure
from primarysource.sdkheaders.parse import Declaration, parse, strip_comments

TERMS = terms.Terms("sdkheaders", "Microsoft", None)
DATABASE = "headers.sqlite"
INDEX_FILE = "index.sqlite"
INSTALL_RECORD = "install.json"
IMPORT_COMMAND = 'primarysource sdkheaders import "<SDK Include folder, e.g. ...\\Include\\10.0.26100.0>"'
REBUILD_COMMAND = "primarysource sdkheaders index"
SKIPPED_FOLDERS = ("cppwinrt", "winrt")
"""The C++/WinRT projections and the WinRT ABI headers: generated, very large, and not where constants live."""
MAX_ARCHIVE_MEMBERS = 20_000
MAX_ARCHIVE_BYTES = 2_000_000_000
MAX_FILE_BYTES = 20 * 1024 * 1024
UNIT_LINES = 40
XREF_LEVEL = 1
"""Recorded per import. A version without it was read before `members` and `uses` were filled."""

_VERSION = re.compile(r"\d+(?:\.\d+){2,3}")
_LABEL = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]*")

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS files(version TEXT, doc TEXT, path TEXT, sha256 TEXT, text TEXT, "
    "PRIMARY KEY(version, doc))",
    "CREATE TABLE IF NOT EXISTS decls(version TEXT, doc TEXT, section TEXT, ord INTEGER, name TEXT, kind TEXT, "
    "first INTEGER, last INTEGER, conditions TEXT, PRIMARY KEY(version, doc, section))",
    # every name a declaration answers to; `body` and `params` are set for what can be evaluated
    "CREATE TABLE IF NOT EXISTS names(version TEXT, name TEXT, doc TEXT, section TEXT, role TEXT, line INTEGER, "
    "body TEXT, params TEXT)",
    "CREATE INDEX IF NOT EXISTS names_name ON names(version, name)",
    "CREATE INDEX IF NOT EXISTS names_section ON names(version, doc, section)",
    # what a declaration lists inside itself: a structure's fields, a function's parameters, an interface's methods
    "CREATE TABLE IF NOT EXISTS members(version TEXT, name TEXT, doc TEXT, section TEXT, role TEXT, type TEXT)",
    "CREATE INDEX IF NOT EXISTS members_name ON members(version, name)",
    "CREATE INDEX IF NOT EXISTS members_section ON members(version, doc, section)",
    # which declarations mention a name in a type (or, for a macro, in its body): the cross-reference
    "CREATE TABLE IF NOT EXISTS uses(version TEXT, name TEXT, doc TEXT, section TEXT, role TEXT, "
    "PRIMARY KEY(version, name, doc, section, role)) WITHOUT ROWID",
)
_TABLES = ("files", "decls", "names", "members", "uses")


@dataclass(frozen=True, slots=True)
class ImportResult:
    version: str
    files: int
    declarations: int
    skipped: tuple[str, ...]


def default_home() -> Path:
    return collection_home("sdkheaders")


def read_record(home: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((home / INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"versions": {}}
    if isinstance(loaded, dict) and isinstance(loaded.get("versions"), dict):
        return loaded
    return {"versions": {}}


def version_key(version: str) -> tuple[tuple[int, ...], str]:
    return tuple(int(n) for n in re.findall(r"\d+", version)), version


def version_of(folder: Path) -> str:
    """The version number in the folder's own name or the nearest parent's, else empty."""
    for part in reversed(folder.resolve().parts):
        if _VERSION.fullmatch(part):
            return part
    return ""


def decode(data: bytes) -> str:
    """Headers are UTF-8, UTF-16 with a mark, or the Windows code page."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def header_files(folder: Path, only: Sequence[str] = (), everything: bool = False) -> list[tuple[str, Path]]:
    """(document id, path) for each header under `folder`. The id is the lower-cased file name, or the path below
    the folder when two folders hold the same name."""
    found = []
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() != ".h" or not path.is_file():
            continue
        relative = path.relative_to(folder)
        if not everything and any(p.lower() in SKIPPED_FOLDERS for p in relative.parts[:-1]):
            continue
        if only and not any(fnmatch.fnmatch(path.name.lower(), pattern.lower()) for pattern in only):
            continue
        found.append((relative.as_posix().lower(), path))
    names = [doc.rsplit("/", 1)[-1] for doc, _ in found]
    repeated = {name for name, count in Counter(names).items() if count > 1}
    return [(doc if name in repeated else name, path) for (doc, path), name in zip(found, names, strict=True)]


def section_ids(declarations: Sequence[Declaration]) -> list[str]:
    """Each declaration's name, with `~2`, `~3` for the later ones of a name a header declares more than once."""
    seen: dict[str, int] = {}
    ids = []
    for declaration in declarations:
        count = seen.get(declaration.name, 0) + 1
        seen[declaration.name] = count
        ids.append(declaration.name if count == 1 else f"{declaration.name}~{count}")
    return ids


def _name_rows(version: str, doc: str, section: str, d: Declaration) -> Iterator[tuple[object, ...]]:
    params = None if d.params is None else json.dumps(d.params)
    body = d.body if d.kind == "macro" else None
    yield (version, d.name, doc, section, "name", d.first, body, params)
    for alias in d.aliases:
        yield (version, alias, doc, section, "alias", d.first, None, None)
    base, steps = "0", 0
    for member in d.members:
        # an enumerator without a value counts on from the last one written
        if member.expression:
            base, steps = member.expression, 0
        expression = f"({base}) + {steps}"
        steps += 1
        yield (version, member.name, doc, section, "member", member.line, expression, None)


_IDENTIFIER = re.compile(r"\b[A-Za-z_]\w*")
_LITERAL = re.compile(r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")
_LITERAL_PREFIX = re.compile(r"\b(?:L|u8|u|U)(?=[\"'])")
_BASE_TYPES = frozenset({"void", "int", "char", "short", "long", "float", "double", "__int64", "unsigned", "signed"})
_NOT_A_TYPE_NAME = frozenset(
    {"struct", "union", "enum", "const", "volatile", "unsigned", "signed", "void", "int", "char", "short", "long"}
    | {"float", "double", "__int64", "__ptr64", "__ptr32", "extern", "static", "inline", "typedef", "virtual"}
    | {"class", "public", "return", "sizeof", "defined", "__inline", "__forceinline", "FORCEINLINE", "CONST"}
    | {"IN", "OUT", "OPTIONAL", "BEGIN_INTERFACE", "END_INTERFACE", "PURE", "THIS", "THIS_"}
    | {"WINAPI", "WINAPIV", "NTAPI", "APIENTRY", "CALLBACK", "STDAPI", "STDAPICALLTYPE", "STDMETHODCALLTYPE"}
    | {"WINBASEAPI", "WINUSERAPI", "NTSYSAPI", "EXTERN_C", "__stdcall", "__cdecl", "__fastcall", "__checkReturn"}
)
# SAL's two shapes (`_In_opt_`, `__deref_out`). A structure tag such as `_MY_NODE` is neither, and is a type name.
_ANNOTATED = re.compile(
    r"^(?:_[A-Z][a-z]\w*_|__(?:in|out|inout|deref|ecount|bcount|reserved|drv|nullterminated|success|field|format)\w*)$"
)
_SAL_CALL = re.compile(r"\b(?:_[A-Z][a-z]\w*_|__[a-z]\w*)\s*\((?:[^()]|\([^()]*\))*\)")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z]{2,})|_+")
HUNGARIAN = frozenset(
    {"p", "pp", "pb", "pc", "pv", "pw", "pwsz", "psz", "lp", "lpsz", "lpcsz", "cb", "cch", "cx", "cy", "dw", "rg"}
    | {"rgb", "rgdw", "sz", "wsz", "pfn", "fn", "h", "b", "f", "n", "w", "l", "u", "c", "i", "ul", "us", "ll", "ph"}
)
"""Leading lower-case notation (`pb`, `cb`, `dw`, `pwsz`): dropped from a word list when something follows it, so
`dwVersion` is found by `version`. The identifier itself stays in the text and is searched as written."""


def identifier_words(name: str) -> tuple[str, ...]:
    """The words of an identifier: `pbClientDataJSON` is client, data, json; `WEBAUTHN_CLIENT_DATA` is its parts."""
    pieces = [piece for piece in _CAMEL.split(name) if piece]
    if len(pieces) > 1 and pieces[0] in HUNGARIAN and name[len(pieces[0]) : len(pieces[0]) + 1].isupper():
        pieces = pieces[1:]
    return tuple(dict.fromkeys(piece.lower() for piece in pieces if len(piece) > 1))


def _type_names(text: str, exclude: frozenset[str]) -> Iterator[str]:
    text = _LITERAL.sub(" ", _LITERAL_PREFIX.sub("", text))
    for found in _IDENTIFIER.findall(_SAL_CALL.sub(" ", text)):
        if found not in _NOT_A_TYPE_NAME and found not in exclude and not _ANNOTATED.match(found):
            yield found


def _top_level(text: str) -> list[str]:
    """`text` split at the commas outside any bracket."""
    parts: list[str] = []
    depth = last = 0
    for at, char in enumerate(text):
        depth += 1 if char in "([{" else -1 if char in ")]}" else 0
        if char == "," and depth == 0:
            parts.append(text[last:at])
            last = at + 1
    parts.append(text[last:])
    return parts


def _closing(text: str, opening: int) -> int:
    depth = 0
    for at in range(opening, len(text)):
        depth += 1 if text[at] == "(" else -1 if text[at] == ")" else 0
        if depth == 0:
            return at
    return len(text)


def _parameter_types(text: str, exclude: frozenset[str]) -> Iterator[str]:
    """The type names of a parameter list's text: each parameter's last word is its own name, not a type."""
    for part in _top_level(text):
        if "(" in _SAL_CALL.sub(" ", part):
            yield from _declarator_types(part, exclude)
            continue
        words = list(_type_names(re.sub(r"\[[^\]]*\]", " ", part), frozenset()))
        if len(words) > 1:
            words.pop()
        yield from (w for w in words if w not in exclude)
        for bound in re.findall(r"\[([^\]]*)\]", part):
            yield from _type_names(bound, exclude)


def _declarator_types(text: str, exclude: frozenset[str]) -> Iterator[str]:
    """The type names of a function-pointer declarator, `VOID (WINAPI *name)(PVOID context)`: what it returns and
    what it takes. The pointer's own name and the parameter names are left out."""
    text = _SAL_CALL.sub(" ", text)
    first = text.find("(")
    if first < 0:
        yield from _type_names(text, exclude)
        return
    yield from _type_names(text[:first], exclude)
    end = _closing(text, first)
    second = text.find("(", end + 1)
    if second >= 0:
        yield from _parameter_types(text[second + 1 : _closing(text, second)], exclude)


def _plain_types(d: Declaration, lines: Sequence[str]) -> Iterator[str]:
    """What a plain `typedef` or a variable names: everything but the names it declares and an initializer."""
    code, _ = strip_comments(list(lines))
    text = " ".join(line for line in code if not line.lstrip().startswith("#")).split("=")[0]
    own = frozenset((d.name, *d.aliases))
    if "(" in _SAL_CALL.sub(" ", text):
        yield from _declarator_types(text, own)
    else:
        yield from _type_names(text, own)


def _before_body(lines: list[str]) -> list[str]:
    """An inline function's lines up to its body, closed as a prototype."""
    code, _ = strip_comments(lines)
    for at, line in enumerate(code):
        if "{" in line:
            return [*code[:at], line[: line.index("{")] + ";"]
    return lines


def _member_rows(
    version: str, doc: str, section: str, d: Declaration, lines: Sequence[str]
) -> Iterator[tuple[Any, ...]]:
    """(members rows, uses rows) of one declaration, as two kinds of tuple tagged by their length."""
    if d.kind == "macro":
        own = frozenset(d.params or ())
        for name in dict.fromkeys(_type_names(d.body, own | {d.name})):
            yield (version, name, doc, section, "macro")
        return
    if d.kind not in ("struct", "union", "interface", "function", "typedef", "variable"):
        return
    source = list(lines[d.first - 1 : d.last])
    if d.kind == "function":
        source = _before_body(source)
    try:
        described = structure.describe(d.kind, d.name, source)
    except (ValueError, IndexError, RecursionError):  # the reader of a shape must not stop an import
        return
    items = (
        *(("field", f) for f in described.fields),
        *(("param", f) for f in described.parameters),
        *(("method", f) for f in described.methods),
    )
    if d.kind == "variable" or (d.kind == "typedef" and not (described.parameters or described.returns)):
        for used in dict.fromkeys(_plain_types(d, source)):
            yield (version, used, doc, section, "type")
        return
    # a method arrives as `Name(type name, ...)`
    named = [(role, item, item.name.split("(", 1)[0].rsplit(".", 1)[-1]) for role, item in items]
    names = frozenset(name for _, _, name in named) | {d.name}
    for role, item, name in named:
        if name in _NOT_A_TYPE_NAME or item.type in _NOT_A_TYPE_NAME - _BASE_TYPES:
            continue
        yield (version, name, doc, section, role, item.type)
        types = (_declarator_types if "(" in item.type else _type_names)(item.type, names)
        taken: Iterator[str] = iter(())
        if role == "method" and "(" in item.name:
            taken = _parameter_types(item.name[item.name.index("(") + 1 : item.name.rindex(")")], names)
        for used in dict.fromkeys((*types, *taken, *(t for a in item.array for t in _type_names(a, names)))):
            yield (version, used, doc, section, role)
    for used in dict.fromkeys(_type_names(described.returns, names)):
        yield (version, used, doc, section, "return")


def _store_file(conn: sqlite3.Connection, version: str, doc: str, path: Path, data: bytes) -> int:
    text = decode(data)
    declarations = parse(text)
    ids = section_ids(declarations)
    conn.execute(
        "INSERT INTO files VALUES (?, ?, ?, ?, ?)",
        (version, doc, str(path), hashlib.sha256(data).hexdigest(), "\n".join(text.splitlines())),
    )
    conn.executemany(
        "INSERT INTO decls VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (version, doc, section, ord_, d.name, d.kind, d.first, d.last, "\n".join(d.conditions))
            for ord_, (section, d) in enumerate(zip(ids, declarations, strict=True))
        ],
    )
    source = text.splitlines()
    for section, d in zip(ids, declarations, strict=True):
        conn.executemany("INSERT INTO names VALUES (?, ?, ?, ?, ?, ?, ?, ?)", _name_rows(version, doc, section, d))
        rows = list(_member_rows(version, doc, section, d, source))
        conn.executemany("INSERT INTO members VALUES (?, ?, ?, ?, ?, ?)", [r for r in rows if len(r) == 6])
        conn.executemany("INSERT OR IGNORE INTO uses VALUES (?, ?, ?, ?, ?)", [r for r in rows if len(r) == 5])
    return len(declarations)


def units(lines: Sequence[str]) -> tuple[str, ...]:
    """A declaration's lines in blocks of at most `UNIT_LINES`, cut at a blank line where one is near."""
    blocks: list[str] = []
    start = 0
    while start < len(lines):
        end = min(start + UNIT_LINES, len(lines))
        if end < len(lines):
            blank = next((i for i in range(end - 1, start + UNIT_LINES // 2, -1) if not lines[i].strip()), None)
            if blank is not None:
                end = blank + 1
        blocks.append("\n".join(lines[start:end]).rstrip())
        start = end
    return tuple(b for b in blocks if b)


WORDS_MARK = "words:"


def _word_block(name: str, members: Sequence[str]) -> str:
    """The words of a declaration's own name and of what it lists, for the index only. `read` never shows this."""
    words: dict[str, None] = {}
    for identifier in (name, *members):
        for word in identifier_words(identifier):
            words[word] = None
    return f"{WORDS_MARK} " + " ".join(words) if words else ""


def _documents(conn: sqlite3.Connection) -> Iterator[Document]:
    """Each header as a document of its declarations. The title is the name and the words of the name; a last block
    of words (the name's, the fields', the parameters', the methods') lets `client data` find `pbClientDataJSON`."""
    for version, doc, text in conn.execute("SELECT version, doc, text FROM files ORDER BY version, doc").fetchall():
        lines = text.split("\n")
        listed: dict[str, list[str]] = {}
        try:
            for section, name in conn.execute(
                "SELECT section, name FROM members WHERE version = ? AND doc = ?", (version, doc)
            ):
                listed.setdefault(section, []).append(name)
        except sqlite3.OperationalError:  # an import from before members were recorded
            listed = {}
        sections = []
        for section, name, first, last in conn.execute(
            "SELECT section, name, first, last FROM decls WHERE version = ? AND doc = ? ORDER BY ord", (version, doc)
        ):
            blocks = units(lines[first - 1 : last])
            words = _word_block(name, listed.get(section, ()))
            title = " ".join([name, *identifier_words(name)]) if identifier_words(name) != (name.lower(),) else name
            sections.append(Section(section, title, (*blocks, *([words] if words else []))))
        yield Document(f"{doc}@{version}", doc, Unit.BLOCK, tuple(sections))


def rebuild_index(home: Path, environ: Mapping[str, str] | None = None) -> int:
    terms.require_accepted(TERMS, home, "the sdkheaders index", environ)
    database = home / DATABASE
    if not database.is_file():
        raise LibError("no headers are imported", action=IMPORT_COMMAND)
    with closing(sqlite3.connect(database)) as conn:
        conn.execute(f"PRAGMA user_version = {index.SCHEMA_VERSION}")
        return index.rebuild(home / INDEX_FILE, _documents(conn), rebuild_command=REBUILD_COMMAND)


@dataclass(frozen=True, slots=True)
class Entry:
    """One header to store: its document id, where it came from (shown in the record), its size and its bytes."""

    doc: str
    origin: str
    size: int
    read: Callable[[], bytes]


def folder_entries(files: Sequence[tuple[str, Path]]) -> list[Entry]:
    return [Entry(doc, str(path), path.stat().st_size, path.read_bytes) for doc, path in files]


def archive_entries(archive: Path, prefix: str = "", only: Sequence[str] = ()) -> list[Entry]:
    """The `.h` members of a zip (a NuGet package is one) under `prefix`, read from the archive and never
    unpacked to disk. The document id is the lower-cased file name, or the path below `prefix` when two members share
    a name. A member that would leave the archive's own tree (`..`, an absolute path) is refused."""
    with zipfile.ZipFile(archive) as bundle:
        members = []
        seen: set[str] = set()
        for info in bundle.infolist():
            name = info.filename
            under = not prefix or name.startswith(prefix.rstrip("/") + "/")
            if info.is_dir() or not name.lower().endswith(".h") or not under:
                continue
            if name.startswith("/") or ".." in name.split("/") or ":" in name:
                raise LibError(f"{archive.name} has a member named {name!r}", "refusing an archive with such a path")
            relative = name[len(prefix) :].lstrip("/").lower()
            if any(part in SKIPPED_FOLDERS for part in relative.split("/")[:-1]):
                continue
            if only and not any(fnmatch.fnmatch(relative.rsplit("/", 1)[-1], p.lower()) for p in only):
                continue
            members.append((relative, name, info.file_size))
            if len(members) > MAX_ARCHIVE_MEMBERS or sum(size for _, _, size in members) > MAX_ARCHIVE_BYTES:
                raise LibError(f"{archive.name} holds too many headers", "narrow it with --prefix or --only")
            if relative in seen:
                raise LibError(f"{archive.name} has {relative!r} twice", "refusing an archive with repeated names")
            seen.add(relative)
            # Python bounds what one read inflates for deflate only; a bzip2 or LZMA member can take gigabytes
            if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise LibError(f"{archive.name}: {name!r} is not stored or deflated", "refusing the archive")
    names = [relative.rsplit("/", 1)[-1] for relative, _, _ in members]
    repeated = {n for n, count in Counter(names).items() if count > 1}

    def loader(member: str) -> Callable[[], bytes]:
        def read() -> bytes:
            # bounded: the size the archive declares for a member is not to be trusted
            try:
                with zipfile.ZipFile(archive) as bundle, bundle.open(member) as stream:
                    data = stream.read(MAX_FILE_BYTES + 1)
            except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError) as exc:
                raise LibError(f"{archive.name}: {member!r} is damaged", "fetch it again") from exc
            if len(data) > MAX_FILE_BYTES:
                raise LibError(f"{archive.name}: {member!r} is over {MAX_FILE_BYTES} bytes", "refusing the archive")
            return data

        return read

    return [
        Entry(relative if name in repeated else name, f"{archive.name}!{member}", size, loader(member))
        for (relative, member, size), name in zip(members, names, strict=True)
    ]


def import_archive(
    home: Path,
    archive: Path,
    *,
    version: str,
    prefix: str = "",
    only: Sequence[str] = (),
    environ: Mapping[str, str] | None = None,
) -> ImportResult:
    """Read the headers of a zip or NuGet package as `version`, which must be named: an archive has no folder."""
    terms.require_accepted(TERMS, home, "the sdkheaders import", environ)
    if not archive.is_file():
        raise LibError(f"{archive} is not a file", "pass the .nupkg or .zip the fetch saved")
    try:
        entries = archive_entries(archive, prefix, only)
    except zipfile.BadZipFile as exc:
        raise LibError(f"{archive} is not a zip archive", "a NuGet package is a zip; fetch it again") from exc
    return import_entries(home, entries, version=version, origin=str(archive.resolve()), environ=environ)


def import_folder(
    home: Path,
    folder: Path,
    *,
    version: str = "",
    only: Sequence[str] = (),
    everything: bool = False,
    revision: str = "",
    environ: Mapping[str, str] | None = None,
) -> ImportResult:
    """Read every header under `folder` as `version` (by default the number in the folder's path). `revision` is
    the source's own revision (a git commit) and is recorded and shown with the version."""
    terms.require_accepted(TERMS, home, "the sdkheaders import", environ)
    if not folder.is_dir():
        raise LibError(f"{folder} is not a folder", "pass the SDK's or WDK's Include folder", IMPORT_COMMAND)
    version = version or version_of(folder)
    if not _LABEL.fullmatch(version):
        raise LibError(
            f"{folder} has no version number in its path" if not version else f"{version!r} is not a version label",
            "name it with --label, e.g. --label 10.0.26100.0",
        )
    files = header_files(folder, only, everything)
    if not files:
        raise LibError(f"no .h files under {folder}", "check the folder and any --only pattern")
    return import_entries(
        home, folder_entries(files), version=version, origin=str(folder.resolve()), revision=revision, environ=environ
    )


def import_entries(
    home: Path,
    entries: Sequence[Entry],
    *,
    version: str,
    origin: str,
    revision: str = "",
    environ: Mapping[str, str] | None = None,
) -> ImportResult:
    terms.require_accepted(TERMS, home, "the sdkheaders import", environ)
    if not _LABEL.fullmatch(version):
        raise LibError(f"{version!r} is not a version label", "name it with --label, e.g. --label 10.0.26100.0")
    if not entries:
        raise LibError("no .h files to import", "check the folder, the archive prefix and any --only pattern")
    home.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=home, prefix=f".{DATABASE}.", suffix=".part")
    os.close(handle)
    temporary = Path(name)
    skipped: list[str] = []
    stored = declared = 0
    manifest = hashlib.sha256()
    try:
        with closing(sqlite3.connect(temporary)) as conn:
            if (home / DATABASE).is_file():
                with closing(sqlite3.connect(home / DATABASE)) as old:
                    old.backup(conn)
            with conn:
                for statement in _SCHEMA:
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {index.SCHEMA_VERSION}")  # what `status` reads
                for table in _TABLES:
                    conn.execute(f"DELETE FROM {table} WHERE version = ?", (version,))  # noqa: S608 - fixed names
                for entry in entries:
                    if entry.size > MAX_FILE_BYTES:
                        skipped.append(f"{entry.doc}: over {MAX_FILE_BYTES} bytes")
                        continue
                    data = entry.read()
                    declared += _store_file(conn, version, entry.doc, Path(entry.origin), data)
                    manifest.update(f"{hashlib.sha256(data).hexdigest()}  {entry.doc}\n".encode())
                    stored += 1
        if not stored:
            raise LibError("every header is over the size limit", "nothing was changed")
        replace(temporary, home / DATABASE)
    finally:
        temporary.unlink(missing_ok=True)
    record = read_record(home)
    record["collection"] = "sdkheaders"
    record["versions"][version] = {
        "folder": origin,
        **({"revision": revision} if revision else {}),
        "files": stored,
        "declarations": declared,
        "manifest_sha256": manifest.hexdigest(),
        "xref": XREF_LEVEL,
        "imported": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    terms.record_acceptance(TERMS, record, [version], environ)
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    rebuild_index(home, environ)
    return ImportResult(version, stored, declared, tuple(skipped))
