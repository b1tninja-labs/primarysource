"""Section parsers for the x86 architecture manuals (the `amd` and `intel` collections) and the SMBIOS specification.

The shared splitter (`primarysource.pdfcorpus.split`) numbers sections from a document's own `1.2.3 Title`
headings. That fails on these manuals in two ways: a combined manual restarts chapter numbers in every volume (the
SDM's volume 3 has a chapter 10, so does volume 1), and an instruction reference is a run of unnumbered pages headed
`MOV—Move`. A parser here takes the page texts, finds the volume of each page from its running footer, and returns
the sections with ids that carry the volume: `vol3.12.4.1` (the SDM, Volume 3, section 12.4.1), `vol2.MOV` (its
instruction page), `vol3.MOV` (the APM's).

A parser is named by a source's `splitter` in `sources.toml`; `SPLITTERS` maps the name to it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from primarysource.pdfcorpus.models import Section

Splitter = Callable[[Sequence[str]], tuple[list[str], list[Section]]]
"""Page texts in, (lines of the joined text, sections over them) out."""


def lines_of(pages: Sequence[str]) -> tuple[list[str], list[int]]:
    """The joined lines and, for each line, the index of the page it came from."""
    lines: list[str] = []
    owner: list[int] = []
    for number, page in enumerate(pages):
        part = page.split("\n")
        lines.extend(part)
        owner.extend([number] * len(part))
    return lines, owner


def close(starts: Sequence[tuple[str, str, int]], line_count: int) -> list[Section]:
    """Flat sections from (id, heading, 1-based start line) in order: each ends where the next begins."""
    ordered = sorted(starts, key=lambda s: s[2])
    sections: list[Section] = []
    for position, (sec_id, heading, start) in enumerate(ordered):
        end = ordered[position + 1][2] - 1 if position + 1 < len(ordered) else line_count
        sections.append(Section(sec_id, heading, start, max(start, end)))
    return sections


def generic(pages: Sequence[str], offset: int = 0, prefix: str = "") -> list[tuple[str, str, int]]:
    """The shared splitter over `pages`, as (prefix + id, heading, start line + offset)."""
    from primarysource.refdocs import _numbered_sections, recover_sections, split_tail

    text = "\n".join(pages)
    lines = text.split("\n")
    found = _numbered_sections(text, len(lines))
    if found:
        found = split_tail(pages, recover_sections(lines, found))
    return [(f"{prefix}{s.id}", s.heading, s.start_line + offset) for s in found]


def unique(sec_id: str, taken: set[str], suffix: str) -> str:
    """`sec_id` if free, else `sec_id-suffix`, else numbered."""
    if sec_id not in taken:
        return sec_id
    candidate = f"{sec_id}-{suffix}" if suffix else sec_id
    count = 2
    while candidate in taken:
        candidate = f"{sec_id}-{suffix}.{count}" if suffix else f"{sec_id}.{count}"
        count += 1
    return candidate


def splitter(name: str) -> Splitter:
    from primarysource.x86docs import apm, datasheet, dmtf, intel_ds, mips, ppr, riscv, sdm, smbios

    table: dict[str, Splitter] = {
        "sdm": sdm.split,
        "apm": apm.split,
        "ppr": ppr.split,
        "smbios": smbios.split,
        "dmtf": dmtf.split,
        "mips": mips.split,
        "mips-pra": mips.split_numbered,
        "riscv": riscv.split,
        "datasheet": datasheet.split,
        "datasheet-numbered": datasheet.split_numbered,
        "intel-ds": intel_ds.split,
    }
    try:
        return table[name]
    except KeyError:
        raise KeyError(f"no splitter named {name!r}") from None


NAMES = (
    "sdm",
    "apm",
    "ppr",
    "smbios",
    "dmtf",
    "mips",
    "mips-pra",
    "riscv",
    "datasheet",
    "datasheet-numbered",
    "intel-ds",
)
RAW = frozenset({"sdm", "smbios", "datasheet"})
"""Splitters that read `pdftotext -raw` pages: the SDM's opcode tables keep each row on one line that way."""
