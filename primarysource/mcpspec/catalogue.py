"""The `mcpspec` collection: the Model Context Protocol specification, four dated revisions, from its own repository.

Source, placement and pin (read 2026-12-20, see `docs/mcpspec.md`):

- the repository is `modelcontextprotocol/modelcontextprotocol`; the specification is `docs/specification/<revision>/`
  (MDX, front matter plus Markdown with a few JSX tags such as `<Note>`). The pin is the commit of the tag
  `2026-07-28`, the newest released revision, which also holds `2025-03-26`, `2025-06-18` and `2025-11-25`. The
  moving `draft/` folder and the superseded `2024-11-05` are not read. The repository is about 100 MB, so it is read
  with `git` over HTTPS: one commit with no blobs and then the blobs of `docs/specification/` (`pkgdocs.gitfetch`);
- the licence is read from the repository's `LICENSE`: the project is moving from MIT to Apache-2.0, all
  specification contributions are Apache-2.0, documentation other than the specification is CC-BY-4.0, and
  contributions whose authors have not agreed to relicense stay MIT (the MIT notice is "Copyright (c) 2024-2025 Model
  Context Protocol a Series of LF Projects, LLC."). Both licences allow a copy with the notice kept;
- placement is **layer**, as for `dtspec`.

Ids are `<revision>/<path without .mdx>`: `2025-06-18/server/tools`, `2026-07-28/basic/transports/streamable-http`.
"""

from __future__ import annotations

import html
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace

from primarysource import gitrefs
from primarysource.errors import LibError
from primarysource.pkgdocs import gitfetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

REPO = gitrefs.Repo(
    name="modelcontextprotocol/modelcontextprotocol",
    canonical="https://github.com/modelcontextprotocol/modelcontextprotocol",
    mirrors=("https://github.com/modelcontextprotocol/modelcontextprotocol.git",),
    aliases=(),
)
SUBDIR = "docs/specification"
REVISIONS = ("2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28")
"""The revisions read, oldest first. `draft` changes in place and is not read."""
EVIDENCE = ("LICENSE",)
COMMIT = "5f5440bb26a62e2cf3440b92da5a667efa03b267"

PIN = Pin(
    commit=COMMIT,
    label="2026-07-28",
    date="2026-07-28",
    files_sha256="13e08bc941ccc5223bdfe193316473adf4744853f5c7b10ccdc22a5185074e4a",
    sources=tuple(Source(m, strip=0, subdir=SUBDIR) for m in REPO.mirrors),
    refspec="2026-07-28",
    ref_kind=gitrefs.TAG,
    repository=REPO.name,
)

LICENCE = Licence(
    spdx="Apache-2.0 AND MIT",
    redistribute="layer",
    attribution="Model Context Protocol a Series of LF Projects, LLC.",
    evidence=(
        "LICENSE of modelcontextprotocol/modelcontextprotocol at tag 2026-07-28 (read 2026-12-20): the project is "
        "moving from the MIT License to Apache-2.0; all new code and specification contributions are Apache-2.0, "
        "documentation contributions other than specifications are CC-BY-4.0, and contributions whose authors have "
        "not agreed to relicense remain MIT. The file carries the Apache-2.0 text and the MIT notice."
    ),
)


def include(path: str) -> bool:
    """A `.mdx` page of one of the read revisions."""
    revision, _, rest = path.partition("/")
    return revision in REVISIONS and bool(rest) and path.endswith(".mdx")


_SIGNATURE = re.compile(r'<div class="tsd-signature">(.*?)</div>', re.DOTALL)
_BREAK = re.compile(r"<br\s*/?>|</(?:p|section|div|aside|li|ul|ol|pre)>")
_TAG = re.compile(r"</?(?:a|aside|br|code|div|em|h[1-6]|li|ol|p|pre|section|span|strong|svg|ul|use)\b[^<>]*>")


def _plain(fragment: str) -> str:
    """HTML to text. Tags go first, so an escaped `&lt;T&gt;` in a type survives as text."""
    return html.unescape(_TAG.sub("", _BREAK.sub("\n", fragment))).replace("\xa0", " ")


def schema_markdown(text: str) -> str:
    """`schema.mdx` is generated HTML between Markdown headings: each signature becomes a fenced block and the rest
    plain text, so a declaration can be read and quoted."""
    text = _SIGNATURE.sub(lambda m: f"\n```ts\n{_plain(m.group(1)).strip()}\n```\n", text)
    parts = re.split(r"(?ms)^(```.*?^```)$", text)
    return "".join(part if i % 2 else _plain(part) for i, part in enumerate(parts))


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        try:
            data = files[path]
            if path.endswith("/schema.mdx"):
                data = schema_markdown(decode(data, path)).encode("utf-8")
            doc = read_markdown(data, path[: -len(".mdx")])
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        revision = path.partition("/")[0]
        doc = replace(doc, title=f"{doc.title} (MCP {revision})")
        docs.append(doc.with_meta(path=f"{SUBDIR}/{path}", licence="Apache-2.0 AND MIT"))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="mcpspec",
    title="Model Context Protocol specification",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="spec",
            title="docs/specification/ of modelcontextprotocol/modelcontextprotocol, revisions "
            + ", ".join(REVISIONS)
            + " (MDX)",
            pins=(PIN,),
            include=include,
            build=build,
        ),
    ),
    fetch_pin=gitfetch.GitSubtree(SUBDIR, "mcpspec", EVIDENCE),
    instructions=(
        "The Model Context Protocol specification (revisions 2025-03-26, 2025-06-18, 2025-11-25 and 2026-07-28: "
        "transports, lifecycle, authorization, tools, resources, prompts, utilities, the schema reference) from the "
        "user's imported copy. Loop: mcpspec_search('<words>') -> mcpspec_outline('2025-06-18/server/tools') -> "
        "mcpspec_read('<ref>'). A document id is '<revision>/<path>' without .mdx; the same page exists once per "
        "revision, and 2026-07-28 reorganises the transports and drops the initialize lifecycle, so name the "
        "revision you mean. A section is an id, an anchor, a heading or a unique part of one."
    ),
    example_refs=(
        "mcpspec:2025-06-18/server/tools§Tool Result",
        "mcpspec:2025-06-18/basic/lifecycle§Initialization",
        "mcpspec:2026-07-28/basic/transports/streamable-http",
    ),
)
