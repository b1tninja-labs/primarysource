"""How the iso collection recognises an ISO publication in a supplied PDF (`registry.Collection.identify`).

An ISO cover prints `Reference number` and then the designation (`ISO/IEC 7816-3:2006(E)`), and every later page
repeats the designation as a running header, so the cover and the header outweigh whatever the file is called.
The PDF's title metadata is often useless (`Microsoft Word - C038770e.doc`) and is only one piece of evidence.
"""

from __future__ import annotations

import re

from primarysource.identify import Candidate, Probe, candidates, points
from primarysource.iso.designation import _PATTERN, Designation, _from_match
from primarysource.iso.stamp import unstamp

_REFERENCE = re.compile(r"Reference\s+number\s+(?P<designation>ISO\S*(?:\s+\S+){0,3})", re.IGNORECASE)
REFERENCE_POINTS = 3


def _label(match: re.Match[str]) -> str | None:
    return _from_match(match).label


def designation_of(label: str) -> Designation:
    match = _PATTERN.fullmatch(label)
    if match is None:  # every label this module produces parses; a foreign one is a bug
        raise ValueError(label)
    return _from_match(match)


_EDITION = re.compile(r"\bedition\b", re.IGNORECASE)
# A cover's date line, to the month or the day. A scan reads some 1s as `l` or `I`: `1992-l O-l 5`.
_DATE = re.compile(r"\d{4}(?:\s?-\s?[0-9OIl](?:\s?[0-9OIl])?){1,2}")
# Where an English title ends: the reference line, the French title (which a scan may strip of its accents), a notice.
_STOP = re.compile(
    r"Reference\s+number|\bPartie\b|\bTechnologies\s+de\s|\bInformatique\b|Please\s+share\s+your\s+feedback"
    r"|[àâçéèêëîïôûùüÿœ]"
)
_BANNER = re.compile(r"^(?:©.*|INTERNATIONAL(?:\s+STANDARD)?|STANDARD|ISO(?:/IEC)?|\d+(?:-\d+)*)$", re.IGNORECASE)
_JUNK_TITLE = re.compile(r"^\s*$|^(?:Microsoft Word|untitled)|\.(?:docx?|pdf|indd|fm)\b", re.IGNORECASE)
_LETTER = re.compile(r"[A-Za-z]")
# `ISO/IEC TC /SC  N `: a committee document number template left in the metadata.
_COMMITTEE = re.compile(r"ISO(?:/IEC)?\s+(?:J?TC)\s*\d*\s*/\s*SC\s*\d*\s*(?:WG\s*\d*\s*)?N\s*\d*", re.IGNORECASE)


def _title_lines(lines: list[str]) -> list[str]:
    """English title lines after the edition line: skip a date, stop at the French title."""
    title: list[str] = []
    for line in lines:
        if _DATE.fullmatch(line):
            continue
        if _STOP.search(line):
            break
        title.append(line)
    return title


def _title_above(lines: list[str]) -> list[str]:
    """English title lines above the edition line.

    They end at the French title. A standard banner (`INTERNATIONAL STANDARD`, `ISO`, the number) after some
    other text means that text is a running header, not the title, so the result is empty."""
    title: list[str] = []
    for line in lines:
        if _DATE.fullmatch(line) or _BANNER.match(line):
            if title:
                return []
            continue
        if _STOP.search(line):
            return title
        title.append(line)
    return title


def cover_title(probe: Probe) -> str:
    """The English title printed on an ISO cover.

    Most covers print it after the edition line. Some print it above that line, with the French title and then
    `INTERNATIONAL STANDARD` between the title and the edition. Empty when the cover does not have that shape."""
    if not probe.pages:
        return ""
    lines = [" ".join(line.split()) for line in unstamp(probe.pages[0]).splitlines() if line.strip()]
    edition = next((i for i, line in enumerate(lines) if _EDITION.search(line)), None)
    if edition is None:
        return ""
    after = _title_lines(lines[edition + 1 :])
    if after:
        return " ".join(after)
    return " ".join(_title_above(lines[:edition]))


def useful_title(title: str, designation: str) -> bool:
    """False for title metadata that names a file or a word processor (`Microsoft Word - C038770e.doc`), that is
    only a designation or a committee's blank document number, that carries the buyer's licence stamp, or that has
    no letters (a byte-order mark stored as the title)."""
    text = " ".join(title.replace("\ufeff", "").split())
    if not _LETTER.search(text) or _JUNK_TITLE.search(text) or unstamp(text) != text:
        return False
    return text != designation and not _PATTERN.fullmatch(text) and not _COMMITTEE.fullmatch(text)


def _merge(found: list[Candidate]) -> list[Candidate]:
    """One candidate per document: `ISO 7816-3:2006` from a file name and `ISO/IEC 7816-3:2006` from the cover
    are the same document (`7816-3@2006`), spelled by the surest evidence, with the evidence pooled."""
    by_doc: dict[str, list[Candidate]] = {}
    for candidate in found:
        by_doc.setdefault(designation_of(candidate.designation).doc, []).append(candidate)
    merged: list[Candidate] = []
    for group in by_doc.values():
        best = max(group, key=lambda c: c.score)
        evidence = tuple(dict.fromkeys(e for c in group for e in c.evidence))
        merged.append(Candidate(best.collection, best.designation, points(evidence), evidence, best.command))
    return merged


def identify(probe: Probe) -> list[Candidate]:
    """ISO designations in the probe, the cover's `Reference number` line counting 3 more."""

    def command(label: str) -> str:
        where = f'"{probe.path}"' if probe.path is not None else f'"{probe.name}"'
        return f'primarysource iso import {where} --designation "{label}"'

    found = _merge(candidates(probe, "iso", _PATTERN, _label, command))
    if not probe.pages:
        return found
    referenced = set()
    for match in _REFERENCE.finditer(probe.pages[0]):
        inner = _PATTERN.search(match["designation"])
        if inner is not None:
            referenced.add(_from_match(inner).label)
    out: list[Candidate] = []
    for candidate in found:
        if candidate.designation in referenced:
            candidate = Candidate(
                candidate.collection,
                candidate.designation,
                candidate.score + REFERENCE_POINTS,
                ("cover reference number", *candidate.evidence),
                candidate.command,
            )
        out.append(candidate)
    return out
