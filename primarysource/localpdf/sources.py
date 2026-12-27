"""Where a publisher offers a file to the public, for a collection that may fetch it (`localpdf.download`).

A `Source` is a claim by the collection's author about one publisher's public download, nothing more: the URL was
read from the publisher's own page, `hosts` are the only hosts a fetch (and any redirect) may touch, and `refusal`
is the reason a document must never be fetched (members-only drafts, a paywalled standard, a login wall). A source
with a `refusal` is listed and explained but cannot be fetched, with or without `--yes`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GuestForm:
    """A publisher's own guest-access form, completed by the owner's details and the owner's agreement.

    The tool never invents a person: every value in `personal` comes from the environment variable named beside it,
    a required one that is unset is an error naming the variable, and the checkbox is ticked only when `agree_env`
    says yes. `marker` is text of the form page, so a different page is never mistaken for it. `notice_url` is the
    agreement the owner accepts by setting `agree_env`.
    """

    action: str
    marker: str
    fixed: tuple[tuple[str, str], ...]
    """Hidden fields; `{file}` is replaced by the source's file name."""
    personal: tuple[tuple[str, str, bool], ...]
    """(form field, environment variable, required)."""
    agree_field: str
    agree_env: str
    notice_url: str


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
    max_bytes: int | None = None
    """Set only for a publisher that sends the file with no length: the preview says so, and more than this many bytes
    is refused. None (the default) means a missing size refuses the fetch."""
    form: GuestForm | None = None
    """The guest-access form the publisher puts in front of the file, when it has one and allows guests."""
    terms_note: str = ""
    """What the publisher's page says about reuse, as the collection's author read it; shown before a download."""
