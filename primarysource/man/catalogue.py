"""The `man` collection: the Linux man-pages project, sections 1 to 8, read as roff.

Source, placement and pin (read on 2026-12-04, see `docs/man.md`):

- the release tarball `man-pages-6.20.tar.gz` from kernel.org, the project's own distribution point. Its sha256 is the
  pin (`Pin.kind == "sha256"`); kernel.org's signed `sha256sums.asc` lists the same digest, and the manifest digest of
  the selected pages is the second pin;
- the licence is per page. Each page names its own in an `SPDX-License-Identifier` comment (1,513 of the 1,560
  pages that are not `.so` stubs, measured on 6.20) or, on 41 older ones, in a `%%%LICENSE_START(<tag>)` block; 6
  (the tzfile, zdump, zic and tzselect pages from tzcode) state none and are served as `unstated`. The build
  keeps the identifier in the document's meta and the citation prints it. Every identifier is one that permits
  verbatim redistribution with the notice kept (`LICENSES/*.txt` in the tarball);
- placement is **volume**, the conservative reading: a page whose licence asks for the notice to travel with it is
  served with its notice in `cite:`, but nothing here has read the six `unstated` pages' upstream terms, so the
  text is not baked into an image.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.roff import read_roff, so_target
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

VERSION = "6.20"
TARBALL_SHA256 = "46f325713f2fd75c8d1f4fa42748153526a44846806d37028fab85cd0143de46"
FILES_SHA256 = "e7057aa103d297952e4a14dc827b91486057efa6bec00b409c4face7a3aeeebe"

PIN = Pin(
    commit=TARBALL_SHA256,
    label=VERSION,
    date="2026-10-21",
    files_sha256=FILES_SHA256,
    sources=(Source(f"https://www.kernel.org/pub/linux/docs/man-pages/man-pages-{VERSION}.tar.gz", strip=1),),
    kind="sha256",
)

LICENCE = Licence(
    spdx="per page (SPDX-License-Identifier in each page)",
    redistribute="volume",
    attribution="Copyright the authors of the Linux man-pages project",
    evidence="LICENSES/*.txt and the header of each page in man-pages-" + VERSION,
)

_STEM = r"[A-Za-z0-9_][A-Za-z0-9._+:-]*"
_SECTION = r"\([1-8][a-z]*\)"
DOC_PATTERN = _STEM + "(?:" + _SECTION + ")?"
"""A page is `name(section)`; a ref may leave the section out (`elf`), meaning the first page of that name."""
_PATH = re.compile(r"man/man([1-8][a-z]*)/([^/]+)\.\1")
_NAME = re.compile(_STEM + _SECTION)
_SPDX = re.compile(r'\.\\"\s*SPDX-License-Identifier:\s*(\S.*?)\s*$', re.MULTILINE)
_LEGACY = re.compile(r"%%%LICENSE_START\((\w+)\)")
SECTION_ORDER = ["1", "8", "2", "3", "4", "5", "6", "7"]
"""Which section a bare name (`printf`) means when it is in several: the order `man(1)` searches, for the sections
this collection holds."""


def doc_id(path: str) -> str | None:
    """`man/man5/elf.5` -> `elf(5)`; None for a path or a name this collection does not address."""
    match = _PATH.fullmatch(path)
    if match is None:
        return None
    candidate = f"{match[2]}({match[1]})"
    return candidate if _NAME.fullmatch(candidate) else None


def licence_of(text: str) -> str:
    """The page's own licence: its SPDX identifier, else `legacy:<tag>` from the old `%%%LICENSE_START` block,
    else `unstated`."""
    found = _SPDX.search(text)
    if found:
        return found[1]
    legacy = _LEGACY.search(text)
    return f"legacy:{legacy[1]}" if legacy else "unstated"


def _rank(section: str) -> tuple[int, str]:
    head = section[:1]
    return (SECTION_ORDER.index(head) if head in SECTION_ORDER else 99, section)


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    stubs: dict[str, str] = {}
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        ident = doc_id(path)
        if ident is None:
            skipped["page name this collection does not address"] += 1
            continue
        data = files[path]
        target = so_target(data)
        if target is not None:
            redirected = doc_id("man/" + target)
            if redirected is None:
                skipped[".so stub with an unreadable target"] += 1
            else:
                stubs[ident] = redirected
            continue
        text = data.decode("utf-8", errors="replace")
        try:
            doc = read_roff(data, ident)
        except Exception:  # a page the reader cannot take is counted, not fatal
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(doc.with_meta(path=path.removeprefix("man/"), licence=licence_of(text)))
    ids = {d.id for d in docs}
    aliases: dict[str, str] = {}
    for stub, target in stubs.items():
        seen = {stub}
        while target in stubs and target not in seen:  # a stub of a stub
            seen.add(target)
            target = stubs[target]
        if target in ids:
            aliases[stub] = target
        else:
            skipped[".so stub whose target is not a page"] += 1
    by_name: dict[str, list[str]] = {}
    for ident in sorted({*ids, *aliases}):
        by_name.setdefault(ident.partition("(")[0], []).append(ident)
    for name, idents in by_name.items():
        idents.sort(key=lambda i: _rank(i.partition("(")[2].rstrip(")")))
        first = idents[0]
        aliases.setdefault(name, aliases.get(first, first))
    return Build(tuple(docs), aliases, skipped)


SPEC = Spec(
    name="man",
    title="Linux man-pages",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="man-pages",
            title=f"man-pages {VERSION}: sections 1 to 8 (roff)",
            pins=(PIN,),
            include=matching(r"man/man([1-8][a-z]*)/[^/]+\.\1"),
            build=build,
        ),
    ),
    doc_pattern=DOC_PATTERN,
    instructions=(
        "The Linux man-pages project (sections 1 to 8: system calls, library functions, devices, file formats, "
        "conventions, administration) from the user's imported release. Loop: man_search('<words>') -> "
        "man_read('<ref>') -> man_cite('<ref>'). A document is a page and its section, `elf(5)`, `ld.so(8)`, "
        "`epoll_event(3type)`; a bare name (`elf`, `open`) means the page `man` would show first (sections 1, 8, 2, "
        "3, 4, 5, 6, 7), and a `.so` stub (`creat`) reads the page it redirects to. A section is a heading "
        "(`DESCRIPTION`, `Program header (Phdr)`), an id (`3.3`) or a unique part of one. Each page is under its own "
        "licence, named in cite:. If nothing is imported the error says how."
    ),
    example_refs=(
        "man:elf(5)§DESCRIPTION",
        "man:elf(5)§Program header (Phdr)",
        "man:ld.so(8)§DESCRIPTION",
        "man:signal(7)§Standard signals",
    ),
)
