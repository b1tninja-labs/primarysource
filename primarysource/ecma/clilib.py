"""The machine-readable companion of ECMA-335 Partition IV: `CLILibraryTypes.xml`, the CLI libraries' types.

Ecma publishes it as a zip beside the PDF. `parse(data)` reads the XML (stdlib `xml.etree`; the DTD it names is never
fetched) into `CliType` and `CliMember` records, and `load(home)` does the same for the imported copy, checking the
zip against the digest recorded at import and reading the one member from memory, never unpacking to disk. The
records are what the `ecma_cli_*` tools and `primarysource ecma cli` print; a program can use them directly::

    from primarysource.ecma import clilib
    library = clilib.load()
    library.type("System.String").members[0].signature("C#")

`xml_of(data, full_name)` returns a type's element as XML text, for anything the records leave out.
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET  # noqa: S405 - input is the pinned, digest-checked file; no external DTD is read
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from primarysource.errors import LibError

MEMBER = "CLILibraryTypes.xml"
MAX_XML = 32 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class CliMember:
    name: str
    kind: str
    signatures: dict[str, str]
    parameters: tuple[tuple[str, str], ...]
    returns_type: str
    summary: str
    remarks: str
    returns: str
    parameter_docs: tuple[tuple[str, str], ...]
    exceptions: tuple[tuple[str, str], ...]
    excluded: bool

    def signature(self, language: str = "C#") -> str:
        return self.signatures.get(language) or next(iter(self.signatures.values()), self.name)


@dataclass(frozen=True, slots=True)
class CliType:
    name: str
    full_name: str
    library: str
    assembly: str
    signatures: dict[str, str]
    base: str
    interfaces: tuple[str, ...]
    summary: str
    remarks: str
    members: tuple[CliMember, ...]

    def signature(self, language: str = "C#") -> str:
        return self.signatures.get(language) or next(iter(self.signatures.values()), self.full_name)


@dataclass(frozen=True, slots=True)
class CliLibrary:
    types: tuple[CliType, ...]

    def libraries(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(t.library for t in self.types))

    def type(self, name: str) -> CliType:
        """The type `name` means: its full name (`System.String`, generic suffix optional), or its bare name."""
        want = _plain(name)
        for key in (lambda t: t.full_name == name, lambda t: _plain(t.full_name) == want):
            found = [t for t in self.types if key(t)]
            if found:
                return found[0]
        bare = [t for t in self.types if _plain(t.name) == want]
        if len(bare) == 1:
            return bare[0]
        if bare:
            raise LibError(f"{name!r} names {len(bare)} types", "use one of: " + ", ".join(t.full_name for t in bare))
        close = [t.full_name for t in self.types if want in _plain(t.full_name)][:5]
        raise LibError(
            f"no CLI type {name!r}", f"did you mean: {', '.join(close)}" if close else "ecma_cli_types lists"
        )

    def resolve(self, name: str) -> tuple[CliType, str]:
        """(type, member name) for what `name` means: a type as `type` reads it, with no member, or the
        `Type.Member` form `search` lists, or a bare type name followed by a member."""
        try:
            return self.type(name), ""
        except LibError as error:
            want = name.strip().casefold()
            for t in self.types:
                for m in t.members:
                    if f"{t.full_name}.{m.name}".casefold() == want:
                        return t, m.name
            # split at each dot from the right; `.ctor` keeps its own dot
            for at in range(len(want) - 1, 0, -1):
                if want[at] != "." or want[at - 1] == ".":
                    continue
                try:
                    found = self.type(name.strip()[:at])
                except LibError:
                    continue
                tail = want[at + 1 :]
                for m in found.members:
                    if m.name.casefold() == tail:
                        return found, m.name
            raise error

    def search(self, query: str = "", library: str = "") -> Iterator[tuple[CliType, CliMember | None]]:
        """Types, then members, whose name contains every word of `query` (case ignored); no words lists the
        types. `library` keeps one library (`BCL`, `Reflection`, ...)."""
        words = query.casefold().split()
        pool = [t for t in self.types if not library or t.library.casefold() == library.casefold()]
        for t in pool:
            if all(w in t.full_name.casefold() for w in words):
                yield t, None
        if words:
            for t in pool:
                for m in t.members:
                    if all(w in f"{t.full_name}.{m.name}".casefold() for w in words):
                        yield t, m


def _plain(name: str) -> str:
    """Casefolded, without a generic suffix: `System.Func<-T, +TResult>` and `System.Func` + `<...>` compare."""
    return re.sub(r"<.*>$|`\d+$", "", name.strip()).casefold()


def _cref(value: str) -> str:
    """`T:System.String` -> `System.String`."""
    return value.split(":", 1)[1] if value[1:2] == ":" else value


def text(element: ET.Element | None) -> str:
    """The prose of a documentation element: paragraphs and blocks on their own lines, `<see>` and `<paramref>`
    as the name they point to, code kept line by line."""
    if element is None:
        return ""
    out: list[str] = []

    def walk(node: ET.Element) -> None:
        tag = node.tag
        if tag in ("para", "block", "item", "code", "list", "listheader"):
            out.append("\n")
        if tag == "block" and node.get("type"):
            out.append(f"[{node.get('type')}] ")
        if tag == "see":
            out.append(_cref(node.get("cref", "")) or node.get("langword", ""))
        elif tag == "paramref":
            out.append(node.get("name", ""))
        elif tag in ("subscript", "superscript"):
            out.append(("_" if tag == "subscript" else "^") + node.get("term", ""))
        if node.text:
            out.append(node.text if tag == "code" else re.sub(r"\s+", " ", node.text))
        for child in node:
            walk(child)
            if child.tail:
                out.append(child.tail if tag == "code" else re.sub(r"\s+", " ", child.tail))
        if tag in ("term",):
            out.append(": ")

    walk(element)
    joined = re.sub(r"(\[\w+\])\s*\n\s*", r"\1 ", "".join(out))  # a block's label stays with its first paragraph
    lines = [line.rstrip() for line in joined.split("\n")]
    return "\n".join(line.strip() if not line.startswith("    ") else line for line in lines if line.strip())


def _signatures(node: ET.Element, tag: str) -> dict[str, str]:
    return {s.get("Language", ""): s.get("Value", "") for s in node.findall(tag)}


def _member(node: ET.Element) -> CliMember:
    docs = node.find("Docs")
    docs = docs if docs is not None else ET.Element("Docs")
    return CliMember(
        name=node.get("MemberName", ""),
        kind=(node.findtext("MemberType") or "").strip(),
        signatures=_signatures(node, "MemberSignature"),
        parameters=tuple((p.get("Name", ""), p.get("Type", "")) for p in node.findall("Parameters/Parameter")),
        returns_type=(node.findtext("ReturnValue/ReturnType") or "").strip(),
        summary=text(docs.find("summary")),
        remarks=text(docs.find("remarks")),
        returns=text(docs.find("returns")),
        parameter_docs=tuple((p.get("name", ""), text(p)) for p in docs.findall("param")),
        exceptions=tuple((_cref(e.get("cref", "")), text(e)) for e in docs.findall("exception")),
        excluded=(node.findtext("Excluded") or "0").strip() == "1",
    )


def _type(node: ET.Element, library: str) -> CliType:
    docs = node.find("Docs")
    docs = docs if docs is not None else ET.Element("Docs")
    return CliType(
        name=node.get("Name", ""),
        full_name=node.get("FullName", ""),
        library=library,
        assembly=(node.findtext("AssemblyInfo/AssemblyName") or "").strip(),
        signatures=_signatures(node, "TypeSignature"),
        base=(node.findtext("Base/BaseTypeName") or "").strip(),
        interfaces=tuple((i.findtext("InterfaceName") or "").strip() for i in node.findall("Interfaces/Interface")),
        summary=text(docs.find("summary")),
        remarks=text(docs.find("remarks")),
        members=tuple(_member(m) for m in node.findall("Members/Member")),
    )


def _root(data: bytes) -> ET.Element:
    if len(data) > MAX_XML:
        raise LibError(f"the XML is over {MAX_XML} bytes", "this is not the expected file")
    try:
        root = ET.fromstring(data)  # noqa: S314 - see the import above
    except ET.ParseError as exc:
        raise LibError(f"the CLI library XML does not parse: {exc}", "", "primarysource ecma import 335") from exc
    if root.tag != "Libraries":
        raise LibError("not a CLILibraryTypes document", "its root element is <Libraries>")
    return root


def parse(data: bytes) -> CliLibrary:
    types = [
        _type(t, group.get("Library", "")) for group in _root(data).findall("Types") for t in group.findall("Type")
    ]
    return CliLibrary(tuple(types))


def read_member(archive: bytes) -> bytes:
    """`CLILibraryTypes.xml` out of the zip Ecma publishes, in memory, bounded."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            info = zipped.getinfo(MEMBER)
            if info.file_size > MAX_XML:
                raise LibError(f"{MEMBER} is over {MAX_XML} bytes", "this is not the expected file")
            return zipped.read(info)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise LibError(f"not Ecma's XML zip: {exc}", f"it holds {MEMBER}") from exc


def xml_of(data: bytes, full_name: str) -> str:
    """The `<Type>` element of `full_name` as XML text."""
    for group in _root(data).findall("Types"):
        for node in group.findall("Type"):
            if node.get("FullName") == full_name:
                return ET.tostring(node, encoding="unicode").strip()
    raise LibError(f"no CLI type {full_name!r}", "ecma_cli_types lists them")


def xml_data(home: Path | None = None) -> bytes:
    """The imported XML, after checking the stored zip against its recorded digest."""
    from primarysource.c2sp._fetch import sha256
    from primarysource.ecma.importer import read_record
    from primarysource.ecma.library import default_home

    home = home or default_home()
    for key, entry in sorted(read_record(home)["editions"].items()):
        pin = entry.get("companions", {}).get("cli-xml")
        if key.startswith("335-") and pin:
            path = home / f"{key}.cli-xml.zip"
            try:
                archive = path.read_bytes()
            except OSError as exc:
                raise LibError(f"cannot read {path.name}: {exc}", "", "primarysource ecma import 335") from exc
            if sha256(archive) != pin:
                raise LibError(f"{path.name} does not match its recorded sha256", "", "primarysource ecma import 335")
            return read_member(archive)
    raise LibError(
        "the ECMA-335 XML library description is not imported",
        "it comes with the PDF",
        "primarysource ecma import 335",
    )


@lru_cache(maxsize=2)
def _parsed(data: bytes) -> CliLibrary:
    return parse(data)


def load(home: Path | None = None) -> CliLibrary:
    """The imported library description, parsed (kept for the life of the process)."""
    return _parsed(xml_data(home))
