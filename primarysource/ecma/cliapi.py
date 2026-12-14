"""What `ecma_cli_types`, `ecma_cli_type` and `ecma_cli_xml` (and `primarysource ecma cli ...`) print: ECMA-335's
XML library description (`clilib`) as paged text with the fixed footer."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from primarysource import budget, cursor
from primarysource.ecma import clilib
from primarysource.errors import LibError
from primarysource.model import span_hash
from primarysource.render import render

SOURCE = "Ecma International, ECMA-335 6th edition, Partition IV library description (CLILibraryTypes.xml)"
LANGUAGES = {"c#": "C#", "csharp": "C#", "ilasm": "ILAsm", "il": "ILAsm"}


def types(query: str = "", library: str = "", limit: int = 50, start: int = 0, home: Path | None = None) -> str:
    """One line per matching type or member."""
    lib = clilib.load(home)
    if library and library.casefold() not in {name.casefold() for name in lib.libraries()}:
        raise LibError(f"no library {library!r}", f"one of: {', '.join(lib.libraries())}")
    rows = [
        f"{t.full_name}.{m.name}  [{m.kind}, {t.library}]" if m else f"{t.full_name}  [{t.library}]"
        for t, m in lib.search(query, library)
    ]
    rows = list(dict.fromkeys(rows))  # overloads give one line
    if not rows:
        return render("no matches", {})
    shown, nxt = cursor.window(rows, start, limit)
    return render("\n".join(shown), {"next": nxt})


def _member_block(member: clilib.CliMember, language: str) -> str:
    lines = [member.signature(language)]
    lines.extend(
        f"  {label}: {value}" for label, value in (("summary", member.summary), ("returns", member.returns)) if value
    )
    lines.extend(f"  parameter {name}: {doc}" for name, doc in member.parameter_docs if doc)
    lines.extend(f"  throws {name}: {doc}" for name, doc in member.exceptions)
    if member.remarks:
        lines.append(f"  remarks: {member.remarks}")
    return "\n".join(lines)


def _page(units: Sequence[str], start: int, max_tokens: int, cite: str) -> str:
    if start < 0 or (units and start >= len(units)):
        raise LibError(f"start is a 0-based offset below {len(units)}, not {start}", "")
    chosen = budget.page(units, start=start + 1, max_tokens=max_tokens)
    body = "\n".join(chosen.units)
    nxt = "" if chosen.next_start is None else f"start={chosen.next_start - 1}"
    return render(body, {"cite": cite, "span": span_hash(body), "next": nxt})


def show(
    name: str,
    member: str = "",
    language: str = "C#",
    start: int = 0,
    max_tokens: int = 2000,
    home: Path | None = None,
) -> str:
    """A type and its member signatures, or every overload of one member with its documentation."""
    wanted = LANGUAGES.get(language.casefold())
    if wanted is None:
        raise LibError(f"no signatures in {language!r}", "language is C# or ILAsm")
    lib = clilib.load(home)
    if member:
        found = lib.type(name)
    else:
        found, member = lib.resolve(name)
    if member:
        overloads = [m for m in found.members if m.name.casefold() == member.casefold()]
        if not overloads:
            names = ", ".join(dict.fromkeys(m.name for m in found.members))
            raise LibError(f"{found.full_name} has no member {member!r}", f"members: {names}")
        units = [_member_block(m, wanted) for m in overloads]
        return _page(units, start, max_tokens, f"{SOURCE}, {found.full_name}.{overloads[0].name}")
    head = [found.signature(wanted), f"library: {found.library}  assembly: {found.assembly}"]
    if found.base:
        head.append(f"base: {found.base}")
    if found.interfaces:
        head.append(f"interfaces: {', '.join(found.interfaces)}")
    units = ["\n".join(head)]
    if found.summary:
        units.append(f"summary: {found.summary}")
    if found.remarks:
        units.append(f"remarks: {found.remarks}")
    if found.members:
        units.append(f"members ({len(found.members)}):")
        units.extend(f"  {m.signature(wanted)}" for m in found.members)
    return _page(units, start, max_tokens, f"{SOURCE}, {found.full_name}")


def xml(name: str, start: int = 0, max_tokens: int = 2000, home: Path | None = None) -> str:
    """The type's element as XML, paged by lines."""
    data = clilib.xml_data(home)
    found = clilib.load(home).type(name)
    lines = clilib.xml_of(data, found.full_name).split("\n")
    return _page(lines, start, max_tokens, f"{SOURCE}, {found.full_name}")
