"""The `tianocore` collection: the EDK II specifications and guides, and the prose documents of the edk2 tree.

Source, placement and pin (read from GitHub on 2026-12-04, see `docs/tianocore.md`):

- each specification is a GitBook repository of Markdown in the `tianocore-docs` organisation
  (`https://github.com/tianocore-docs/edk2-<Name>`), pinned at the commit of its `main` branch and fetched as a
  codeload tarball. The revision of the specification is the `version` in the repository's `book.json`;
- the edk2 tree (`https://github.com/tianocore/edk2`) is pinned at the tag `edk2-stable202611`; only its Markdown
  and reStructuredText documents are read, and the third-party trees (OpenSSL, Brotli, cmocka, ...) and CI
  scaffolding are left out;
- the licence of every specification repository is the same `LICENSE.txt`, which allows redistribution of the
  document in source form and in compiled forms (PDF, HTML, ...) provided the notice and disclaimer are kept; the
  digest of that file (whitespace-normalised) is the same in all fifteen repositories, and each document also
  carries the notice in its own first lines. The edk2 repository is BSD-2-Clause-Patent (`License.txt`).
  Placement is **layer**, with the notice carried by `tianocore status` and by every citation.

Ids: `<tree>/<path without .md>`, lower-cased, with any character outside `a-z 0-9 . _ + / -` written as `-`
(`dsc/3_edk_ii_dsc_file_format/310_-components-_sections`); a directory's `README.md` is `.../readme`.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable, Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

DOCS_LICENCE = "LicenseRef-TianoCore-Docs (LICENSE.txt, BSD-style documentation licence)"
EDK2_LICENCE = "BSD-2-Clause-Patent"

LICENCE = Licence(
    spdx=f"{DOCS_LICENCE}; edk2 tree: {EDK2_LICENCE}",
    redistribute="layer",
    attribution="Copyright Intel Corporation and TianoCore contributors",
    evidence="LICENSE.txt in each tianocore-docs repository (identical in all); License.txt at tianocore/edk2",
    credit="TianoCore project documentation; redistributed under its notice and disclaimer",
)

_SPDX = re.compile(r"SPDX-License-Identifier:\s*([A-Za-z0-9.+-]+)")
_BAD = re.compile(r"[^a-z0-9._+/-]+")


def doc_id(tree: str, path: str) -> str:
    """`<tree>/<path>` without the extension, lower-cased and made of characters a ref can carry."""
    stem = path.rsplit(".", 1)[0] if "." in path.rsplit("/", 1)[-1] else path
    return f"{tree}/{_BAD.sub('-', stem.lower())}"


def _github(repo: str, commit: str, subdir: str = "") -> tuple[Source, ...]:
    url = f"https://codeload.github.com/{repo}/tar.gz/{commit}"
    return (
        Source(url, strip=1, subdir=subdir),
        Source(f"https://github.com/{repo}/archive/{commit}.tar.gz", strip=1, hosts=("codeload.github.com",)),
    )


def _book(files: Mapping[str, bytes]) -> dict[str, str]:
    raw = files.get("book.json")
    if raw is None:
        return {}
    try:
        variables = json.loads(raw.decode("utf-8")).get("variables", {})
    except (UnicodeDecodeError, ValueError):
        return {}
    return {k: str(v) for k, v in variables.items() if isinstance(v, str | int | float)}


def _build_book(tree: str, repo: str) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        book = _book(files)
        docs: list[Doc] = []
        skipped: Counter[str] = Counter()
        for path in sorted(files):
            if path == "book.json" or path == "SUMMARY.md":
                skipped["gitbook navigation or settings"] += 1
                continue
            try:
                doc = read_markdown(files[path], doc_id(tree, path))
            except LibError:
                skipped["not UTF-8 text"] += 1
                continue
            docs.append(
                doc.with_meta(
                    path=path,
                    repository=f"https://github.com/{repo}",
                    specification=book.get("title", ""),
                    revision=book.get("version", ""),
                    licence=DOCS_LICENCE,
                )
            )
        return Build(tuple(docs), {}, skipped)

    return build


_BOOK_FILES = r"(?:[^/]+/)*[^/]+\.md|book\.json"

_BOOKS: tuple[tuple[str, str, str, str, str, str | None], ...] = (
    # tree, repository, commit, label, date, files_sha256, title
    (
        "dec",
        "edk2-DecSpecification",
        "4132b82e4b8836639b4d1cbf606180145ff89bf9",
        "Revision 1.27",
        "2025-04-30",
        "5204809fee34716782407a120e421dab524f949d4faaa14bb2bffee32173244d",
    ),
    (
        "dsc",
        "edk2-DscSpecification",
        "ef494512a22209e3da82e51dce8a5e98c41fd4b0",
        "Revision 1.28",
        "2025-04-30",
        "870d4c331a3741a3c439bdc14592b83fabed64361f44d9e2ffef9005e350ba83",
    ),
    (
        "fdf",
        "edk2-FdfSpecification",
        "4c69f216dfc799d806b7675bb2f5f129fbea4274",
        "Revision 1.28",
        "2026-07-17",
        "5b4de5f72386680c9da35a9fb5ec9b884377c42c933ebd3b91d9912b6e6e7748",
    ),
    (
        "inf",
        "edk2-InfSpecification",
        "4a26be33eb30b0f58379a2c79f48c8f93df04ae3",
        "Revision 1.26",
        "2025-04-30",
        "dea10cb34f98bdc6a7a6981de275fde8a267966de5049f4d6d08fed6e621a3dc",
    ),
    (
        "build",
        "edk2-BuildSpecification",
        "8c5042526839ec16c50ba713824ff06da3f22a3d",
        "Revision 1.28",
        "2026-07-16",
        "8a67abe1331c11ce0618a6562d773ecbfa38280da251424739ce93219ea1db40",
    ),
    (
        "pcd",
        "edk2-PcdSpecification",
        "4525205c870a002ef119bbfbcea9dc979095f383",
        "Revision 0.56",
        "2025-04-30",
        "594470a1454bc2f167b541f304aca6b731797b3b46846dd749b11cf081397399",
    ),
    (
        "vfr",
        "edk2-VfrSpecification",
        "1611e32e1d5c88c40917d545c2c0083814523b87",
        "Revision 1.91",
        "2025-04-30",
        "7f25682e4c71457c4769696d32e844842e2f8ad62f499e33a8c6524ff2125f1b",
    ),
    (
        "uni",
        "edk2-UniSpecification",
        "edf41647e9df2aba8ae166b59903b90817df85b4",
        "Revision 1.4",
        "2025-04-30",
        "564c535c69519cc86c1e333f977daddee444de5bd38e655e42184a2ac52553c9",
    ),
    (
        "idf",
        "edk2-IdfSpecification",
        "acd7cc7ad45583db692cb39bd897cefce52a7b89",
        "Revision 1.0",
        "2025-04-30",
        "5d0b25affebc6c94746ea010c5307adea002eeb10c045ed5ed8e6d26cb5f5c93",
    ),
    (
        "metadata-expression",
        "edk2-MetaDataExpressionSyntaxSpecification",
        "149691022c798ec736e1fa521a8dd139cafe9599",
        "Revision 1.2",
        "2025-04-30",
        "2b1cb3731996b6be3e3c4a4376d42396255b4bc132bbcceb7c863bc6b09e02d5",
    ),
    (
        "c-coding",
        "edk2-CCodingStandardsSpecification",
        "cf9bd0c615a694a4e39efd71d72f44078fc8481f",
        "Revision 2.2",
        "2026-08-03",
        "e9abbde95a707094bb5a15429e1c036e07e9306428ac3a0bd2ef1e976031011f",
    ),
    (
        "driver-guide",
        "edk2-UefiDriverWritersGuide",
        "98808290faf5568e09161b929876d7e855a384d9",
        "Revision 1.10",
        "2025-04-30",
        "92c062e10c5ac097792272d60d8df74a88e307097f0fb1a7de8ca9642fd631d4",
    ),
    (
        "module-guide",
        "edk2-ModuleWriteGuide",
        "b4914de02291daa9c358dd67b8f10762d19ffaaa",
        "Revision 0.71",
        "2025-04-30",
        "5f9869811675ce1ff8e6cab34f9224821eb4f8e9f3ac8eed497f7ffd6b151d64",
    ),
    (
        "minimum-platform",
        "edk2-MinimumPlatformSpecification",
        "7ba49d26aab6d822a78fe3afbb8ac5090cbee4fc",
        "Revision 0.7",
        "2025-04-30",
        "58e804ed641e7cb9af087e9ef82216d2ca08f239c27ea634f4d2e8f97bfb96a5",
    ),
    (
        "python-process",
        "edk2-PythonDevelopmentProcessSpecification",
        "ef0f4e3ae5f50593b4ef036a36bc4f124ae43243",
        "Revision 0.10",
        "2025-04-30",
        "400ac19b00ddc37f377d4d06f794ed7ddbabe3a8ce2a5fb53e2239287390426b",
    ),
)

_BOOK_TITLES = {
    "dec": "EDK II DEC File Format Specification",
    "dsc": "EDK II DSC File Specification",
    "fdf": "EDK II FDF File Specification",
    "inf": "EDK II INF File Specification",
    "build": "EDK II Build Specification",
    "pcd": "EDK II PCD Infrastructure Description",
    "vfr": "EDK II VFR Programming Language Specification",
    "uni": "EDK II Multi-String .UNI File Format Specification",
    "idf": "EDK II Image Description File (.IDF) Format Specification",
    "metadata-expression": "EDK II Meta-Data Expression Syntax Specification",
    "c-coding": "EDK II C Coding Standards Specification",
    "driver-guide": "EDK II Driver Writer's Guide for UEFI 2.3.1",
    "module-guide": "EDK II Module Writer's Guide",
    "minimum-platform": "EDK II Minimum Platform Specification",
    "python-process": "EDK II Python Development Process Specification",
}


def _book_tree(row: tuple[str, str, str, str, str, str | None]) -> TreeSpec:
    tree, repo, commit, label, date, digest = row
    return TreeSpec(
        name=tree,
        title=f"{_BOOK_TITLES[tree]} ({label})",
        pins=(
            Pin(
                commit=commit,
                label=label,
                date=date,
                files_sha256=digest,
                sources=_github(f"tianocore-docs/{repo}", commit),
            ),
        ),
        include=matching(_BOOK_FILES),
        build=_build_book(tree, f"tianocore-docs/{repo}"),
    )


EDK2_COMMIT = "556dcfb466e9f05affeaff881d738807f8156d3c"

_EDK2_SKIP = re.compile(
    r"(?:^|/)(?:\.azurepipelines|\.github|\.pytool|PlatformCI|Test|Tests|UnitTest|GoogleTest|binfiles"
    r"|openssl|brotli|cmocka|mipisyst|libfdt|berkeley-softfloat-3|SecureBootKeys)(?:/|$)"
)
_EDK2_DOC = re.compile(r"[^\n]+\.(?:md|rst)")


def _edk2_include(path: str) -> bool:
    return _EDK2_DOC.fullmatch(path) is not None and _EDK2_SKIP.search(path) is None


def _build_edk2(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        try:
            reader = read_rst if path.endswith(".rst") else read_markdown
            doc = reader(files[path], doc_id("edk2", path))
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        tag = _SPDX.search(files[path][:4096].decode("utf-8", "replace"))
        docs.append(
            doc.with_meta(
                path=path,
                repository="https://github.com/tianocore/edk2",
                licence=tag.group(1) if tag else f"{EDK2_LICENCE} (License.txt, no file tag)",
            )
        )
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="tianocore",
    title="TianoCore EDK II documentation",
    licence=LICENCE,
    trees=(
        *(_book_tree(row) for row in _BOOKS),
        TreeSpec(
            name="edk2",
            title="Markdown and reStructuredText documents of tianocore/edk2 (edk2-stable202611)",
            pins=(
                Pin(
                    commit=EDK2_COMMIT,
                    label="edk2-stable202611",
                    date="2026-11-17",
                    files_sha256="6e1f27b1706143069ec3073f6c562cf4566cb48262f50715f1240c3fa790a7fa",
                    sources=_github("tianocore/edk2", EDK2_COMMIT),
                ),
            ),
            include=_edk2_include,
            build=_build_edk2,
        ),
    ),
    instructions=(
        "TianoCore's EDK II documentation from the user's imported copy at pinned commits: the file-format and "
        "build specifications (DEC, DSC, FDF, INF, Build, PCD, VFR, UNI, IDF, meta-data expressions, C coding "
        "standards), the driver, module and minimum-platform guides, and the edk2 tree's own ReadMe, "
        "BREAKING-CHANGES and package notes. Loop: tianocore_search('<words>') -> tianocore_outline('<doc>') -> "
        "tianocore_read('<ref>'). A document id is '<tree>/<path>' (dsc/3_edk_ii_dsc_file_format/39_pcd_sections); "
        "tianocore_docs('dsc') lists one tree. tianocore_status gives each tree's pinned commit, specification "
        "revision and digest. A section is an id (§1.2), an anchor or a heading; "
        "a printed number alone (§3.9) is a part of a heading and may name several."
    ),
    example_refs=(
        "tianocore:dsc/3_edk_ii_dsc_file_format/39_pcd_sections§1.2",
        "tianocore:dsc/2_dsc_overview/27_pcd_section_processing§1.1.2",
    ),
)
