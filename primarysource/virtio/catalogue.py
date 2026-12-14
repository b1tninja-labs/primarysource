"""The documents this collection knows how to fetch: a fixed table, not a scraped listing: the OASIS
specification, QEMU's protocol and device notes, and the virtio-fs project's design document.

OASIS publishes each stage of a specification at a stable address (`.../v1.2/cs01/virtio-v1.2-cs01.html`), so the
catalogue is the list of those addresses. A new version is one more `Entry`. Every `Entry` was read on the date in
`RETRIEVED`, or on the later one it passes as `retrieved`: its title page, its status and its notice. Nothing here
is fetched until `primarysource virtio fetch`.
"""

from __future__ import annotations

from dataclasses import dataclass

from primarysource.errors import LibError

HOSTS = ("docs.oasis-open.org", "www.qemu.org", "virtio-fs.gitlab.io")
RETRIEVED = "2026-12-05"

OASIS_TERMS = (
    "OASIS notice: the document and translations may be copied and furnished to others, and derivative works that "
    "comment on or explain it may be prepared, copied, published and distributed in whole or in part without "
    "restriction, provided the copyright notice and the notice section are included; the document itself may not be "
    "modified. IPR: Non-Assertion Mode (1.1 and later); 1.0 refers to the TC's IPR page. Nothing forbids a local, "
    "read-only copy and index; the text is kept out of this repository and out of every wheel regardless."
)
QEMU_TERMS = "QEMU and its manual are released under the GNU General Public License, version 2 (the page's footer)."
VIRTIO_FS_TERMS = (
    "The virtio-fs website is published under Creative Commons Attribution-ShareAlike 4.0 International (the page's "
    "footer)."
)

OASIS = "OASIS"
QEMU = "QEMU"
VIRTIO_FS = "virtio-fs"
TERMS = {OASIS: OASIS_TERMS, QEMU: QEMU_TERMS, VIRTIO_FS: VIRTIO_FS_TERMS}

COMMITTEE_SPEC = "committee-specification"
COMMITTEE_DRAFT = "committee-specification-draft"
SNAPSHOT = "snapshot"
DESIGN = "design-document"

STATUS_NOTE = {
    COMMITTEE_SPEC: "approved by the OASIS VIRTIO TC as a Committee Specification",
    COMMITTEE_DRAFT: "a Committee Specification Draft: not approved (no approved 1.3 found at OASIS on 2026-12-05)",
    SNAPSHOT: "a snapshot of the QEMU documentation tree, which changes with every QEMU release",
    DESIGN: "a design document of the virtio-fs project: not a specification, and it changes with no version number",
}


@dataclass(frozen=True, slots=True)
class Entry:
    doc_id: str
    family: str
    title: str
    version: str
    stage: str
    status: str
    published: str
    publisher: str
    url: str
    cite_name: str

    @property
    def approved(self) -> bool:
        return self.status == COMMITTEE_SPEC

    @property
    def terms(self) -> str:
        return TERMS[self.publisher]

    @property
    def dated(self) -> bool:
        """True for a page with no published version, which is cited by the day it was retrieved."""
        return self.status in (SNAPSHOT, DESIGN)

    def cite(self, retrieved: str) -> str:
        """The document's citation name; `retrieved` is the install record's timestamp."""
        return f"{self.cite_name} of {retrieved[:10]}" if self.dated else self.cite_name


def _oasis(version: str, stage: str, status: str, published: str) -> Entry:
    name = f"virtio-v{version}-{stage}"
    label = {"cs": "Committee Specification", "csd": "Committee Specification Draft"}[stage.rstrip("0123456789")]
    return Entry(
        f"virtio-{version}",
        "virtio",
        f"Virtual I/O Device (VIRTIO) Version {version}",
        version,
        stage,
        status,
        published,
        OASIS,
        f"https://docs.oasis-open.org/virtio/virtio/v{version}/{stage}/{name}.html",
        f"OASIS, Virtual I/O Device (VIRTIO) Version {version}, {label} {stage[-2:]}, {published}",
    )


def _qemu(doc_id: str, title: str, *, directory: str = "interop", retrieved: str = RETRIEVED) -> Entry:
    return Entry(
        doc_id,
        doc_id,
        title,
        "master",
        "snapshot",
        SNAPSHOT,
        retrieved,
        QEMU,
        f"https://www.qemu.org/docs/master/{directory}/{doc_id}.html",
        f"QEMU project, {title}, documentation snapshot",
    )


def _virtio_fs(doc_id: str, title: str, page: str, *, retrieved: str) -> Entry:
    return Entry(
        doc_id,
        doc_id,
        title,
        "live",
        "design",
        DESIGN,
        retrieved,
        VIRTIO_FS,
        f"https://virtio-fs.gitlab.io/{page}.html",
        f"virtio-fs project, {title}, page snapshot",
    )


CATALOGUE: tuple[Entry, ...] = (
    _oasis("1.0", "cs04", COMMITTEE_SPEC, "3 March 2016"),
    _oasis("1.1", "cs01", COMMITTEE_SPEC, "11 April 2019"),
    _oasis("1.2", "cs01", COMMITTEE_SPEC, "1 July 2022"),
    _oasis("1.3", "csd01", COMMITTEE_DRAFT, "6 October 2023"),
    _oasis("1.4", "cs01", COMMITTEE_SPEC, "8 April 2026"),
    _qemu("vhost-user", "Vhost-user Protocol"),
    _qemu("vhost-user-gpu", "Vhost-user-gpu Protocol"),
    _qemu("virtio-balloon-stats", "Virtio balloon memory statistics", retrieved="2026-12-13"),
    _qemu("pci-ids", "PCI IDs for QEMU", directory="specs", retrieved="2026-12-13"),
    _virtio_fs("virtio-fs-design", "Virtiofs Design Document", "design", retrieved="2026-12-13"),
)


def by_id(doc_id: str) -> Entry:
    for entry in CATALOGUE:
        if entry.doc_id == doc_id:
            return entry
    raise LibError(
        f"unknown virtio document {doc_id!r}",
        "ids are " + ", ".join(e.doc_id for e in CATALOGUE),
        "primarysource virtio list",
    )


def newest_approved(doc_ids: list[str]) -> str | None:
    """The highest approved `virtio-<version>` among `doc_ids`, or None."""
    found = [e for e in CATALOGUE if e.doc_id in doc_ids and e.family == "virtio" and e.approved]
    return max(found, key=lambda e: tuple(int(p) for p in e.version.split("."))).doc_id if found else None
