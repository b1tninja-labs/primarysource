"""Remove a store's licence stamp from text read out of the owner's PDF.

A bought PDF carries a stamp on its pages naming the buyer and the order. It is not part of the standard, and nothing
here may record or serve it. Text extraction may run the stamp's lines together or join them to the text around them,
so each is matched where it stands and only the stamp is removed. Where the stamp's characters are interleaved with
other text, the line is dropped. That cannot catch every interleaving.
"""

from __future__ import annotations

import re
from typing import Any

_STAMP = re.compile(
    r"Customer\s*:[^\n]{0,80}?Company\s*:[^\n]{0,40}?Licen[cs]e[^\n]{0,20}?(?:single|multi)"
    r"(?:[\s-]*us[^\w\n]{0,2}ers?\b\.?)?"
    r"|\d?[O0][\W\d]{0,3}r[\W\d]{0,2}d[\W\d]{0,2}e[\W\d]{0,2}r\s+No\.?\s*:\s*WS\b(?:[^\n]*?Switzerland\b\.?|[\d\s-]*(?:IMPORTANT\b[^\n]*)?$)"
    r"|\bWS-\d{4}-\d{5,}\b"
    # "Company" lost among a table's digits: the span from the name to the licence count is still whole
    r"|Customer\s*:(?:(?!pany)[^\n]){0,80}?-\s*Licen[cs]e\s*:\s*\d\s*single(?:\s+u\S*)?"
    # only the buyer's name, ending a line: after "Customer" joined to a number, or with digits inside the word
    r"|(?:(?<=\d)Customer|(?!Customer)C[\d©]{0,3}u[\d©]{0,3}s[\d©]{0,3}t[\d©]{0,3}o[\d©]{0,3}m[\d©]{0,3}e[\d©]{0,3}r[\d©]{0,3})"
    r"\s*:\s*[^\W\d_]{2,}[&-][^\W\d_]{2,}(?: [^\W\d_]+)?\.?[^\S\n]*$"
    r"|(?:\w*TANT\s*:\s*)?This\s+file\s+is\s+copyright\s+of\s+(?:ISO|IEC),\s*Geneva,\s*Switzerland\b\.?"
    r"|All\s+rights\s+reserved\s*-\s*This\s+file\s+is\s+subject\s+to\s+a\s+licen[cs]e\s+agreement"
    r"[^\n]*?(?:Tel\.?\s*:\s*\+[\d ]*\d\.?|$)"
    r"|Licensed\s+to\s[^\n]{0,160}?ISO\s+Store\s+order\s*#?\s*:\s*OP-\d+(?:\s*licen[cs]e\s*#\s*\d+)?"
    r"(?:\s*/?\s*Downloaded\s*:\s*[\d-]+)?"
    # the same stamp with its two halves on separate lines
    r"|Licensed\s+to\s[^\n]{0,80}?\([\w.+-]+@[\w.-]+\)"
    r"|ISO\s+Store\s+order\s*#?\s*:\s*OP-\d+(?:\s*licen[cs]e\s*#\s*\d+)?(?:\s*/?\s*Downloaded\s*:\s*[\d-]+)?"
    r"|Single[\s-]+user\s+licen[cs]e\s+only,\s+copying\s+and\s+networking\s+prohibited\b\.?"
    r"|^\s*copyright\s+of\s+(?:ISO|IEC),\s*Geneva,\s*Switzerland\.?\s*$",
    re.MULTILINE | re.IGNORECASE,
)
# Characters a stamp's layer leaves inside its own words.
_INVISIBLE = dict.fromkeys([0xFEFF, *range(0, 9), *range(11, 32)])
# What is left when extraction has interleaved the stamp's characters with other text: the name in it can no longer be
# cut out, so the whole line goes.
_GARBLED = re.compile(
    r"Company\s*:[^\n]{0,40}?Licen[cs]e\W*\d"
    r"|Licen[cs]e\s*:\s*\d\s*single\s+u[^\w\n]{0,2}s[^\w\n]{0,2}e"
    r"|Customer\s*:\s*(?:Order\s+No|J\w{0,3}\u00a9)"
    r"|^\W*Customer\s*:\s*\u00a9"
    r"|Order\s+No\.?\s*:\s*J?W[^\n]{0,6}\u00a9"
    r"|Compan\w{0,4}:\w*uroen"
    r"|^[^\n]{0,80}-\s*Company\s*:\s*$"
    r"|^\W*\d*\s*Customer\s*:\s*[A-Za-z]{3,}-[A-Za-z]{3,}\.?\s*$",
    re.MULTILINE,
)


def unstamp(text: str) -> str:
    """`text` without the licence stamp, and without control characters and byte-order marks. A line that was only
    the stamp is removed with it."""
    text = text.translate(_INVISIBLE)
    if not _STAMP.search(text) and not _GARBLED.search(text):
        return text
    kept: list[str] = []
    for line in text.split("\n"):
        cleaned, found = _STAMP.subn("", line)
        if _GARBLED.search(cleaned):
            continue
        if not found:
            kept.append(line)
        elif cleaned.strip():
            kept.append(" ".join(cleaned.split()))
    return "\n".join(kept)


def unstamp_extraction(raw: dict[str, Any]) -> dict[str, Any]:
    """A PDF extraction (`readers.pdf.extract`) with the stamp removed from its title and every section."""
    sections = [
        {**s, "title": unstamp(str(s["title"])), "text": unstamp(str(s["text"]))} for s in raw.get("sections", ())
    ]
    return {**raw, "title": unstamp(str(raw.get("title", ""))), "sections": sections}
