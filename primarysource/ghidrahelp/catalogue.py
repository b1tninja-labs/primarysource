"""The `ghidrahelp` collection: the PDB feature's help pages of Ghidra (Load PDB, symbol servers and symbol storage).

Source, placement and pin (read 2026-12-20, see `docs/ghidrahelp.md`):

- the repository is `NationalSecurityAgency/ghidra`; the pages are
  `Ghidra/Features/PDB/src/main/help/help/topics/Pdb/*.htm|html` at the commit of the tag `Ghidra_12.2_build`. The
  repository is about 400 MB, so it is read with `git` over HTTPS: one commit with no blobs and then the blobs of that
  one folder (`pkgdocs.gitfetch`), a few hundred kilobytes. The folder's screenshots are fetched with it and not kept;
- the licence is Apache-2.0: the repository's `LICENSE` is the Apache License 2.0 (and GitHub reports Apache-2.0);
- placement is **layer**, as for `dtspec`.

A page is HTML 4. It is converted to Markdown with the core HTML reader (`readers.html`) and read as Markdown, so a
section is a heading and its id is Learn-style: the ordinal path or the heading's slug. Ids are the file name without
its extension (`LoadPDB`, `PDB`). The Java that implements the symbol store (`pdb/symbolserver/*.java`) is source code
and is not read.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace

from primarysource import gitrefs
from primarysource.errors import LibError
from primarysource.pkgdocs import gitfetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec
from primarysource.readers import html

REPO = gitrefs.Repo(
    name="NationalSecurityAgency/ghidra",
    canonical="https://github.com/NationalSecurityAgency/ghidra",
    mirrors=("https://github.com/NationalSecurityAgency/ghidra.git",),
    aliases=(),
)
SUBDIR = "Ghidra/Features/PDB/src/main/help/help/topics/Pdb"
EVIDENCE = ("LICENSE",)
COMMIT = "8ca9077040cc43cd790babcfccf19475622a3e9a"

PIN = Pin(
    commit=COMMIT,
    label="Ghidra_12.2_build",
    date="2026-10-15",
    files_sha256="a2ce42e56ed311e9f355e3aa8e6d282aa66ab331372ad995d06ac988fd680d72",
    sources=tuple(Source(m, strip=0, subdir=SUBDIR) for m in REPO.mirrors),
    refspec="Ghidra_12.2_build",
    ref_kind=gitrefs.TAG,
    repository=REPO.name,
)

LICENCE = Licence(
    spdx="Apache-2.0",
    redistribute="layer",
    attribution="Ghidra contributors; Apache-2.0",
    evidence=(
        "LICENSE of NationalSecurityAgency/ghidra at tag Ghidra_12.2_build (read 2026-12-20): the Apache License, "
        "Version 2.0; the GitHub repository metadata reports Apache-2.0."
    ),
)


def include(path: str) -> bool:
    """An HTML page directly in the folder (not its `images/`)."""
    return "/" not in path and path.lower().endswith((".htm", ".html"))


def _stem(path: str) -> str:
    return path.rsplit(".", 1)[0]


_QUOTE = re.compile(r"(?i)</?blockquote\b[^<>]*>")
_HEADING = re.compile(r"(?is)<h([1-6])\b[^<>]*>(.*?)</h\1>")
_NAME = re.compile(r"""(?i)<a\s+(?:name|id)\s*=\s*["']([^"']+)["']""")


def _anchors(page: str) -> dict[str, str]:
    """Heading text -> the `<a name>` inside that heading, which the page's own links use."""
    found: dict[str, str] = {}
    for match in _HEADING.finditer(page):
        name = _NAME.search(match.group(2))
        if name:
            found[" ".join(re.sub(r"<[^<>]*>", "", match.group(2)).split())] = name.group(1)
    return found


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        try:
            # The pages indent their sections with <blockquote>, which would turn each heading into quoted text.
            source = _QUOTE.sub("", decode(files[path], path))
            page = html.convert(source, path)
            doc = read_markdown(page.markdown.encode("utf-8"), _stem(path), page.title or _stem(path))
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        names = _anchors(source)
        doc = replace(doc, sections=tuple(replace(s, anchor=names.get(s.title, s.anchor)) for s in doc.sections))
        docs.append(doc.with_meta(path=f"{SUBDIR}/{path}", licence="Apache-2.0"))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="ghidrahelp",
    title="Ghidra help: PDB loading and symbol servers",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="pdb",
            title="Ghidra/Features/PDB help topics of NationalSecurityAgency/ghidra (HTML)",
            pins=(PIN,),
            include=include,
            build=build,
        ),
    ),
    fetch_pin=gitfetch.GitSubtree(SUBDIR, "ghidrahelp", EVIDENCE),
    instructions=(
        "Ghidra's help for the PDB feature (release 12.2): how Load PDB finds a PDB, the Microsoft symbol server "
        "and symbol storage directory layouts (one-level and two-level, index2.txt, pingme.txt, 000admin, compressed "
        "files ending in an underscore), and the symbol server configuration, from the user's imported copy. Loop: "
        "ghidrahelp_search('<words>') -> ghidrahelp_outline('LoadPDB') -> ghidrahelp_read('<ref>'). A document id "
        "is the page's file name without its extension. A section is an id, an anchor, a heading or a unique part "
        "of one. This describes what Ghidra does, not what Microsoft specifies."
    ),
    example_refs=(
        "ghidrahelp:LoadPDB§Symbol Servers and Symbol Storage",
        "ghidrahelp:PDB",
    ),
)
