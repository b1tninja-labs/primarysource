"""The `llvmdocs` collection: LLVM's documentation in `llvm/docs` of llvm/llvm-project at a release tag.

Source, placement and pin (read 2027-01-01, see `docs/llvmdocs.md`):

- the repository is `llvm/llvm-project`; the pages are `llvm/docs/**/*.rst` and `**/*.md` at the commit of the
  annotated tag `llvmorg-23.1.8`. The repository is several gigabytes, so it is read with `git` over HTTPS: one
  commit with no blobs and then the blobs of `llvm/docs/` (`pkgdocs.gitfetch`). One subdirectory is enough;
- the licence is read from `llvm/LICENSE.TXT`: Apache License v2.0 with LLVM Exceptions. Three community pages
  (`CodeOfConduct.rst`, `ReportingGuide.rst`, `ResponseGuide.rst`) are CC-BY-3.0 and are not selected;
- placement is **layer**, as for `dtspec`.

Ids are the path under `llvm/docs` without `.rst` or `.md`: `LangRef`, `PDB/MsfFile`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from primarysource import gitrefs
from primarysource.errors import LibError
from primarysource.pkgdocs import gitfetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

REPO = gitrefs.Repo(
    name="llvm/llvm-project",
    canonical="https://github.com/llvm/llvm-project",
    mirrors=("https://github.com/llvm/llvm-project.git",),
    aliases=(),
)
SUBDIR = "llvm/docs"
# Cone sparse-checkout treats a slashed evidence path as its parent directory, and `llvm/` is the compiler tree.
# The licence was read from llvm/LICENSE.TXT at the pin; see LICENCE.evidence.
EVIDENCE: tuple[str, ...] = ()
OMIT = frozenset({"CodeOfConduct.rst", "ReportingGuide.rst", "ResponseGuide.rst"})
"""Community pages under CC-BY-3.0, left out of an Apache-2.0 WITH LLVM-exception tree."""
SKIP_DIRS = frozenset({"_themes", "_static"})
COMMIT = "8bd1f7f0e77138b8a5a310dd1d74e74510aa32a3"

PIN = Pin(
    commit=COMMIT,
    label="llvmorg-23.1.8",
    date="2026-12-15",
    files_sha256="6e7db0f11828703c6af0e4ca492423e7ed66c4d6c0779ac2c2607f5687caae51",
    sources=tuple(Source(m, strip=0, subdir=SUBDIR) for m in REPO.mirrors),
    refspec="llvmorg-23.1.8",
    ref_kind=gitrefs.TAG,
    repository=REPO.name,
)

LICENCE = Licence(
    spdx="Apache-2.0 WITH LLVM-exception",
    redistribute="layer",
    attribution="LLVM Project; Apache-2.0 WITH LLVM-exception",
    evidence=(
        "llvm/LICENSE.TXT of llvm/llvm-project at tag llvmorg-23.1.8 (read 2027-01-01): the LLVM Project is under "
        "the Apache License v2.0 with LLVM Exceptions. CodeOfConduct.rst, ReportingGuide.rst and ResponseGuide.rst "
        "carry SPDX CC-BY-3.0 and are not imported."
    ),
)


def include(path: str) -> bool:
    """A `.rst` or `.md` page under `llvm/docs`, skipping Sphinx assets and the three CC-BY-3.0 pages."""
    parts = path.split("/")
    name = parts[-1]
    if name in OMIT or name == "conf.py":
        return False
    if parts[0] in SKIP_DIRS:
        return False
    return name.endswith(".rst") or name.endswith(".md")


def _stem(path: str) -> str:
    return path.rsplit(".", 1)[0]


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        if not include(path):
            skipped["not selected"] += 1
            continue
        try:
            reader = read_rst if path.endswith(".rst") else read_markdown
            doc = reader(files[path], _stem(path))
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(doc.with_meta(path=f"{SUBDIR}/{path}", licence=LICENCE.spdx))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="llvmdocs",
    title="LLVM documentation (llvm/docs)",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="docs",
            title="llvm/docs of llvm/llvm-project (reStructuredText and Markdown)",
            pins=(PIN,),
            include=include,
            build=build,
        ),
    ),
    fetch_pin=gitfetch.GitSubtree(SUBDIR, "llvmdocs", EVIDENCE),
    instructions=(
        "LLVM's documentation from llvm/docs of llvm/llvm-project (release 23.1.8): the Language Reference, the "
        "PDB/MSF notes LLVM publishes, Source Level Debugging, the CommandGuide tools, and the rest of the Sphinx "
        "tree, from the user's imported copy. Loop: llvmdocs_search('<words>') -> llvmdocs_outline('LangRef') -> "
        "llvmdocs_read('<ref>'). A document id is the path under llvm/docs without .rst or .md. A section is an "
        "id, an anchor, a heading or a unique part of one. LLVM's DWARF notes describe LLVM, not the DWARF "
        "standard (dwarf); LLVM's PDB pages describe LLVM's reader, not Microsoft's PE/PDB pages (msdocs); GNU "
        "binutils and GDB manuals are in info."
    ),
    example_refs=(
        "llvmdocs:LangRef§Abstract",
        "llvmdocs:PDB/MsfFile§File Layout",
        "llvmdocs:SourceLevelDebugging§Debug information consumers",
        "llvmdocs:CommandGuide/llvm-dwarfdump§SYNOPSIS",
    ),
)
