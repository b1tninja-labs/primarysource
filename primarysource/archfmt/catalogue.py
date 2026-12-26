"""The `archfmt` collection: format documents that `archivekit` reads and no other collection serves.

Source, placement and pins (resolved 2026-12-19 with the GitHub API; no document was downloaded, see
`docs/archfmt.md`):

- tree `xxhash`: `doc/xxhash_spec.md` of Cyan4973/xxHash at the commit of the tag `v0.8.3` (specification 0.2.0). The
  document's own notice permits copying "for any purpose and without charge", provided the copyright notice and the
  notice itself are preserved. The repository's `LICENSE` (BSD-2-Clause) is the library's, not the document's;
- tree `snappy`: `format_description.txt` and `framing_format.txt` of google/snappy at the commit of the tag `1.2.2`.
  The files carry no notice of their own; the repository's `COPYING` (BSD-3-Clause, "Copyright 2011, Google Inc.")
  covers the files of the repository;
- tree `freebsd`: `share/man/man5/ar.5` (BSD-2-Clause, Joseph Koshy) and `contrib/libarchive/libarchive/cpio.5`
  (BSD-2-Clause, Tim Kientzle) of freebsd/freebsd-src at the commit of `release/15.2.0`, the commit `truststore`
  pins. Each page's licence is its own header;
- placement is **volume**: each notice must travel with a copy, and the text is read from the user's own import.

No digest is recorded yet: the digest of the selected files can only be measured by fetching them, and a person
approves that first (`docs/archfmt.md` lists the five addresses). Until then `import` refuses without
`--allow-unpinned`, and nothing is fetched on first use. Ids are the file name without its extension (`xxhash_spec`,
`format_description`, `framing_format`) and, for the manual pages, the page and section (`ar.5`, `cpio.5`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping

from primarysource.archfmt import sources
from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.readers.mdoc import read_mdoc
from primarysource.pkgdocs.readers.numbered_text import read_numbered_text
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

LICENCE = Licence(
    spdx="LicenseRef-per-document",
    redistribute="volume",
    attribution=(
        "per document: Yann Collet (xxHash specification: copy-with-notice); Google Inc. (Snappy: BSD-3-Clause); "
        "Joseph Koshy (FreeBSD ar(5): BSD-2-Clause); Tim Kientzle (cpio(5): BSD-2-Clause)"
    ),
    evidence=(
        "the Notices section of xxhash_spec.md; COPYING of google/snappy; the licence header of each manual page"
    ),
)

_LICENCES = {
    "xxhash": "Yann Collet's notice: copy and distribute for any purpose, notice preserved (in the document)",
    "snappy": "BSD-3-Clause (COPYING of google/snappy at the pinned commit)",
    "freebsd": "BSD-2-Clause (the licence header of the page)",
}

_TITLES = {
    "xxhash": "xxHash fast digest algorithm: the XXH32 and XXH64 specification (Markdown)",
    "snappy": "Snappy compressed format description and framing format description (plain text)",
    "freebsd": "FreeBSD ar(5) and cpio(5) manual pages (mdoc)",
}

# tree -> (commit, label, date, digest of the selected files). A digest of None is not yet measured.
_PINS: dict[str, tuple[str, str, str, str | None]] = {
    "xxhash": (sources.XXHASH_COMMIT, "v0.8.3", "2024-12-29", None),
    "snappy": (sources.SNAPPY_COMMIT, "1.2.2", "2025-03-26", None),
    "freebsd": (sources.FREEBSD_COMMIT, "release/15.2.0", "2026-12-11", None),
}


def _document(tree: str, path: str, data: bytes) -> Doc:
    name = path.rsplit("/", 1)[-1]
    if tree == "xxhash":
        return read_markdown(data, name.removesuffix(".md"))
    if tree == "snappy":
        return read_numbered_text(data, name.removesuffix(".txt"))
    return read_mdoc(data, name)


def _build(tree: str) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        docs: list[Doc] = []
        for path in sorted(files):
            docs.append(_document(tree, path, files[path]).with_meta(path=path, licence=_LICENCES[tree]))
        if not docs:
            raise LibError(f"no {tree} file was read", "the source layout may have changed")
        return Build(tuple(docs), {}, Counter())

    return build


def _tree(name: str) -> TreeSpec:
    commit, label, date, digest = _PINS[name]
    pin = Pin(commit, label, date, digest, (Source(sources.urls(name)[0]),))
    wanted = sources.FILES[name][2]
    return TreeSpec(
        name,
        _TITLES[name],
        (pin,),
        lambda path: path in wanted,
        _build(name),
        fetch_tar=lambda opener, throttle: sources.fetch_tar(name, opener, throttle),
    )


SPEC = Spec(
    name="archfmt",
    title="Archive and codec format documents (xxHash, Snappy, ar, cpio)",
    licence=LICENCE,
    trees=tuple(_tree(n) for n in sources.TREES),
    instructions=(
        "Format documents from the user's imported copy at pinned commits: the xxHash specification (xxhash_spec: "
        "XXH32 and XXH64), the Snappy block format (format_description) and framing format (framing_format) and the "
        "FreeBSD manual pages ar(5) (ar.5) and cpio(5) (cpio.5). The ZIP APPNOTE and WinZip's AES page are not here "
        "(no licence to copy them was found); xz and LZ4 are in compfmt. Loop: "
        "archfmt_search('<words>') -> archfmt_outline('ar.5') -> archfmt_read('<ref>'). Every result names the "
        "edition read. If nothing is imported the error says how."
    ),
    example_refs=(
        "archfmt:xxhash_spec§XXH32 Algorithm Description",
        "archfmt:ar.5§DESCRIPTION",
        "archfmt:cpio.5§NAME",
    ),
)
