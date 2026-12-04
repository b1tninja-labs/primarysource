"""The ZIM converter: the core's `primarysource.readers.html` under its old name (`zl.base_reader_html`).

zimlore's original lives on as `readers/html.py` with a `Profile`; `GENERIC` is its output byte for byte.
"""

from __future__ import annotations

from primarysource.readers.html import (
    GENERIC,
    MAX_INDENT,
    MAX_OUTPUT_CHARS,
    Document,
    Heading,
    Link,
    Profile,
    convert,
    fence_language,
    is_chrome,
    join_blocks,
    resolve_href,
    to_plain,
)

__all__ = [
    "GENERIC",
    "MAX_INDENT",
    "MAX_OUTPUT_CHARS",
    "Document",
    "Heading",
    "Link",
    "Profile",
    "convert",
    "fence_language",
    "is_chrome",
    "join_blocks",
    "resolve_href",
    "to_plain",
]
