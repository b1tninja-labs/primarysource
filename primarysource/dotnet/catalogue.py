"""The `dotnet` collection: the specifications `dotnet/runtime` keeps in `docs/design/specs` that add to ECMA-335.

Five Markdown files at one commit of the repository's `main` branch, MIT licensed (the repository's `LICENSE.TXT`,
read 2026-12-10; it is imported with them, as the licence asks). They are the .NET project's documents, not Ecma
standards, and `main` moves: a new edition is a new pin.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from primarysource.model import Unit
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

TREE = "specs"
COMMIT = "9f757a11b5b2204df76292039aade675beb6d219"
DIGEST: str | None = "89d082feccf972ac0429af2e6213c67043bbf3438e39d9118277aa1562c0e0af"
REPOSITORY = "https://raw.githubusercontent.com/dotnet/runtime"
DIRECTORY = "docs/design/specs"
LICENCE_FILE = "LICENSE.TXT"
DOCUMENTS = {
    "Ecma-335-Augments.md": ("ecma-335-augments", ".NET additions and corrections to ECMA-335"),
    "PortablePdb-Metadata.md": ("portable-pdb", "Portable PDB v1.0 format"),
    "PE-COFF.md": ("pe-coff", ".NET additions to PE/COFF: deterministic files and the debug directory"),
    "Memory-model.md": ("memory-model", "The .NET memory model"),
    "runtime-async.md": ("runtime-async", "Runtime async: draft changes to ECMA-335"),
}

LICENCE = Licence(
    spdx="MIT",
    redistribute="layer",
    attribution="Copyright (c) .NET Foundation and Contributors, MIT",
    evidence="LICENSE.TXT at the pinned commit",
)


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    for path, (doc_id, title) in DOCUMENTS.items():
        if path in files:
            doc = read_markdown(files[path], doc_id, f"{title} ({pin.label})")
            docs.append(doc.with_meta(path=f"{DIRECTORY}/{path}", licence="MIT"))
    if LICENCE_FILE in files:
        units = tuple(" ".join(p.split()) for p in files[LICENCE_FILE].decode("utf-8-sig").split("\n\n") if p.strip())
        section = Sec("1", "The MIT License", 1, "licence", units)
        docs.append(Doc("licence", "Licence of these documents", Unit.BLOCK, (section,), {"path": LICENCE_FILE}))
    return Build(tuple(docs), {}, Counter())


def _fetch_tar(opener: fetch.Opener | None, throttle: fetch.Throttle | None) -> bytes:
    from primarysource.dotnet import specs  # it reads this module's pin, so it is imported late

    return fetch.pack(specs.fetch_files(opener, throttle), "dotnet")


SPEC = Spec(
    name="dotnet",
    title=".NET runtime specifications for ECMA-335",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name=TREE,
            title="docs/design/specs of dotnet/runtime (Markdown)",
            pins=(
                Pin(
                    commit=COMMIT,
                    label="main-2026-12-11",
                    date="2026-12-11",
                    files_sha256=DIGEST,
                    sources=(Source(f"{REPOSITORY}/{COMMIT}/", strip=1),),
                ),
            ),
            include=lambda path: path in DOCUMENTS or path == LICENCE_FILE,
            build=build,
            fetch_tar=_fetch_tar,
        ),
    ),
    instructions=(
        "The .NET runtime's own specifications that add to ECMA-335, from the user's imported copy: "
        "ecma-335-augments (what the runtime changes or corrects in the standard), portable-pdb (the debugging "
        "metadata format), pe-coff (debug directory entries, deterministic files), memory-model and runtime-async "
        "(a draft). These are not Ecma standards: for the standard itself read the ecma collection "
        "(ecma:335§II.22.30). Loop: dotnet_search('<words>') -> dotnet_outline('<doc>') -> dotnet_read('<ref>'). "
        "If nothing is imported the error says how."
    ),
    example_refs=(
        "dotnet:ecma-335-augments§Heap sizes",
        "dotnet:portable-pdb§Document Table: 0x30",
        "dotnet:pe-coff§Debug Directory",
    ),
)
