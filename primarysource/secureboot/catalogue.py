"""The `secureboot` collection: Secure Boot support material, each a pinned tree of a public repository.

Four trees, each at a full commit (a release tag), with every file listed by path, size and git blob sha1. The
lists were read from the GitHub git-tree and contents APIs on 2026-12-19 (`gh api
repos/<o>/<r>/git/trees/<commit>?recursive=1`, or `contents/<path>?ref=<commit>` for the few files of the large
edk2 tree), and the commit of each tag from `git/ref/tags/<tag>`; they are in `data.py`, generated, and
`docs/secureboot.md` says how. What is fetched is checked against that list before anything is parsed: a file
whose size or blob sha1 differs from the pin, or a file missing, refuses the import.

Placement is `layer` for every tree (each licence permits a private copy), and every tree carries its own licence
line. All four licences make keeping the notice a condition of redistribution, and this collection stores a
reduced, indexed copy, so each tree carries its licence file as a document and the credit is in every citation
(`cite:` footer) and in `secureboot_status`.

Deliberately not here (see `docs/secureboot.md`): `fwupd/dbx-firmware` (its `COPYING` forbids copying the revocation
list "to any other server or location"), and the binary objects of `microsoft/secureboot_objects` (`.bin`, `.der`,
`.efiauth2`: this collection serves text).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, pin_files
from primarysource.secureboot.data import DATA

NAME = "secureboot"
RAW_HOST = "raw.githubusercontent.com"
ARCHIVE_HOST = "codeload.github.com"
LINES_PER_BLOCK = 40
"""Source code, JSON and CSV have no paragraphs, so their blocks are this many lines."""


@dataclass(frozen=True, slots=True)
class FileEntry:
    """One pinned file: its path in the repository, its size and its git blob sha1 (`git hash-object`)."""

    path: str
    size: int
    blob: str


@dataclass(frozen=True, slots=True)
class TreeLicence:
    """What a tree's text is licensed under and where that was read. `credit_required` is true when the licence
    makes attribution or keeping the notice a condition of a derivative work."""

    spdx: str
    evidence: str
    credit_required: bool
    note: str = ""


@dataclass(frozen=True, slots=True)
class TreeInfo:
    """A pinned tree. `route` is `raw` (each file from raw.githubusercontent.com) or `archive` (one codeload
    tarball of the commit, of which only the listed files are kept)."""

    name: str
    title: str
    material: str
    holder: str
    repo: str
    commit: str
    label: str
    date: str
    route: str
    files: tuple[FileEntry, ...]
    licence: TreeLicence

    @property
    def source(self) -> str:
        return f"github.com/{self.repo}"

    @property
    def paths(self) -> frozenset[str]:
        return frozenset(f.path for f in self.files)

    @property
    def total_bytes(self) -> int:
        return sum(f.size for f in self.files)

    def credit(self) -> str:
        """The attribution a derivative must carry: the material's name and version, its holder and where it was
        retrieved from (the credit carried by every citation)."""
        return f"{self.material}, {self.holder}; retrieved from {self.source} at {self.label} ({self.commit[:12]})"

    def base_url(self) -> str:
        if self.route == "archive":
            return f"https://{ARCHIVE_HOST}/{self.repo}/tar.gz/{self.commit}"
        return f"https://{RAW_HOST}/{self.repo}/{self.commit}/"


# name -> (title, material, holder, label, route, licence). Every pin is a release tag.
_META: dict[str, tuple[str, str, str, str, str, TreeLicence]] = {
    "shim": (
        "shim: the SBAT specification, the SbatLevel variable and the code that reads them",
        "shim 16.1 (SBAT documents and the code that applies them)",
        "Red Hat, Inc. and the shim contributors",
        "16.1",
        "raw",
        TreeLicence(
            "BSD-2-Clause",
            "COPYRIGHT at the tag 16.1: redistribution and use in source and binary forms are permitted on "
            "two conditions (the notice is kept, in source and in binary form)",
            True,
            "only the SBAT, MOK and verification files are listed; Cryptlib/, lib/, gnu-efi, crypt_blowfish.c "
            "and the test binaries are not. COPYRIGHT says significant portions derive from Tianocore "
            "(Intel); each file's own header was not read when the list was pinned",
        ),
    ),
    "secureboot-objects": (
        "Microsoft Secure Boot objects: documentation, templates, dbx information and scripts",
        "microsoft/secureboot_objects v1.7.2 (text files)",
        "Microsoft Corporation",
        "v1.7.2",
        "raw",
        TreeLicence(
            "BSD-2-Clause-Patent",
            "License.txt at the tag v1.7.2 (SPDX-License-Identifier: BSD-2-Clause-Patent); Readme.md says the "
            "files in the repository are licensed under it",
            True,
            "the binary objects (.bin, .der, .efiauth2), the 16 HighConfidenceBuckets CSV parts (about 29 MB "
            "each) and the CI files are not listed. The dbx information files list entries of the UEFI "
            "Revocation List, whose own terms (fwupd/dbx-firmware COPYING) restrict copying it to another "
            "server; this repository states BSD-2-Clause-Patent for its files",
        ),
    ),
    "fwupd": (
        "fwupd: the UEFI db, dbx, KEK, PK, MOK and SBAT plugin notes",
        "fwupd 2.1.10 (UEFI security-database plugin documentation)",
        "Richard Hughes and the fwupd contributors",
        "2.1.10",
        "raw",
        TreeLicence(
            "LGPL-2.1",
            "COPYING at the tag 2.1.10 is the GNU Lesser General Public License, version 2.1 (the repository's "
            "only licence file)",
            True,
            "the source headers say whether it is 'or later'; they were not read. Only the plugin README "
            "files and COPYING are listed, not the plugin code",
        ),
    ),
    "edk2-secboot": (
        "EDK II headers and reference code for image verification, authenticated variables and the store",
        "EDK II edk2-stable202611 (Secure Boot headers and libraries)",
        "TianoCore and contributors",
        "edk2-stable202611",
        "raw",
        TreeLicence(
            "BSD-2-Clause-Patent",
            "License.txt at the tag edk2-stable202611 (SPDX-License-Identifier: BSD-2-Clause-Patent)",
            True,
            "each file carries its own SPDX line, which was not read for every file; the `tianocore` "
            "collection holds the prose of this repository and no source",
        ),
    ),
}


def _trees() -> dict[str, TreeInfo]:
    found: dict[str, TreeInfo] = {}
    for name, (title, material, holder, label, route, licence) in _META.items():
        repo, commit, date, files = DATA[name]
        found[name] = TreeInfo(
            name,
            title,
            material,
            holder,
            repo,
            commit,
            label,
            date,
            route,
            tuple(FileEntry(*f) for f in files),
            licence,
        )
    return found


TREES: dict[str, TreeInfo] = _trees()

LICENCE = Licence(
    spdx="BSD-2-Clause AND BSD-2-Clause-Patent AND LGPL-2.1",
    redistribute="layer",
    attribution="each tree has its own licence (secureboot_status lists them); every one asks that its notice is "
    "kept, which each citation carries",
    evidence="the licence files named per tree in secureboot_status",
)


def doc_id(tree: str, path: str) -> str:
    """`<tree>/<path>` without a `.md` suffix: `shim/SBAT`, `secureboot-objects/Readme`."""
    return f"{tree}/{path.removesuffix('.md')}"


def read_plain(data: bytes, ident: str, title: str, *, by_lines: bool) -> Doc:
    """A file with no headings (a JSON schema, a `.proto`, a licence) as one section. Blocks are paragraphs, or
    runs of `LINES_PER_BLOCK` lines for code, so `¶n` names a stable part of the file."""
    text = decode(data, f"file {ident!r}")
    if by_lines:
        lines = text.rstrip("\n").split("\n") if text.strip() else []
        units = tuple("\n".join(lines[i : i + LINES_PER_BLOCK]) for i in range(0, len(lines), LINES_PER_BLOCK))
    else:
        units = tuple("\n".join(p.splitlines()) for p in re.split(r"\n\s*\n", text.strip("\n")) if p.strip())
    section = Sec("0", title, 1, "document", units)
    return Doc(ident, title, Unit.BLOCK, (section,) if units else ())


CODE_SUFFIXES = (".json", ".csv", ".toml", ".py", ".ps1", ".c", ".h", ".S", ".inf", ".uni")


def _read(path: str, data: bytes, ident: str) -> Doc:
    if path.endswith(".md"):
        return read_markdown(data, ident)
    leaf = path.rsplit("/", 1)[-1]
    return read_plain(data, ident, leaf, by_lines=path.endswith(CODE_SUFFIXES))


def make_build(info: TreeInfo) -> Callable[[Mapping[str, bytes], Pin], Build]:
    """The build of one tree: every pinned file becomes a document, carrying its source path, licence and credit."""

    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        docs: list[Doc] = []
        skipped: Counter[str] = Counter()
        for entry in info.files:
            if entry.path not in files:
                raise LibError(
                    f"{entry.path} is not in the fetched files", "the import verifies this; report the tree"
                )
            try:
                doc = _read(entry.path, files[entry.path], doc_id(info.name, entry.path))
            except LibError:
                skipped["not UTF-8 text"] += 1
                continue
            docs.append(
                doc.with_meta(
                    path=entry.path,
                    tree=info.name,
                    licence=info.licence.spdx,
                    credit=info.credit(),
                    blob=entry.blob,
                )
            )
        return Build(tuple(docs), {}, skipped)

    return build


def tree_spec(info: TreeInfo) -> TreeSpec:
    source = Source(info.base_url(), strip=1, hosts=())
    pin = Pin(info.commit, info.label, info.date, None, (source,))
    return TreeSpec(
        name=info.name,
        title=f"{info.repo}: {info.title}",
        pins=(pin,),
        include=pin_files(*sorted(info.paths)),
        build=make_build(info),
    )


INSTRUCTIONS = (
    "Secure Boot support material from the user's imported copies: the shim SBAT specification and the code that "
    "applies it (shim: SBAT.md, SbatLevel_Variable.txt, sbat.c, pe.c, mok.c, verify.c), Microsoft's Secure Boot "
    "objects documentation, templates and dbx information (secureboot-objects), the fwupd UEFI db, dbx, KEK, PK, "
    "MOK and SBAT plugin notes (fwupd), and EDK II's ImageAuthentication.h, VariableFormat.h and "
    "AuthenticatedVariableFormat.h with the DxeImageVerificationLib and AuthVariableLib sources (edk2-secboot). "
    "Loop: secureboot_search('<words>') or secureboot_docs('shim') -> secureboot_outline('<doc>') -> "
    "secureboot_read('<ref>'). A document id is '<tree>/<path in the repository, without .md>'; source files keep "
    "their suffix and are read in 40-line blocks. Every result names the commit read: these are pinned releases, "
    "not the head of a repository. Each tree has its own licence and its notice is in every cite: line. The "
    "binary Secure Boot objects and the fwupd dbx-firmware series are not here. If nothing is imported the error "
    "says how."
)

EXAMPLE_REFS = (
    "secureboot:shim/SBAT§Background",
    "secureboot:edk2-secboot/MdePkg/Include/Guid/ImageAuthentication.h¶1",
    "secureboot:secureboot-objects/Readme",
    "secureboot:fwupd/plugins/uefi-dbx/README",
)


def build_spec(infos: Mapping[str, TreeInfo]) -> Spec:
    """The `Spec` over `infos`; tests pass invented trees, the collection passes `TREES`."""
    return Spec(
        name=NAME,
        title="Secure Boot support material",
        licence=LICENCE,
        trees=tuple(tree_spec(i) for i in infos.values()),
        instructions=INSTRUCTIONS,
        example_refs=EXAMPLE_REFS,
    )


SPEC = build_spec(TREES)
