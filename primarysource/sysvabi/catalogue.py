"""The `sysvabi` collection: the System V ABI and its processor supplements.

Five trees, five sources, read on 2026-12-04 (see `docs/sysvabi.md` for URLs, digests and licence wording):

- `gabi`: the generic ABI (ELF object files, program loading, dynamic linking), the HTML draft of 10 June 2013 on
  www.sco.com. Not in any repository, so `gabi.py` fetches and packs the pages. **All rights reserved**: no
  licence grant was found, so it is indexed for the owner's own use and never placed in an image;
- `x86-64` and `i386`: the LaTeX sources of the AMD64 and Intel386 psABIs (gitlab.com/x86-psABIs). Intel's changes
  to x86-64 are CC-BY-4.0 (its revision history says so); the rest of both carries no licence statement;
- `riscv`: riscv-non-isa/riscv-elf-psabi-doc (AsciiDoc), CC-BY-4.0 per its preamble;
- `arm`: ARM-software/abi-aa (reStructuredText): AAPCS, ELF for the Arm architecture, the SysV supplement for
  AArch64 and the rest of the Arm ABI, CC-BY-SA-4.0 with a patent grant, per its `LICENSE`.

The collection's placement is **volume** (the strictest of the five): user-supplied, never baked into an image.
Each document records its own licence in its metadata.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import replace

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers.asciidoc import read_asciidoc
from primarysource.pkgdocs.readers.latex import read_latex
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching
from primarysource.readers.html import convert
from primarysource.sysvabi import gabi

GABI_TREE = "gabi"

X86_64_COMMIT = "e1ce098331da5dbd66e1ffc74162380bcc213236"
I386_COMMIT = "20ec676cd56d41f6141037edfbeeb2b0681c6fb4"
RISCV_COMMIT = "d1085d8b6cbd794c1a2be5dc03df7bfd3eea66db"
ARM_COMMIT = "a1b53459479e88f3492ca9b11a161313764ab138"
GABI_COMMIT = (
    "91e73c07ba18c1c94c30626a8fe4b310d6372f76"  # no commit exists: the first 40 hex digits of the pinned digest
)

GABI_DIGEST: str | None = "91e73c07ba18c1c94c30626a8fe4b310d6372f7659bcaeb6f6962bf5e30d1e0f"
X86_64_DIGEST: str | None = "28588fa74b77d70451f64fd62b25e125c71b1b5672245b2ee2e4b50a6d1c56ce"
I386_DIGEST: str | None = "dfd610e07efd5199402665320744bc08fb50beb6164a88891285c6c87321e781"
RISCV_DIGEST: str | None = "42e46ccb0557d5bfb645c9964fadd44f81275c4036552e2d850bb506acfa8fa5"
ARM_DIGEST: str | None = "637291188f86293bc6d5787aa960703ca82509d9d2a1a5b0202baca9c11736ea"

LICENCE = Licence(
    spdx="LicenseRef-per-document",
    redistribute="volume",
    attribution=(
        "per document: gABI (c) The Santa Cruz Operation, Caldera, The SCO Group, Xinuos, all rights reserved; "
        "x86-64 and i386 psABI, H.J. Lu and others (Intel's changes CC-BY-4.0); RISC-V psABI, RISC-V International "
        "(CC-BY-4.0); Arm ABI, Arm Limited (CC-BY-SA-4.0 with a patent grant)"
    ),
    evidence="the page footers of the gABI; revision history of abi.tex; preamble.adoc; LICENSE of abi-aa",
)

_LICENCES = {
    GABI_TREE: "LicenseRef-SCO-all-rights-reserved",
    "x86-64": "CC-BY-4.0 (Intel's changes); no licence stated for the rest",
    "i386": "no licence stated",
    "riscv": "CC-BY-4.0",
    "arm": "CC-BY-SA-4.0",
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-") or "section"


def _gabi_doc(path: str, data: bytes) -> Doc | None:
    stem = path.removesuffix(".html")
    page = convert(data.decode("latin-1"), path)
    chapter = re.match(r"ch(\d+)\.", stem)
    prefix = f"gABI chapter {chapter[1]}: " if chapter else "gABI: "
    sections: list[Sec] = []
    counters: list[int] = []
    seen: Counter[str] = Counter()
    units: list[str] = []
    current: tuple[str, str, int, str] | None = None

    def close() -> None:
        if current is not None:
            sections.append(Sec(current[0], current[1], current[2], current[3], tuple(units)))
        elif units:
            sections.append(Sec("0", page.title or stem, 1, "preamble", tuple(units)))

    heads = {h.block: h for h in page.headings if h.kind == "heading"}
    for index, block in enumerate(page.blocks):
        head = heads.get(index)
        if head is None:
            if block.strip() and block != "---":
                units.append(block)
            continue
        close()
        units = []
        depth = max(1, min(head.level, 6))
        del counters[depth:]
        while len(counters) < depth:
            counters.append(0)
        counters[depth - 1] += 1
        slug = _slug(head.text)
        seen[slug] += 1
        anchor = slug if seen[slug] == 1 else f"{slug}-{seen[slug]}"
        current = (".".join(str(c) for c in counters), head.text, depth, anchor)
    close()
    if not sections:
        return None
    title = prefix + (page.title or stem)
    return Doc(f"gabi/{stem}", title, Unit.BLOCK, tuple(sections), {"path": path, "licence": _LICENCES[GABI_TREE]})


def build_gabi(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        if path == "contents.html":
            skipped["the table of contents (navigation only)"] += 1
            continue
        doc = _gabi_doc(path, files[path])
        if doc is None:
            skipped["page with no text"] += 1
        else:
            docs.append(doc)
    if not docs:
        raise LibError("no gABI page was read", "the site changed; report the collection")
    return Build(tuple(docs), {}, skipped)


def _latex_build(root: str, doc_id: str, title: str, tree: str) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        if root not in files:
            raise LibError(f"{root} is not in the archive", "the repository layout changed; report the collection")
        doc = read_latex(files, root, doc_id, f"{title} ({pin.label})")
        return Build((doc.with_meta(path=root, licence=_LICENCES[tree]),), {}, {})

    return build


_RISCV_TITLES = {
    "introduction": "Introduction",
    "riscv-cc": "RISC-V Calling Conventions",
    "riscv-elf": "RISC-V ELF psABI",
    "riscv-dwarf": "RISC-V DWARF Register Mapping",
    "riscv-rtabi": "RISC-V Run-Time ABI",
    "riscv-atomic": "RISC-V Atomics ABI",
    "vector_type_infos": "RISC-V Vector Type Information",
}


def build_riscv(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        stem = path.removesuffix(".adoc")
        doc_id = stem.replace("_", "-") if stem.startswith("riscv-") else "riscv-" + stem.replace("_", "-")
        try:
            doc = read_asciidoc(files[path], doc_id, f"{_RISCV_TITLES.get(stem, stem)}")
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(doc.with_meta(path=path, licence=_LICENCES["riscv"]))
    return Build(tuple(docs), {}, skipped)


_ARM_ONE = re.compile(r"(?P<name>[a-z0-9]+)/(?P=name)\.rst")


def _titled(doc: Doc) -> Doc:
    """An Arm document opens with a logo and a notice, so `read_rst` does not take its first heading for the title
    and names it after the file; that heading is the title."""
    first = next((s for s in doc.sections if s.id != "0"), None)
    if doc.title != doc.id or first is None:
        return doc
    sections = tuple(replace(s, title=first.title) if s.id == "0" else s for s in doc.sections)
    return replace(doc, title=first.title, sections=sections)


def build_arm(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        name = path.split("/", 1)[0]
        try:
            doc = read_rst(files[path], name)
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(_titled(doc).with_meta(path=path, licence=_LICENCES["arm"]))
    return Build(tuple(docs), {}, skipped)


def _pin(commit: str, label: str, date: str, digest: str | None, sources: tuple[Source, ...]) -> Pin:
    return Pin(commit=commit, label=label, date=date, files_sha256=digest, sources=sources)


def _gitlab(project: str, commit: str, subdir: str = "") -> tuple[Source, ...]:
    name = project.rsplit("/", 1)[1]
    return (
        Source(f"https://gitlab.com/{project}/-/archive/{commit}/{name}-{commit}.tar.gz", strip=1, subdir=subdir),
    )


GABI_PIN = _pin(
    GABI_COMMIT,
    "draft-2013-06-10",
    "2013-06-10",
    GABI_DIGEST,
    (Source("https://www.sco.com/developers/gabi/latest/", strip=1),),
)
X86_64_PIN = _pin(
    X86_64_COMMIT,
    "master-2025-03-12",
    "2025-03-12",
    X86_64_DIGEST,
    _gitlab("x86-psABIs/x86-64-ABI", X86_64_COMMIT, "x86-64-ABI"),
)
I386_PIN = _pin(
    I386_COMMIT, "i386-psABI-2025-08-24", "2025-08-24", I386_DIGEST, _gitlab("x86-psABIs/i386-ABI", I386_COMMIT)
)
RISCV_PIN = _pin(
    RISCV_COMMIT,
    "v2.0-rc1",
    "2026-12-03",
    RISCV_DIGEST,
    (Source(f"https://codeload.github.com/riscv-non-isa/riscv-elf-psabi-doc/tar.gz/{RISCV_COMMIT}", strip=1),),
)
ARM_PIN = _pin(
    ARM_COMMIT,
    "2026Q3",
    "2026-11-02",
    ARM_DIGEST,
    (Source(f"https://codeload.github.com/ARM-software/abi-aa/tar.gz/{ARM_COMMIT}", strip=1),),
)

SPEC = Spec(
    name="sysvabi",
    title="System V ABI",
    licence=LICENCE,
    # the gABI is all rights reserved (SCO), and the x86-64 and i386 repositories state no licence for their text
    # beyond Intel's CC-BY-4.0 additions: fetching them is the owner's decision. RISC-V (CC-BY-4.0) and Arm
    # (CC-BY-SA-4.0) say what they allow and are fetched without it.
    gated_trees=frozenset({GABI_TREE, "x86-64", "i386"}),
    publisher="the System V ABI authors",
    trees=(
        TreeSpec(
            name=GABI_TREE,
            title="System V gABI: ELF object files, program loading and dynamic linking (HTML)",
            pins=(GABI_PIN,),
            include=matching(r"[A-Za-z0-9][A-Za-z0-9._-]*\.html"),
            build=build_gabi,
            fetch_tar=lambda opener, throttle: gabi.pack(gabi.fetch_pages(opener, throttle)),
        ),
        TreeSpec(
            name="x86-64",
            title="System V psABI, AMD64 processor supplement (LaTeX)",
            pins=(X86_64_PIN,),
            include=matching(r"[A-Za-z0-9._-]+\.tex"),
            build=_latex_build(
                "abi.tex", "x86-64", "System V ABI, AMD64 Architecture Processor Supplement", "x86-64"
            ),
        ),
        TreeSpec(
            name="i386",
            title="System V psABI, Intel386 processor supplement (LaTeX)",
            pins=(I386_PIN,),
            include=matching(r"[A-Za-z0-9._-]+\.tex"),
            build=_latex_build("abi.tex", "i386", "System V ABI, Intel386 Architecture Processor Supplement", "i386"),
        ),
        TreeSpec(
            name="riscv",
            title="RISC-V ELF psABI, calling conventions and atomics (AsciiDoc)",
            pins=(RISCV_PIN,),
            include=matching(r"(?:introduction|riscv-(?:cc|elf|dwarf|rtabi|atomic)|vector_type_infos)\.adoc"),
            build=build_riscv,
        ),
        TreeSpec(
            name="arm",
            title="Arm ABI: AAPCS, ELF for the Arm architecture, SysV supplement (reStructuredText)",
            pins=(ARM_PIN,),
            include=lambda path: _ARM_ONE.fullmatch(path) is not None and not path.startswith("semihosting/"),
            build=build_arm,
        ),
    ),
    instructions=(
        "The System V ABI from the user's imported copies: the generic ABI's ELF chapters (gabi/ch4.*, "
        "gabi/ch5.*: object files, sections, symbols, relocation, program headers, dynamic linking) and the "
        "processor supplements: x86-64 (calling convention in 3.2, relocations in 4.4), i386, the RISC-V psABI "
        "(riscv-cc, riscv-elf, riscv-atomic ...) and the Arm ABI (aapcs64, aaelf64, sysvabi64, aapcs32 ...). "
        "Loop: sysvabi_search('<words>') or sysvabi_docs('gabi') -> sysvabi_outline('<doc>') -> "
        "sysvabi_read('<ref>'). A section is an id (3.2.3), an anchor, a heading or a unique part of one. Every "
        "result names the edition read: the gABI is the 2013 draft, the x86-64 and i386 texts are repository "
        "snapshots, not tagged releases. Licences differ by document (sysvabi_status); the gABI is all rights "
        "reserved and this collection is for local reading only. If nothing is imported the error says how."
    ),
    example_refs=(
        "sysvabi:x86-64§3.2.3",
        "sysvabi:gabi/ch4.eheader§ELF Identification",
        "sysvabi:aapcs64§Parameter passing",
        "sysvabi:riscv-cc§Integer Calling Convention",
    ),
)
