"""Turn the downloaded HTML pages of one edition into sections.

The publisher's Sphinx site has one HTML file per chapter, listed in the contents tree of its index page. A
heading carries its printed number in a `section-number` span, and its anchor as the heading's section `id`. A
table is a `<table id=...>` with a caption `Table 3.2 <name>`; the converter puts that caption after the table,
and here it goes back in front of it, where the specification prints it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit

from primarysource.readers.html import Profile, convert
from primarysource.refdocs import keep_marks_plain

_PROFILE = Profile(
    chrome_classes=frozenset({"headerlink", "wy-nav-side", "rst-versions", "toctree-wrapper"}), scripts=True
)
_NUMBERED = re.compile(r"^((?:\d+|[A-Z])(?:\.\d+)*)\.\s+(\S.*)$")
_CAPTION = re.compile(
    r'<table\b[^>]*?\bid="([^"]+)"[^>]*>\s*<caption><span class="caption-number">((?:Table|Figure)[^<]*?)\s*</span>'
    r'\s*<span class="caption-text">(.*?)</span>',
    re.S,
)
_LABEL = re.compile(r'<span id="([^"]+)"></span>\s*<h[1-6]\b')
_TAGS = re.compile(r"<[^>]+>")
_GENERATED = re.compile(r"id\d+")
_VOLUME = re.compile(r"^(?:Frontmatter/)?V(\d)_")
_SKIP = frozenset({"table of contents"})
_ROMAN = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V"}


@dataclass(frozen=True, slots=True)
class Page:
    """One HTML file of an edition and the document it belongs to."""

    path: str
    url: str
    doc: str


def pages(
    index_html: str, index_url: str, edition: str, family: str, title: str
) -> tuple[list[Page], dict[str, str]]:
    """The edition's pages in contents order, each assigned to a document, and the document titles.

    The index page itself comes first. UEFI is one document. PI is one document per volume (`pi-1.9-vol3`) plus
    `pi-1.9`, the front matter before volume I.
    """
    found: list[Page] = []
    seen: set[str] = set()
    names: dict[str, str] = {}
    links = _Contents().parse(index_html)
    for href, text in [("", ""), *links]:
        relative = _relative(index_url, href)
        if relative is None or relative in seen:
            continue
        seen.add(relative)
        volume = _VOLUME.match(relative)
        if family == "pi" and volume:
            doc = f"{edition}-vol{volume.group(1)}"
            if relative.endswith(f"V{volume.group(1)}_Frontmatter.html") and text:
                names[doc] = f"{title}, {text}"
            names.setdefault(doc, f"{title}, Volume {_ROMAN.get(volume.group(1), volume.group(1))}")
        else:
            doc = edition
            names.setdefault(doc, title if family != "pi" else f"{title}, front matter")
        found.append(Page(relative, urljoin(index_url, relative), doc))
    return found, names


def _relative(index_url: str, href: str) -> str | None:
    """A path relative to the edition's directory, or None when `href` is not an HTML page of this edition."""
    target = urljoin(index_url, unquote(href.split("#", 1)[0])) if href else index_url
    base = urlsplit(index_url)
    got = urlsplit(target)
    if got.scheme != "https" or got.hostname != base.hostname:
        return None
    directory = base.path.rsplit("/", 1)[0] + "/"
    if not got.path.startswith(directory):
        return None
    relative = got.path[len(directory) :] or "index.html"
    if not relative.lower().endswith(".html") or any(piece in ("", ".", "..") for piece in relative.split("/")):
        return None
    return relative


@dataclass(frozen=True, slots=True)
class Built:
    """The sections of one document and where each anchor lands."""

    sections: list[dict[str, object]]
    anchors: dict[str, dict[str, object]]
    collisions: list[str]
    notes: list[str]


def build(files: list[tuple[Page, str]]) -> Built:
    """Sections of one document in reading order, from `(page, html)` pairs."""
    sections: list[dict[str, object]] = []
    anchors: dict[str, dict[str, object]] = {}
    collisions: list[str] = []
    notes: list[str] = []
    used: set[str] = set()

    def remember(anchor: str, section: str, unit: int) -> None:
        if anchor in anchors:
            collisions.append(anchor)
        else:
            anchors[anchor] = {"section": section, "unit": unit}

    for page, published in files:
        html = keep_marks_plain(published)
        document = convert(html, page.path, _PROFILE)
        if document.truncated:
            notes.append(f"{page.path}: the converter stopped at its output ceiling")
        captions = _captions(html)
        labels = [label for label in _LABEL.findall(html) if not _GENERATED.fullmatch(label)]
        kept = [item for item in document.headings if item.kind == "heading"]
        if kept and kept[0].block > 0 and any(block.strip() for block in document.blocks[: kept[0].block]):
            notes.append(f"{page.path}: text before the first heading was not placed in a section")
        label_for = _labels_by_heading(html, labels)
        for index, heading in enumerate(kept):
            end = kept[index + 1].block if index + 1 < len(kept) else len(document.blocks)
            if heading.text.strip().casefold() in _SKIP:
                continue
            ident, title = _identity(heading.text, heading.anchor)
            ident = _unique(ident, used)
            units = [
                block.strip()
                for block in document.blocks[heading.block + 1 : end]  # the first is the heading itself
                if block.strip()
            ]
            units = _captions_first(units, set(captions.values()))
            remember(heading.anchor, ident, 0)
            for label in label_for.get(heading.anchor, []):
                remember(label, ident, 0)
            for anchor, caption in captions.items():
                if caption in units:
                    remember(anchor, ident, units.index(caption) + 1)
            sections.append(
                {
                    "id": ident,
                    "title": title,
                    "depth": heading.level,
                    "page": page.path,
                    "anchor": heading.anchor,
                    "units": units,
                }
            )
    return Built(sections, anchors, collisions, notes)


def _captions(html: str) -> dict[str, str]:
    """`table id -> 'Table 3.2 UEFI Image Types'`, the caption as the converter spells it."""
    found: dict[str, str] = {}
    for anchor, number, text in _CAPTION.findall(html):
        if "<su" in text:  # a power or an index: spell it as the converter does
            plain = " ".join(convert(f"<p>{text}</p>", "caption.html", _PROFILE).blocks)
        else:
            plain = " ".join(_TAGS.sub("", text).split())
        found[anchor] = f"{' '.join(number.split())} {plain}".strip()
    return found


def _labels_by_heading(html: str, labels: list[str]) -> dict[str, list[str]]:
    """Explicit labels the source wrote just before a heading (`<span id="firmware"></span><h2>`), by the heading's
    own anchor, so a link written against the label still resolves."""
    found: dict[str, list[str]] = {}
    for label in labels:
        at = html.find(f'<span id="{label}"></span>')
        anchor = re.search(r'<h[1-6]\b[^>]*>.*?<a class="headerlink" href="#([^"]+)"', html[at:], re.S)
        if anchor:
            found.setdefault(anchor.group(1), []).append(label)
    return found


def _captions_first(units: list[str], captions: set[str]) -> list[str]:
    """Move each table caption in front of the table the converter put it behind."""
    ordered = list(units)
    for position in range(1, len(ordered)):
        if ordered[position] in captions and ordered[position - 1].startswith("|"):
            ordered[position - 1], ordered[position] = ordered[position], ordered[position - 1]
    return ordered


def _identity(text: str, anchor: str) -> tuple[str, str]:
    numbered = _NUMBERED.match(text)
    if numbered:
        return numbered.group(1), numbered.group(2).strip()
    return _slug(anchor or text), text.strip()


def _unique(ident: str, used: set[str]) -> str:
    candidate = ident
    suffix = 2
    while candidate in used:
        candidate = f"{ident}-{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _slug(text: str) -> str:
    chars = [char.lower() if char.isalnum() else "-" for char in text]
    slug = re.sub(r"-{2,}", "-", "".join(chars)).strip("-")
    return slug[:80] or "section"


class _Contents(HTMLParser):
    """`(href, text)` for the page links of the contents tree, in order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._found: list[tuple[str, str]] = []
        self._level = 0
        self._href = ""
        self._text: list[str] = []

    def parse(self, html: str) -> list[tuple[str, str]]:
        self.feed(html)
        self.close()
        return self._found

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key: value or "" for key, value in attrs}
        if tag == "li" and "toctree-l1" in attr.get("class", "").split():
            self._level = 1
        elif tag == "a" and self._level == 1 and not self._href:
            href = attr.get("href", "")
            if href and not href.startswith("#"):
                self._href = href
                self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href:
            self._found.append((self._href, " ".join("".join(self._text).split())))
            self._href = ""
        elif tag == "li":
            self._level = 0

    def handle_data(self, data: str) -> None:
        if self._href:
            self._text.append(data)
