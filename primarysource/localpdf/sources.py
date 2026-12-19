"""Where a publisher offers a file to the public, for a collection that may fetch it (`localpdf.download`).

A `Source` is a claim by the collection's author about one publisher's public download, nothing more: the URL was
read from the publisher's own page, `hosts` are the only hosts a fetch (and any redirect) may touch, and `refusal`
is the reason a document must never be fetched (members-only drafts, a paywalled standard, a login wall). A source
with a `refusal` is listed and explained but cannot be fetched, with or without `--yes`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Source:
    """One document a collection knows how to ask a publisher for.

    `file_name` is the name the file is stored under, so it must be a name the collection's `name_file` knows.
    `url` is the publisher's public URL, or None when the collection cannot name one it has verified; the owner may
    then pass `--url` for a URL on one of `hosts`. `hosts` empty means no fetch of any URL is possible.
    """

    key: str
    file_name: str
    label: str
    hosts: tuple[str, ...] = ()
    url: str | None = None
    refusal: str = ""
    """Non-empty: why this document is never fetched, in words for the owner (it is the error text)."""
    terms_note: str = ""
    """What the publisher's page says about reuse, as the collection's author read it; shown before a download."""
