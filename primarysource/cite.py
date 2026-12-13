"""The cite skeleton: one citation record and the styles every collection prints it in.

A collection knows its own document ids, sections and URLs; the shape of the line it hands back is the same
everywhere: a label, a section, a title with its date and status, a link, a note, and the hash of the exact span.
`Citation` carries those fields and the functions here print them, so a collection builds the record and does not
re-implement the layout. Nothing here reads a document.
"""

from __future__ import annotations

from dataclasses import dataclass

from .errors import LibError

STYLES = ("verbose", "short", "markdown", "comment")


@dataclass(frozen=True)
class Citation:
    """What a citation says. `lines` is an inclusive (first, last) line range; `current` False means superseded."""

    label: str
    section: str = ""
    section_title: str = ""
    lines: tuple[int, int] | None = None
    title: str = ""
    date: str = ""
    status: str = ""
    current: bool = True
    successor: str = ""
    relations: str = ""
    """Later documents that change part of a current one (`updated by RFC9598`), printed after the state."""
    url: str = ""
    note: str = ""
    span: str = ""

    def __post_init__(self) -> None:
        if not self.label:
            raise LibError("a citation needs a label", "pass the document's human spelling, e.g. 'RFC 2616'")
        if self.lines is not None and self.lines[0] > self.lines[1]:
            raise LibError(f"line range {self.lines[0]}-{self.lines[1]} is backwards", "give (first, last)")


def locator(cite: Citation) -> str:
    """`RFC 9110 §9.3.1 "GET" lines 10-20`: the label, then whichever of section and lines are known."""
    out = cite.label
    if cite.section:
        out += f" §{cite.section}"
        if cite.section_title:
            out += f' "{cite.section_title}"'
    if cite.lines:
        out += f" lines {cite.lines[0]}-{cite.lines[1]}"
    return out


def state(cite: Citation) -> str:
    said = "current" if cite.current else f"OBSOLETE by {cite.successor or 'unknown'}"
    return f"{said} | {cite.relations}" if cite.relations else said


def short(cite: Citation) -> str:
    return locator(cite)


def markdown(cite: Citation) -> str:
    return f"[{locator(cite)}]({cite.url})"


def verbose(cite: Citation) -> str:
    """Two lines: what is cited and its state, then the link, the note and the span hash. A superseded document
    gets a third, `WARNING:`, naming its successor."""
    meta = ", ".join(part for part in (cite.date, cite.status, state(cite)) if part)
    head = f"{locator(cite)} — {cite.title} ({meta})"
    tail = " | ".join(part for part in (cite.url, cite.note, f"span {cite.span}" if cite.span else "") if part)
    out = f"{head}\n{tail}" if tail else head
    if not cite.current:
        out += f"\nWARNING: {cite.label} is obsolete" + (f"; cite {cite.successor} instead" if cite.successor else "")
    return out


def comment(cite: Citation) -> str:
    """The verbose form as `#` comment lines, ready to paste above code (a warning line stays a comment)."""
    return "\n".join(f"# {line}" if line else "#" for line in verbose(cite).split("\n"))


def render_citation(cite: Citation, style: str = "verbose") -> str:
    """The citation in one of STYLES. An unknown style is an error naming the choices."""
    printers = {"verbose": verbose, "short": short, "markdown": markdown, "comment": comment}
    if style not in printers:
        raise LibError(f"unknown citation style {style!r}", f"use one of: {', '.join(STYLES)}")
    return printers[style](cite)
