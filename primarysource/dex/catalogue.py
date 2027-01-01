"""The `dex` collection: Android's DEX format and Dalvik runtime pages on source.android.com.

Source, placement and pin (read 2027-01-01, see `docs/dex.md`):

- four live HTML pages under `https://source.android.com/docs/core/runtime/`;
- a raw response is not byte-stable: each fetch carries a fresh `script nonce`. The pin is therefore the
  sha256 of the article extracted from that HTML (`h1.devsite-page-title` plus `div.devsite-article-body`),
  and the pkgdocs manifest of those four extracted files;
- the licence is Apache-2.0: https://source.android.com/license says documentation content is licensed
  under the Apache License 2.0, and each page's article comment says the same;
- placement is **layer**, as for other Apache-2.0 documentation.

A page is converted with the core HTML reader (`readers.html`) and read as Markdown, so a section is a
heading. Document ids are the URL slug (`dex-format`, `dalvik-bytecode`, `instruction-formats`,
`constraints`). Heading ids on the page (`types`, `design`) are kept as anchors.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from html import escape, unescape
from html.parser import HTMLParser

from primarysource.errors import LibError
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec
from primarysource.readers import html

HOST = "source.android.com"
BASE = "https://source.android.com/docs/core/runtime/"
HOSTS = (HOST,)
MAX_PAGE_BYTES = 2_000_000
TOP = "dex"
TREE = "runtime"
UPDATED = "2026-10-09"

# Measured 2027-01-01 from the live pages: sha256 of the four extracted articles, as a pkgdocs manifest.
DIGEST = "c05691251f65be787d01d89f1010cba37ec60416c2a33b83cb623a9be5675bd0"
COMMIT = DIGEST[:40]


@dataclass(frozen=True, slots=True)
class Page:
    """One catalogued page. `sha256` is of the extracted article HTML, not of the raw response."""

    doc_id: str
    title: str
    url: str
    sha256: str


PAGES: tuple[Page, ...] = (
    Page(
        "dex-format",
        "Dalvik executable format",
        BASE + "dex-format",
        "fafcdc1be1f741abeb175ab080697e468405b2a6dcd197f26511ac933f486983",
    ),
    Page(
        "dalvik-bytecode",
        "Dalvik bytecode format",
        BASE + "dalvik-bytecode",
        "59ec2dcb4add5b5c8d235b6396348d7bd2872c41e86688425c9fd974fb7a3387",
    ),
    Page(
        "instruction-formats",
        "Dalvik executable instruction formats",
        BASE + "instruction-formats",
        "b389f4bdae7821aa23116fd57d0144080604672f5488916b347fcd10dba4cb68",
    ),
    Page(
        "constraints",
        "Constraints",
        BASE + "constraints",
        "472524c1a2397988961880c3deee161b307366844950a2f453beb2d93fac0d75",
    ),
)
BY_ID = {page.doc_id: page for page in PAGES}
FILENAMES = tuple(f"{page.doc_id}.html" for page in PAGES)

LICENCE = Licence(
    spdx="Apache-2.0",
    redistribute="layer",
    attribution="Android Open Source Project; Apache-2.0",
    evidence=(
        "https://source.android.com/license (read 2027-01-01): documentation content, including sample "
        "code, is licensed under the Apache License 2.0. Each of the four pages carries an article "
        "comment that the Android Open Source Project licenses the page under the Apache License."
    ),
)

_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
)


class _Article(HTMLParser):
    """The page title and `div.devsite-article-body`, reconstructed as HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.title_parts: list[str] = []
        self.body: list[str] = []
        self.found_body = False
        self._in_title = False
        self._skip = 0
        self._capture = False
        self._depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = {key: (value or "") for key, value in attrs}
        classes = ad.get("class", "").split()
        if tag == "h1" and "devsite-page-title" in classes:
            self._in_title = True
        if self._skip:
            if tag not in _VOID:
                self._skip += 1
            return
        if self._in_title and ("data-nosnippet" in ad or tag.startswith("devsite-")):
            self._skip = 1
            return
        if not self._capture and tag == "div" and "devsite-article-body" in classes:
            self._capture = True
            self.found_body = True
            self._depth = 1
            return
        if self._capture:
            if tag == "div":
                self._depth += 1
            self.body.append(self.get_starttag_text() or "")

    def handle_endtag(self, tag: str) -> None:
        if self._skip:
            self._skip -= 1
            if tag == "h1":
                self._in_title = False
            return
        if self._in_title and tag == "h1":
            self._in_title = False
        if not self._capture:
            return
        if tag == "div":
            self._depth -= 1
            if self._depth == 0:
                self._capture = False
                return
        self.body.append(f"</{tag}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._capture and not self._skip:
            self.body.append(self.get_starttag_text() or "")

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._capture:
            self.body.append(data)

    def handle_comment(self, data: str) -> None:
        if self._capture and not self._skip:
            self.body.append(f"<!--{data}-->")

    def handle_entityref(self, name: str) -> None:
        if self._skip:
            return
        if self._in_title:
            self.title_parts.append(f"&{name};")
        if self._capture:
            self.body.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._skip:
            return
        if self._in_title:
            self.title_parts.append(f"&#{name};")
        if self._capture:
            self.body.append(f"&#{name};")


def extract_article(page: str, path: str = "") -> str:
    """The article of a DevSite page: a cleaned title and the article body, as a small HTML document.

    Raises `LibError` when the page has no `div.devsite-article-body`, which is how a layout change shows.
    """
    parser = _Article()
    parser.feed(page)
    parser.close()
    if not parser.found_body:
        where = f" ({path})" if path else ""
        raise LibError(
            f"no article body in the page{where}",
            "the source.android.com layout may have changed; report the collection",
        )
    title = " ".join(unescape("".join(parser.title_parts)).split())
    body = "".join(parser.body)
    heading = escape(title) if title else ""
    head = f"<title>{heading}</title>" if heading else ""
    h1 = f"<h1>{heading}</h1>" if heading else ""
    return f"<html><head>{head}</head><body>{h1}{body}</body></html>\n"


def _article_source(raw: str, path: str) -> str:
    """A fetched DevSite page, or an already extracted article."""
    if "devsite-article-body" in raw:
        return extract_article(raw, path)
    return raw


def _remap_anchors(doc: Doc, page: html.Document) -> Doc:
    heads = list(page.headings)
    index = 0
    sections = []
    for section in doc.sections:
        anchor = section.anchor
        while index < len(heads) and heads[index].text != section.title:
            index += 1
        if index < len(heads):
            if heads[index].anchor:
                anchor = heads[index].anchor
            index += 1
        sections.append(replace(section, anchor=anchor))
    return replace(doc, sections=tuple(sections))


def include(path: str) -> bool:
    """One of the four extracted article files."""
    return path in FILENAMES


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        try:
            source = _article_source(decode(files[path], path), path)
            converted = html.convert(source, path)
            title = converted.title.split("|")[0].strip() or path.removesuffix(".html")
            doc = read_markdown(converted.markdown.encode("utf-8"), path.removesuffix(".html"), title)
            doc = _remap_anchors(doc, converted)
        except LibError as exc:
            reason = "no article body" if "article body" in exc.message else "not UTF-8 text"
            skipped[reason] += 1
            continue
        page = BY_ID.get(path.removesuffix(".html"))
        docs.append(
            doc.with_meta(
                path=path,
                licence="Apache-2.0",
                url=page.url if page is not None else "",
                updated=UPDATED,
            )
        )
    return Build(tuple(docs), {}, skipped)


def fetch_pages(opener: fetch.Opener | None = None, throttle: fetch.Throttle | None = None) -> dict[str, bytes]:
    """The four pages, extracted and keyed by file name. Raises `LibError` naming the page that failed."""
    wait = throttle or fetch.DEFAULT_THROTTLE
    source = fetch.Source(BASE, strip=1, hosts=HOSTS)
    opener = opener or fetch._default_opener(source)  # noqa: SLF001 - the redirect-restricted opener the tars use
    files: dict[str, bytes] = {}
    for page in PAGES:
        raw = fetch.get_file(page.url, opener, wait, MAX_PAGE_BYTES)
        extracted = extract_article(decode(raw, page.doc_id), page.doc_id).encode("utf-8")
        digest = hashlib.sha256(extracted).hexdigest()
        if digest != page.sha256:
            raise fetch.Refused(
                f"{page.doc_id} article sha256 {digest}, not the {page.sha256} pinned for it",
                "the page changed; check the pin in primarysource/dex/catalogue.py",
            )
        files[f"{page.doc_id}.html"] = extracted
    return files


def fetch_tar(opener: fetch.Opener | None = None, throttle: fetch.Throttle | None = None) -> bytes:
    """The extracted articles packed as the tar the shared importer reads."""
    return fetch.pack(fetch_pages(opener, throttle), TOP)


PIN = Pin(
    commit=COMMIT,
    label=UPDATED,
    date=UPDATED,
    files_sha256=DIGEST,
    sources=(Source(BASE, strip=1, hosts=HOSTS),),
)

SPEC = Spec(
    name="dex",
    title="Android DEX format and Dalvik runtime documentation",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name=TREE,
            title="source.android.com DEX and Dalvik runtime pages (HTML)",
            pins=(PIN,),
            include=include,
            build=build,
            fetch_tar=fetch_tar,
        ),
    ),
    instructions=(
        "Android's DEX format and Dalvik runtime documentation from the user's imported copy: "
        "dex-format (the .dex file layout, types, maps, annotations), dalvik-bytecode (instruction "
        "encoding and the bytecode set), instruction-formats (format ids and bitwise layouts) and "
        "constraints (verifier rules). Loop: dex_search('<words>') -> dex_outline('dex-format') -> "
        "dex_read('<ref>'). A document id is the page slug. A section is an id, an HTML anchor, a "
        "heading or a unique part of one. If nothing is imported the error says how."
    ),
    example_refs=(
        "dex:dex-format§types",
        "dex:dalvik-bytecode§design",
        "dex:instruction-formats§formats",
        "dex:constraints§gen-constraints",
    ),
)
