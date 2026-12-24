"""The documents this collection reads. A fixed list; metadata only, never text.

A `manual` whose `follow` is set is a texinfo index node: `sync` also fetches the pages it links to in the same
directory whose file names start with that prefix, one level deep and at most `MAX_CHILDREN` of them. The URLs
were given by the owner on 2026-12-23 and have not been opened: `sync` reports one that does not open, and what
the index pages link to is unknown until then. No title here states a version the file has not been seen to show.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from primarysource.errors import LibError

DOC = r"[a-z0-9]+(?:-[a-z0-9]+)*"
SECTION = r"[^#¶:§\s][^#¶:§]*"
DOC_ID = re.compile(DOC)
HOSTS = ("gnupg.org",)
MANUALS = "https://gnupg.org/documentation/manuals/"
KINDS = ("specification", "manual")
MAX_CHILDREN = 40


@dataclass(frozen=True, slots=True)
class Page:
    id: str
    title: str
    url: str
    kind: str
    fmt: str = "html"
    """`html` or `pdf`."""
    follow: str = ""
    """The file-name prefix of the sibling pages this index links to; "" for a page that is read alone."""

    @property
    def host(self) -> str:
        return self.url.split("/")[2]


PAGES: tuple[Page, ...] = (
    Page(
        "openpgp-card",
        "OpenPGP smart card application",
        "https://gnupg.org/ftp/specs/OpenPGP-smart-card-application-3.4.pdf",
        "specification",
        "pdf",
    ),
    Page(
        "agent-protocol",
        "gpg-agent's Assuan protocol",
        MANUALS + "gnupg-devel/Agent-Protocol.html",
        "manual",
        follow="Agent-",
    ),
    Page(
        "scdaemon-protocol",
        "scdaemon's Assuan protocol",
        MANUALS + "gnupg-devel/Scdaemon-Protocol.html",
        "manual",
        follow="Scdaemon-",
    ),
    Page("assuan", "The Assuan manual", MANUALS + "assuan.pdf", "manual", "pdf"),
)

TERMS = (
    "No licence or website terms were read for these documents when this collection was written, so none is "
    "stated here. Read them before the first sync. The corpus stays on the reader's disk."
)


def page(doc_id: str) -> Page:
    for candidate in PAGES:
        if candidate.id == doc_id:
            return candidate
    raise LibError(f"no GnuPG document {doc_id!r} in the catalogue", "gnupg_docs lists the ids")


def check() -> None:
    """The catalogue is code, so a mistake in it is a packaging bug: ids unique and well formed, hosts allowed."""
    seen: set[str] = set()
    for item in PAGES:
        if not DOC_ID.fullmatch(item.id) or item.id in seen:
            raise ValueError(f"bad or duplicate document id {item.id!r}")
        seen.add(item.id)
        if item.kind not in KINDS or item.fmt not in ("html", "pdf") or item.host not in HOSTS:
            raise ValueError(f"document {item.id!r}: kind, format or host not allowed")
        if not item.url.startswith("https://") or (item.follow and item.fmt != "html"):
            raise ValueError(f"document {item.id!r}: not https, or follows links from a file that is not html")
