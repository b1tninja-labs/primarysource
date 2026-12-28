"""The `libyal` collection: the format documentation of the libyal libraries, each a pinned tree of one repository.

One tree per repository (`libfsntfs`, `libewf`, ...), each at a full commit with every document listed by path, size
and git blob sha1. The lists were read from the GitHub git-tree API on 2026-12-25 (`gh api
repos/libyal/<r>/git/trees/<commit>?recursive=1`); they are in `data.py`, generated, and `docs/libyal.md` says how.
What is fetched is checked against that list before anything is parsed: a file whose size or blob sha1 differs
from the pin, or a file missing, refuses the import.

Every listed file is a document of Joachim Metz (with Omar Choudary for FVDE) whose own header, read at the pinned
commit, says GNU Free Documentation License 1.3 or any later version, with no Invariant Sections, no Front-Cover
Texts and no Back-Cover Texts. A file whose header was not read is not listed. The GFDL asks that the copyright
notice and licence text are kept: each document carries both in its own text (the licence is embedded in the file),
and the per-file notice is in every citation. The libraries' source is LGPL and is not here.

Deliberately not here: the Keramics book (documentation licence undetermined), the libraries' source and the
documentation of repositories whose headers were not read.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from primarysource.errors import LibError
from primarysource.libyal.data import DATA
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.asciidoc import read_asciidoc
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, pin_files

NAME = "libyal"
RAW_HOST = "raw.githubusercontent.com"
ARCHIVE_HOST = "codeload.github.com"
SPDX = "GFDL-1.3-or-later"

SLUGS = {
    "New Technologies File System (NTFS)": "ntfs",
    "Expert Witness Compression Format (EWF)": "ewf",
    "Expert Witness Compression Format 2 (EWF2)": "ewf2",
    "Virtual Hard Disk (VHD) image format": "vhd",
    "Virtual Hard Disk version 2 (VHDX) image format": "vhdx",
    "FileVault Drive Encryption (FVDE)": "fvde",
    "VMWare Virtual Disk Format (VMDK)": "vmdk",
    "QEMU Copy-On-Write file format": "qcow",
    "BitLocker Drive Encryption (BDE) format": "bde",
    "Mac OS disk image types": "modi",
    "Apple File System (APFS)": "apfs",
    "Extended File System (EXT)": "ext",
    "File Allocation Table (FAT) format": "fat",
    "Linux Unified Key Setup (LUKS) Disk Encryption format": "luks",
    "Logical Volume Manager (LVM) format": "lvm",
}
"""The file stem to the short name that is the document id (a space or a bracket in a ref is awkward)."""


@dataclass(frozen=True, slots=True)
class FileEntry:
    """One pinned file: its path in the repository, its size, its git blob sha1 (`git hash-object`) and the
    copyright line of its header (what the GFDL asks to keep)."""

    path: str
    size: int
    blob: str
    notice: str = ""


@dataclass(frozen=True, slots=True)
class TreeLicence:
    """What a tree's text is licensed under and where that was read. `credit_required` is true when the licence
    makes keeping the notice a condition of redistribution."""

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

    def credit(self, path: str | None = None) -> str:
        """The attribution a copy must carry: the file's own copyright line (when `path` is given and known), the
        material, the holder, and where it was retrieved from (the credit carried by every citation)."""
        notice = next((f.notice for f in self.files if f.path == path and f.notice), "")
        lead = f"{notice}; " if notice else ""
        return (
            f"{lead}{self.material}, {self.holder}; retrieved from {self.source} at {self.label} ({self.commit[:12]})"
        )

    def base_url(self) -> str:
        if self.route == "archive":
            return f"https://{ARCHIVE_HOST}/{self.repo}/tar.gz/{self.commit}"
        return f"https://{RAW_HOST}/{self.repo}/{self.commit}/"


_TITLES = {
    "libfsntfs": ("NTFS", "the New Technologies File System"),
    "libewf": ("EWF", "the Expert Witness Compression Format, versions 1 and 2"),
    "libvhdi": ("VHD and VHDX", "the Virtual Hard Disk image formats"),
    "libfvde": ("FVDE", "FileVault Drive Encryption"),
    "libvmdk": ("VMDK", "the VMware Virtual Disk Format"),
    "libqcow": ("QCOW", "the QEMU Copy-On-Write format"),
    "libbde": ("BDE", "BitLocker Drive Encryption"),
    "libmodi": ("MODI", "the Mac OS disk image types (UDIF and others)"),
    "libfsapfs": ("APFS", "the Apple File System"),
    "libfsext": ("EXT", "the Extended File System"),
    "libfsfat": ("FAT", "the File Allocation Table format"),
    "libluksde": ("LUKS", "the Linux Unified Key Setup disk encryption format"),
    "libvslvm": ("LVM", "the Logical Volume Manager format"),
}

_EVIDENCE = (
    "the header of each listed document at the pinned commit (read 2026-12-25): GNU Free Documentation License "
    "1.3 or any later version, with no Invariant Sections, no Front-Cover Texts and no Back-Cover Texts"
)
_NOTE = "the repository's COPYING files are the GPL and LGPL of the library source, which is not served"


def _trees() -> dict[str, TreeInfo]:
    found: dict[str, TreeInfo] = {}
    for name, (repo, commit, date, files) in DATA.items():
        short, what = _TITLES[name]
        found[name] = TreeInfo(
            name,
            f"{short}: {what}",
            f"{name} documentation ({short} format)",
            "Joachim Metz and the libyal contributors",
            repo,
            commit,
            date,
            date,
            "raw",
            tuple(FileEntry(*f) for f in files),
            TreeLicence(SPDX, _EVIDENCE, True, _NOTE),
        )
    return found


TREES: dict[str, TreeInfo] = _trees()

LICENCE = Licence(
    spdx=SPDX,
    redistribute="layer",
    attribution="every document is GNU Free Documentation License 1.3 or later, no Invariant, Front-Cover or "
    "Back-Cover Texts; its copyright notice and the licence text are kept, and each citation carries the notice",
    evidence="the header of each listed document, recorded per tree in libyal_status",
)


def doc_id(tree: str, path: str) -> str:
    """`<tree>/<short name>`: `libfsntfs/ntfs`, `libewf/ewf2`. A path outside the table keeps its stem."""
    stem = path.rsplit("/", 1)[-1].removesuffix(".asciidoc")
    return f"{tree}/{SLUGS.get(stem, stem)}"


def make_build(info: TreeInfo) -> Callable[[Mapping[str, bytes], Pin], Build]:
    """The build of one tree: every pinned file becomes a document, carrying its source path, licence and credit."""

    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        docs: list[Doc] = []
        for entry in info.files:
            if entry.path not in files:
                raise LibError(
                    f"{entry.path} is not in the fetched files", "the import verifies this; report the tree"
                )
            doc = read_asciidoc(files[entry.path], doc_id(info.name, entry.path))
            docs.append(
                doc.with_meta(
                    path=entry.path,
                    tree=info.name,
                    licence=info.licence.spdx,
                    credit=info.credit(entry.path),
                    blob=entry.blob,
                )
            )
        return Build(tuple(docs), {}, {})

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
    "The format documentation of the libyal libraries from the user's imported copies: NTFS (libfsntfs), EWF and "
    "EWF2 (libewf), VHD and VHDX (libvhdi), FVDE, VMDK, QCOW, BDE, MODI (Mac OS disk images), APFS, EXT, FAT, LUKS "
    "and LVM. Loop: libyal_search('<words>') or libyal_docs('libewf') -> libyal_outline('<doc>') -> "
    "libyal_read('<ref>'). A document id is '<repository>/<short name>' (libfsntfs/ntfs, libewf/ewf2, "
    "libvhdi/vhdx). Every result names the commit read: these are pinned repository heads, not releases. Each "
    "document is under the GNU Free Documentation License 1.3 or later with no Invariant, Front-Cover or "
    "Back-Cover Texts, and its copyright notice is in every cite: line. If nothing is imported the error says how."
)

EXAMPLE_REFS = (
    "libyal:libfsntfs/ntfs",
    "libyal:libewf/ewf2",
    "libyal:libvhdi/vhdx",
    "libyal:libmodi/modi",
)


def build_spec(infos: Mapping[str, TreeInfo]) -> Spec:
    """The `Spec` over `infos`; tests pass invented trees, the collection passes `TREES`."""
    return Spec(
        name=NAME,
        title="libyal format documentation",
        licence=LICENCE,
        trees=tuple(tree_spec(i) for i in infos.values()),
        instructions=INSTRUCTIONS,
        example_refs=EXAMPLE_REFS,
    )


SPEC = build_spec(TREES)
