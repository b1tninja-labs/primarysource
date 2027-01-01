"""A reader for the documentation kept in a C header: each comment that starts at column 0 and the code under it.

A section is one such comment and the declarations that follow it up to the next, titled by the comment's HeaderDoc
tag (`@function NAME`, `@typedef`, `@enum`, ...) or else by the first name declared. A comment with no declaration
under it joins the first section if none came before it (a header's overview), else the section
that follows it. The comment's paragraphs are blocks and the code is one fenced block. A licence
comment (it names a licence and declares nothing) is left out. Nothing is preprocessed: guards are
dropped, except in code with an `#else`, whose branches would contradict each other without them.
"""

from __future__ import annotations

import re

from primarysource.errors import LibError
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import Builder, decode

_COMMENT = re.compile(r"^/\*(.*?)\*/", re.DOTALL | re.MULTILINE)
_TAG = re.compile(r"@(header|function|typedef|enum|constant|const|struct|define)\s+([\w:]+)")
_FN = re.compile(r"[\\@]fn\b.*?([A-Za-z_]\w*)\s*\(")
_LICENCE = re.compile(r"LICENSE_HEADER|Public Source License|Copyright \(c\)")
_DEFINE = re.compile(r"^#define\s+(k\w+)", re.MULTILINE)
_TYPE = re.compile(r"^typedef\s.*?\b(\w+)\s*(?:\)\s*)?[{;]", re.MULTILINE)
_CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
_SKIP_CALL = frozenset({"if", "for", "while", "switch", "return", "sizeof", "typeof", "alignof", "static_assert"})
_NOISE = re.compile(r"^(#\s*include\b.*|__BEGIN_DECLS|__END_DECLS|CF_\w+)$")
_GUARD = re.compile(r"^#\s*(if|ifdef|ifndef|endif|else|elif)\b")
_BRANCH = re.compile(r"^#\s*(else|elif)\b", re.MULTILINE)
_ENUM = re.compile(r"@enum[ \t]+([^@\n]+)")


def _paragraphs(comment: str) -> list[str]:
    lines = [re.sub(r"^\s*\*( |$)", "", line).rstrip() for line in comment.lstrip("!*").split("\n")]
    blocks: list[str] = []
    current: list[str] = []
    for line in [*lines, ""]:
        if line.strip():
            current.append(line.strip())
        elif current:
            blocks.append(" ".join(current))
            current = []
    return blocks


def _balanced(lines: list[str]) -> list[str]:
    """`lines` keeping the guards of each `#if` that is closed in them, and no other: a comment inside a branch cuts
    the branch in two, and a lone `#else` or `#endif` says nothing."""
    open_at: list[int] = []
    drop: set[int] = set()
    for index, line in enumerate(lines):
        word = _GUARD.match(line.strip())
        if not word:
            continue
        if word[1].startswith("if"):
            open_at.append(index)
        elif not open_at:
            drop.add(index)
        elif word[1] == "endif":
            open_at.pop()
    drop.update(open_at)
    return [line for index, line in enumerate(lines) if index not in drop]


def _declarations(code: str) -> str:
    """`code` without guards and includes; empty when nothing is declared."""
    lines = [line.rstrip() for line in code.split("\n") if not _NOISE.match(line.strip())]
    kept = _balanced(lines) if _BRANCH.search(code) else [line for line in lines if not _GUARD.match(line.strip())]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip("\n")
    if all(line.strip().startswith("#define _") or not line.strip() for line in kept):
        return ""
    return text


def _title(comment: str, code: str) -> str:
    tag = _TAG.search(comment)
    if tag and tag[1] == "enum" and (named := _ENUM.search(comment)):
        return " ".join(named[1].split()).removesuffix("*/").strip()  # `@enum Policy Value Constants`
    if tag:
        return tag[2]
    fn = _FN.search(comment)
    if fn:
        return fn[1]
    for pattern in (_TYPE, _DEFINE, _CALL):
        # a call is looked for in declarations only, never in a macro's own definition
        haystack = re.sub(r"(?m)^#.*$", "", code) if pattern is _CALL else code
        for found in pattern.finditer(haystack):
            name = found[1]
            if pattern is _CALL and name in _SKIP_CALL:
                continue
            return name
    return "Declarations"


def read_cheader(data: bytes, doc_id: str) -> Doc:
    """Read one header. Raises `LibError` for bytes that are not UTF-8 text or a file with no comment."""
    text = decode(data, f"header {doc_id!r}")
    found = list(_COMMENT.finditer(text))
    if not found:
        raise LibError(f"{doc_id}: no comment starts at column 0", "check that the source is the expected header")
    overview: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    pending: list[str] = []  # a group comment waiting for the declarations it introduces
    for index, match in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(text)
        code = _declarations(text[match.end() : end])
        comment = match[1]
        if not code:
            if not _LICENCE.search(comment):
                (pending if sections else overview).extend(_paragraphs(comment))
            continue
        blocks = [] if _LICENCE.search(comment) else _paragraphs(comment)
        sections.append((_title(comment, code), [*pending, *blocks, f"```\n{code}\n```"]))
        pending = []
    if pending:
        sections[-1][1].extend(pending)
    builder = Builder()
    builder.set_preamble_title(doc_id)
    if overview:
        builder.heading(1, "Overview")
        for block in overview:
            builder.unit(block)
    for title, blocks in sections:
        builder.heading(1, title, title)
        for block in blocks:
            builder.unit(block)
    return builder.doc(doc_id, doc_id)
