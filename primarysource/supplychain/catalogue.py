"""The `supplychain` collection: software supply-chain specifications, each a pinned tree of a public repository.

Nine trees, each at a full commit (a release tag where the repository has one), with every file listed by path,
size and git blob sha1. The lists were read from the GitHub git-tree API on 2026-12-16 (`gh api
repos/<o>/<r>/git/trees/<commit>?recursive=1`), and the commit of each tag from `git/ref/tags/<tag>`; they are in
`data.py`, generated, and `docs/supplychain.md` says how. What is fetched is checked against that list before
anything is parsed: a file whose size or blob sha1 differs from the pin, a file missing, or an archive member
the list does not name, refuses the import.

Placement is `layer` for every tree (each licence permits a private copy), and every tree carries its own licence
line. The Community Specification License 1.0 (SPDX, SLSA, Sigstore, TUF) and CC-BY-3.0 (SPDX 2.3) make attribution a
condition of any derivative work, and this collection stores a reduced, indexed copy, so the credit is in every
citation (`cite:` footer) and in `supplychain_status`.

Deliberately not here (see `docs/supplychain.md`): CycloneDX's JSON schema and the Sigstore `.proto` files (they
need a reader this package does not have), ECMA-424 (a PDF, for the `ecma` collection), and the OCI distribution
specification (nothing cites it).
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
from primarysource.supplychain.data import DATA

NAME = "supplychain"
RAW_HOST = "raw.githubusercontent.com"
ARCHIVE_HOST = "codeload.github.com"
LINES_PER_BLOCK = 40
"""A JSON schema or a `.proto` has no paragraphs, so its blocks are this many lines."""


@dataclass(frozen=True, slots=True)
class FileEntry:
    """One pinned file: its path in the repository, its size and its git blob sha1 (`git hash-object`)."""

    path: str
    size: int
    blob: str


@dataclass(frozen=True, slots=True)
class TreeLicence:
    """What a tree's text is licensed under and where that was read. `credit_required` is true when the licence
    makes attribution a condition of a derivative work (the Community Specification License 1.0 and CC-BY)."""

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
        retrieved from (the Community Specification License 1.0, section 1.2, asks for at least these)."""
        return f"{self.material}, {self.holder}; retrieved from {self.source} at {self.label} ({self.commit[:12]})"

    def base_url(self) -> str:
        if self.route == "archive":
            return f"https://{ARCHIVE_HOST}/{self.repo}/tar.gz/{self.commit}"
        return f"https://{RAW_HOST}/{self.repo}/{self.commit}/"


# name -> (title, material, holder, label, route, licence). The tag is the label where there is one; the two
# trees without a tag are labelled by the branch the commit was read from.
_META: dict[str, tuple[str, str, str, str, str, TreeLicence]] = {
    "spdx3": (
        "SPDX 3.0 model: one page per class, property and vocabulary",
        "SPDX Specification 3.0.1 (model)",
        "The Linux Foundation and its Contributors",
        "3.0.1",
        "archive",
        TreeLicence(
            "Community-Spec-1.0",
            "License.md in spdx/spdx-3-model at the tag 3.0.1 (the Community Specification License 1.0)",
            True,
        ),
    ),
    "spdx3-narr": (
        "SPDX 3.0 narrative: conformance, serializations and annexes",
        "SPDX Specification 3.0.1 (narrative)",
        "The Linux Foundation and its Contributors",
        "3.0.1",
        "raw",
        TreeLicence(
            "Community-Spec-1.0 AND CC-BY-3.0",
            "docs/front/copyright.md: licensed under the Community Specification License 1.0; pre-existing "
            "portions under CC-BY-3.0",
            True,
        ),
    ),
    "spdx2": (
        "SPDX 2.3 specification",
        "SPDX Specification 2.3.1",
        "The Linux Foundation and its Contributors",
        "v2.3.1",
        "raw",
        TreeLicence(
            "CC-BY-3.0",
            "chapters/index.md: licensed under the Creative Commons Attribution License 3.0 Unported; all other "
            "rights are expressly reserved",
            True,
        ),
    ),
    "intoto": (
        "in-toto attestation framework: statement, envelope, predicates",
        "in-toto Attestation Framework v1.2.0",
        "the in-toto Developers",
        "v1.2.0",
        "raw",
        TreeLicence(
            "Apache-2.0",
            "LICENSE: Licensed under the Apache License, Version 2.0 (the repository states no separate text "
            "licence)",
            False,
        ),
    ),
    "slsa": (
        "SLSA 1.2 specification",
        "SLSA specification v1.2",
        "the SLSA contributors (slsa-framework)",
        "v1.2",
        "raw",
        TreeLicence(
            "Community-Spec-1.0 AND Apache-2.0",
            "README.md, License: content contributed after the Community Specification governance model is "
            "under the Community Specification License 1.0, earlier portions under Apache-2.0",
            True,
        ),
    ),
    "dsse": (
        "DSSE: Dead Simple Signing Envelope",
        "DSSE (Dead Simple Signing Envelope) v1.0.2",
        "the secure-systems-lab contributors",
        "v1.0.2",
        "raw",
        TreeLicence(
            "Apache-2.0",
            "LICENSE at the tag v1.0.2 (the only licence file in that tree)",
            False,
            "the repository's master branch now has governance/04-license.md placing the specification under "
            "the Community Specification License 1.0 (added 2026-07-01, after v1.0.2); the pinned text predates it",
        ),
    ),
    "oci-image": (
        "OCI Image Format Specification",
        "OCI Image Format Specification v1.1.1",
        "the Open Container Initiative contributors",
        "v1.1.1",
        "raw",
        TreeLicence(
            "Apache-2.0",
            "README.md: the specification and code are licensed under the Apache 2.0 license (LICENSE)",
            False,
        ),
    ),
    "sigstore": (
        "Sigstore architecture: client, Fulcio, Rekor and algorithm registry",
        "Sigstore architecture-docs (client, Fulcio, Rekor and Rekor v2 specifications)",
        "the Sigstore contributors",
        "main",
        "raw",
        TreeLicence(
            "Community-Spec-1.0",
            "governance/4._License.md: specifications in the repository are subject to the Community "
            "Specification License 1.0 (sample code Apache-2.0)",
            True,
            "no tags exist: the text is main at the pinned commit",
        ),
    ),
    "tuf": (
        "The Update Framework (TUF) specification",
        "The Update Framework Specification, version 1.0.37",
        "the TUF Working Group (The Update Framework, a Cloud Native Computing Foundation project)",
        "v1.0.37",
        "raw",
        TreeLicence(
            "Community-Spec-1.0",
            "governance/04-license.md at the tag v1.0.37: specifications in the repository are subject to the "
            "Community Specification License 1.0 (LICENSE.md is its text; source code Apache-2.0)",
            True,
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
    spdx="Apache-2.0 AND CC-BY-3.0 AND Community-Spec-1.0",
    redistribute="layer",
    attribution="each tree has its own licence (supplychain_status lists them); the Community Specification "
    "License 1.0 and CC-BY-3.0 trees require the credit that every citation carries",
    evidence="the licence files named per tree in supplychain_status",
)


def doc_id(tree: str, path: str) -> str:
    """`<tree>/<path>` without a `.md` suffix: `intoto/spec/v1/statement`, `oci-image/schema/defs.json`."""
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


def _read(path: str, data: bytes, ident: str) -> Doc:
    if path.endswith(".md"):
        return read_markdown(data, ident)
    leaf = path.rsplit("/", 1)[-1]
    return read_plain(data, ident, leaf, by_lines=path.endswith((".json", ".proto")))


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
    "Software supply-chain specifications from the user's imported copies: SPDX 3.0 (spdx3: one page per class, "
    "property and vocabulary under model/<Profile>/Classes|Properties|Vocabularies; spdx3-narr: conformance, "
    "serializations and annexes) and SPDX 2.3 (spdx2), the in-toto attestation framework (intoto: spec/v1 "
    "statement, envelope and resource descriptor, spec/predicates/*), SLSA 1.2 (slsa), DSSE (dsse), the OCI image "
    "format (oci-image), the Sigstore client, Fulcio and Rekor specifications (sigstore) and the TUF "
    "specification (tuf/tuf-spec). Loop: "
    "supplychain_search('<words>') or supplychain_docs('intoto/spec') -> supplychain_outline('<doc>') -> "
    "supplychain_read('<ref>'). A document id is '<tree>/<path in the repository, without .md>'. Every result "
    "names the commit read: these are pinned releases (SPDX 3.1 is a release candidate and not here; the "
    "sigstore tree is a branch snapshot). Each tree has its own licence; the Community "
    "Specification License 1.0 and CC-BY-3.0 trees require attribution, which every cite: line carries. If "
    "nothing is imported the error says how."
)

EXAMPLE_REFS = (
    "supplychain:intoto/spec/v1/statement§Fields",
    "supplychain:spdx3/model/Core/Classes/Element",
    "supplychain:slsa/docs/spec/v1.2/provenance",
    "supplychain:oci-image/manifest§Image Manifest Property Descriptions",
)


def build_spec(infos: Mapping[str, TreeInfo]) -> Spec:
    """The `Spec` over `infos`; tests pass invented trees, the collection passes `TREES`."""
    return Spec(
        name=NAME,
        title="Software supply-chain specifications",
        licence=LICENCE,
        trees=tuple(tree_spec(i) for i in infos.values()),
        instructions=INSTRUCTIONS,
        example_refs=EXAMPLE_REFS,
    )


SPEC = build_spec(TREES)
