"""The `cdrom` collection: the El Torito specification and the IEEE P1281 / P1282 drafts.

Source, placement and pins (read 2026-12-05, see `docs/cdrom.md`). The three documents are third-party copies the
owner fetched into `D:\\reference\\isokit-sources` for the isokit project (URLs and digests recorded in
`isokit/docs/sources.md`); a copy of each PDF and of its `pdftotext -layout` text sits in the collection's own
`sources/` folder and is what `primarysource cdrom import` reads. No copy carries a licence: El Torito's title page
says it is available without charge for developing computer systems and CD-ROM drives, and the two IEEE texts are
unapproved drafts whose notice allows reproduction by standards participants only. None of that records a permission
to keep a copy, so the collection is **gated**: `import` refuses until the owner sets
`PRIMARYSOURCE_CDROM_ACCEPT_TERMS` (`primarysource/terms.py`), which asserts that the owner has read those notices and
accepts them for the files in their own folder. The placement is **volume**: the text stays in the user's own home
folder and never in an image or a repository.

Ids are `eltorito`, `susp` and `rrip`; sections are addressed by their **printed** numbers (`eltorito§2.1`).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from primarysource.cdrom.reader import Extractor, Layout, read_cdrom_text
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

# manifest digest (`fetch.manifest_digest`) of the six files below, as copied on 2026-12-05
SOURCES_SHA256 = "adc0718f36f64e031ecaa5700de30efefe99c1959df4509bd553f0aa55b3bfef"

PIN = Pin(
    commit=SOURCES_SHA256,
    label="2026-12-05 copies",
    date="2026-12-05",
    files_sha256=SOURCES_SHA256,
    sources=(fetch.Source("file:sources", strip=0),),
)

LICENCE = Licence(
    spdx="LicenseRef-per-document",
    redistribute="volume",
    attribution=(
        "Phoenix Technologies and IBM (El Torito); IEEE CD-ROM File System Format Working Group (P1281, P1282)"
    ),
    evidence="the notices on the title page of each document (section 0); no licence is stated by the mirrors",
)

_FOOTER = r"(?:\d{4}-\d\d-\d\d\s+This is an unapproved IEEE Standards Draft, subject to change\.\s+Page \d+)"
_BLANK = r"\(This page intentionally left blank\.?\)"
_IEEE = (
    re.compile(_FOOTER),
    re.compile(_BLANK),
    re.compile(r"IEEE P128[12],? (?:Draft )?Version 1\.12\s+Copyright .*"),
)
_ELTORITO = Layout(
    (
        re.compile(r"Version 1\.0 Copyright .* Page \d+"),
        re.compile(r"Last Page"),
        re.compile(r"\(This page intentionally left blank\)"),
    )
)
_IEEE_LAYOUT = Layout(_IEEE)


@dataclass(frozen=True, slots=True)
class Document:
    id: str
    stem: str
    title: str
    version: str
    status: str
    url: str
    pdf_sha256: str
    layout: Layout
    raw_pages: tuple[int, ...] = ()
    raw_note: str = ""
    note: str = ""


DOCUMENTS = (
    Document(
        "eltorito",
        "eltorito-1.0",
        '"El Torito" Bootable CD-ROM Format Specification, Version 1.0 (Phoenix Technologies and IBM, 1995-01-25)',
        "1.0",
        "published specification, 25 January 1995",
        "https://pdos.csail.mit.edu/6.1810/2004/readings/boot-cdrom.pdf",
        "a906b6fa2de740354ab15b4295b57f95caa330c0c7374a2740b388788d7b04be",
        _ELTORITO,
        note="the layouts of the catalog entries (Figures 2 to 7) follow section 2.5 and are blocks of section 2.5",
        raw_pages=(11,),
        raw_note=(
            "Figures 5 and 6 (printed page 11) were read from `pdftotext -raw`: the layout extraction attached the "
            "descriptions of byte 0 and byte 1 to the wrong rows, and columns are single-spaced there"
        ),
    ),
    Document(
        "susp",
        "susp-1.12-p1281",
        "IEEE P1281 System Use Sharing Protocol, Draft Standard Version 1.12 (unapproved draft, adopted 1994-07-08)",
        "1.12",
        "unapproved IEEE draft standard, adopted by the working group 1994-07-08",
        "https://discmaster.textfiles.com/file/4674/Amiga-CD%201997%20%235-6.iso/demos&programme/makecd_2.1/doc/"
        "development/ieee_p1281.ps/ieee_p1281.pdf",
        "5b1c5636f264eb7a71f4af4a1523f322f717b282e06ff78289e753e931e39f8b",
        _IEEE_LAYOUT,
    ),
    Document(
        "rrip",
        "rrip-1.12",
        "IEEE P1282 Rock Ridge Interchange Protocol, Draft Standard Version 1.12 (unapproved draft, 1994)",
        "1.12",
        "unapproved IEEE draft standard, version 1.12 (page footers dated 1994-08-07)",
        "https://people.freebsd.org/~emaste/rrip112.pdf",
        "4af958809aecc938ae0d4ac51c1afdb6ac4b6c9359b6bb207acae88c58a29ad6",
        _IEEE_LAYOUT,
    ),
)

_STEMS = "|".join(re.escape(d.stem) for d in DOCUMENTS)
INCLUDE = matching(rf"(?:{_STEMS})\.(?:pdf|txt)")


def pdftotext_raw(pdf: bytes | None, page: int) -> str | None:
    """One page of the PDF as `pdftotext -raw` (content-stream order) prints it, or None when the tool is absent
    or fails. The PDF goes through a temporary file outside the repository."""
    exe = shutil.which("pdftotext")
    if exe is None or pdf is None:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "in.pdf"
        path.write_bytes(pdf)
        done = subprocess.run(  # noqa: S603
            [exe, "-f", str(page), "-l", str(page), "-raw", str(path), "-"], capture_output=True, check=False
        )
    return done.stdout.decode("cp1252", errors="replace") if done.returncode == 0 else None


def _spread(raw: str) -> str:
    """A raw page has no blank lines: set each `Offset Type` header and each `Figure n` caption apart, as the layout
    text does, so that the reader sees one figure per unit."""
    out: list[str] = []
    for line in raw.splitlines():
        if re.match(r"\s*Offset\s+Type", line) and out and out[-1].strip():
            out.append("")
        out.append(line)
        if re.match(r"\s*Figure\s+\d+", line):
            out.append("")
    return "\n".join(out)


def build_documents(files: Mapping[str, bytes], pin: Pin, extract: Extractor = pdftotext_raw) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for entry in DOCUMENTS:
        text, pdf = files.get(f"{entry.stem}.txt"), files.get(f"{entry.stem}.pdf")
        if text is None:
            skipped["document missing"] += 1
            continue
        replace: dict[int, str] = {}
        notes: list[str] = []
        for page in entry.raw_pages:
            raw = extract(pdf, page) if pdf is not None else None
            if raw is None:
                notes.append(
                    f"pdftotext was not available at import, so the layout text of page {page} is used as it is; "
                    "the rows of Figures 5 and 6 may be misaligned (import again with pdftotext on PATH)"
                )
            else:
                replace[page] = _spread(raw)
        doc = read_cdrom_text(text, entry.id, entry.title, entry.layout, replace)
        meta = {
            "path": f"sources/{entry.stem}.txt",
            "version": entry.version,
            "status": entry.status,
            "source_url": entry.url,
            "pdf_sha256": entry.pdf_sha256,
            "licence": "no licence stated by the mirror; see the notice in section 0",
        }
        extra = (*((entry.note,) if entry.note else ()), *((entry.raw_note,) if replace else ()))
        docs.append(Doc(doc.id, doc.title, doc.unit, doc.sections, meta, (*doc.warnings, *extra, *notes)))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="cdrom",
    title="CD-ROM format documents (El Torito, SUSP, Rock Ridge)",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="docs",
            title="the El Torito 1.0 specification and the IEEE P1281 and P1282 drafts, from the user's own copies",
            pins=(PIN,),
            include=INCLUDE,
            build=build_documents,
        ),
    ),
    gated_trees=frozenset({"docs"}),
    publisher="Phoenix Technologies and IBM (El Torito) and the IEEE (P1281, P1282)",
    instructions=(
        "CD-ROM format documents from the user's own copies: eltorito (the El Torito Bootable CD-ROM Format "
        "Specification 1.0), susp (IEEE P1281 System Use Sharing Protocol 1.12, a draft) and rrip (IEEE P1282 Rock "
        "Ridge Interchange Protocol 1.12, a draft). The IEEE texts are unapproved drafts: check the title before "
        "quoting. Joliet is not here. Loop: cdrom_search('<words>') -> cdrom_outline('rrip') -> cdrom_read('<ref>'). "
        "Sections are cited by their printed numbers ('eltorito§2.1', 'susp§5.1', 'rrip§4.1.1'). Field layouts "
        "and figures come back verbatim as one block; the byte-position lists of P1281 and P1282 are prose "
        '([n] "BP a to b - Name"), and their schematic figures lost their box lines in the extraction.'
    ),
    example_refs=("cdrom:eltorito§2.1", "cdrom:susp§5.1", "cdrom:rrip§4.1.1"),
)
