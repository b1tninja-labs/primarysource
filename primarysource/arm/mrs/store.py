"""The stored archive and the index built from it.

<home>/mrs/<bundle_id>.tar.gz   the archive as fetched (it holds the BSD notice, `docs/notice.html`)
<home>/mrs/install.json         per bundle: version, sha256, size, url, when retrieved
<home>/mrs/index.sqlite         the full-text index: one document each for registers (`reg`), instruction
                                encodings and mnemonics (`insn`) and architecture features (`feat`)

The archive is read as a stream and never unpacked to disk: `Features.json`, `Registers.json` and `Instructions.json`
are decompressed one after another, parsed, turned into sections and dropped (the instructions alone are 118 MB of
JSON). The index keeps each section's text, so a read needs neither the archive nor the parse.
"""

from __future__ import annotations

import gc
import json
import tarfile
from collections.abc import Iterator, Mapping
from io import BytesIO
from pathlib import Path
from typing import Any

from primarysource import index
from primarysource.arm.mrs import render
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write, sha256_file
from primarysource.model import Document, Section, Unit

INSTALL_RECORD = "install.json"
INDEX_FILE = "index.sqlite"
WANTED = ("Instructions.json", "Registers.json", "Features.json")
REBUILD = "primarysource arm mrs index"
FETCH = "primarysource arm mrs fetch"
KINDS = {"reg": "register", "insn": "instruction", "feat": "feature"}
STATE_ORDER = {"AArch64": 0, "AArch32": 1, "ext": 2}
SET_ORDER = {"A64": 0, "A32": 1, "T32": 2}
"""A mnemonic lists its A64 encodings first: the instruction sets are in the data as A32, T32, A64."""


def read_record(home: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((home / INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"bundles": {}}
    if isinstance(loaded, dict) and isinstance(loaded.get("bundles"), dict):
        return loaded
    return {"bundles": {}}


def write_record(home: Path, record: dict[str, Any]) -> None:
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def archive_path(home: Path, bundle_id: str) -> Path:
    return home / f"{bundle_id}.tar.gz"


def member_names(data: bytes) -> list[str]:
    with tarfile.open(fileobj=BytesIO(data), mode="r:gz") as archive:
        return [m.name for m in archive]


def read_member(path: Path, name: str) -> Any:
    """The parsed JSON of one member, found by streaming through the archive."""
    try:
        with tarfile.open(path, mode="r:gz") as archive:
            for member in archive:
                if member.name == name:
                    stream = archive.extractfile(member)
                    if stream is None:
                        break
                    return json.load(stream)
    except (OSError, EOFError, tarfile.TarError, ValueError) as exc:
        raise LibError(f"cannot read {name} from {path}: {exc}", "", f"{FETCH} --force") from exc
    raise LibError(f"{path} holds no {name}", "the publisher may have changed the layout", f"{FETCH} --force")


def read_meta(path: Path) -> dict[str, str]:
    """What the data files say of themselves (`_meta`): the licence line, the architecture and the release."""
    meta = read_member(path, "Features.json").get("_meta", {})
    lic, version = meta.get("license") or {}, meta.get("version") or {}
    return {
        "license": f"{lic.get('copyright', '')} {lic.get('info', '')}".strip(),
        "architecture": str(version.get("architecture", "")),
        "release": str(version.get("ref", "")),
        "build": str(version.get("build", "")),
        "schema": str(version.get("schema", "")),
        "timestamp": str(version.get("timestamp", "")),
    }


# --- the sections --------------------------------------------------------------------------------------------------


def register_sections(registers: list[Mapping[str, Any]]) -> list[Section]:
    """One section per register, a name taking the state when two registers share it (`CNTFRQ` and
    `CNTFRQ.ext`): the AArch64 one is the plain name, then AArch32, then the memory-mapped one."""
    order = sorted(range(len(registers)), key=lambda i: (STATE_ORDER.get(str(registers[i].get("state")), 3), i))
    taken: set[str] = set()
    ids: dict[int, str] = {}
    for at in order:
        name = str(registers[at]["name"])
        suffix = str(registers[at].get("state") or registers[at].get("_type"))
        if name in taken:
            name = f"{name}.{suffix}"
        count = 2
        while name in taken:
            name = f"{registers[at]['name']}.{suffix}.{count}"
            count += 1
        taken.add(name)
        ids[at] = name
    return [
        Section(ids[i], ids[i], render.register_units(registers[i], ids[i]))
        for i in sorted(ids, key=lambda k: str(registers[k]["name"]).casefold())
    ]


def _walk(node: Mapping[str, Any], path: tuple[str, ...]) -> Iterator[tuple[tuple[str, ...], Mapping[str, Any]]]:
    kind = str(node.get("_type"))
    if kind in ("Instruction.Instruction", "Instruction.InstructionAlias"):
        yield path, node
    below = (*path, str(node.get("name"))) if kind != "Instruction.Instruction" else path
    for child in node.get("children") or []:
        if isinstance(child, Mapping):
            yield from _walk(child, below)


def instruction_sections(data: Mapping[str, Any]) -> list[Section]:
    """A section per mnemonic (every encoding and alias that assembles to it) and one per encoding."""
    rules = data.get("assembly_rules") or {}
    operations = data.get("operations") or {}
    encodings: list[tuple[str, str, tuple[str, ...], Mapping[str, Any]]] = []
    by_mnemonic: dict[str, list[str]] = {}
    for iset in data.get("instructions") or []:
        set_name = str(iset.get("name"))
        for path, node in _walk(iset, ()):
            if node.get("_type") != "Instruction.Instruction":
                continue
            encodings.append((set_name, str(node.get("name")), path, node))
    reserved: dict[str, str] = {}
    for set_name, name, _path, node in encodings:
        found = render.mnemonic(node.get("assembly"))
        entries = by_mnemonic.setdefault(found, []) if found else []
        if found:
            entries.append(f"{set_name} {name}: {render.syntax(node.get('assembly'), rules)}")
        for alias in node.get("children") or []:
            if isinstance(alias, Mapping) and alias.get("_type") == "Instruction.InstructionAlias":
                alias_mnemonic = render.mnemonic(alias.get("assembly"))
                if alias_mnemonic:
                    by_mnemonic.setdefault(alias_mnemonic, []).append(
                        f"{set_name} alias {alias.get('name')} of {name}: "
                        f"{render.syntax(alias.get('assembly'), rules)}"
                    )
    sections: list[Section] = []
    taken: set[str] = set()
    for found in sorted(by_mnemonic):
        taken.add(found)
        reserved[found] = found
        entries = sorted(by_mnemonic[found], key=lambda e: SET_ORDER.get(e.split(" ", 1)[0], len(SET_ORDER)))
        units = (f"{found} (mnemonic: {len(entries)} encodings and aliases)", *entries)
        if any("of SYS_CR_systeminstrs" in e or "of SYSL_RC_systeminstrs" in e for e in entries):
            units = (*units, f"each operation is its own entry, arm:reg/{found} <op> (data_search '{found} <op>')")
        sections.append(Section(found, found, units))
    for set_name, name, path, node in encodings:
        sec_id = name
        if sec_id in taken:
            sec_id = f"{name}.{set_name}"
        count = 2
        while sec_id in taken:
            sec_id = f"{name}.{set_name}.{count}"
            count += 1
        taken.add(sec_id)
        sections.append(
            Section(sec_id, sec_id, render.encoding_units(sec_id, node, set_name, path, rules, operations))
        )
    return sections


def feature_sections(features: Mapping[str, Any]) -> list[Section]:
    out = []
    for parameter in features.get("parameters") or []:
        name = str(parameter["name"])
        out.append(Section(name, name, render.feature_units(parameter)))
    return out


def documents(path: Path) -> Iterator[Document]:
    """The three documents, built one after another so only one member's parse is held at a time."""
    features = read_member(path, "Features.json")
    yield Document("feat", "Arm architecture features", Unit.BLOCK, tuple(feature_sections(features)))
    del features
    registers = read_member(path, "Registers.json")
    yield Document("reg", "Arm registers", Unit.BLOCK, tuple(register_sections(registers)))
    del registers
    gc.collect()
    data = read_member(path, "Instructions.json")
    yield Document("insn", "Arm instructions", Unit.BLOCK, tuple(instruction_sections(data)))
    del data
    gc.collect()


class Store:
    """The stored archives of one home."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.record = read_record(home)

    def entry(self, bundle_id: str) -> dict[str, Any]:
        found = self.record["bundles"].get(bundle_id)
        if not isinstance(found, dict):
            raise LibError(f"bundle {bundle_id} is not imported", "", FETCH)
        return found

    def rebuild_index(self) -> int:
        total = 0
        for bundle_id in sorted(self.record["bundles"]):
            entry = self.entry(bundle_id)
            path = archive_path(self.home, bundle_id)
            if not path.is_file():
                raise LibError(f"the stored archive {path} is missing", "", f"{FETCH} --force")
            if sha256_file(path) != entry["sha256"]:
                raise LibError(f"{path.name} does not match its recorded sha256", "", f"{FETCH} --force")
            meta = {"bundle": bundle_id, "archive_sha256": str(entry["sha256"]), **read_meta(path)}
            total += index.rebuild(self.home / INDEX_FILE, documents(path), rebuild_command=REBUILD, meta=meta)
            break  # one archive today; a second would need its own documents
        return total
