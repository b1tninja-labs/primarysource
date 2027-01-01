"""The `ghidrahelp` collection: Ghidra 12.2 help HTML, GhidraDocs prose and SLEIGH HTML, and selected Markdown notes.

Source, placement and pin (see `docs/ghidrahelp.md`):

- the repository is `NationalSecurityAgency/ghidra` at the commit of the tag `Ghidra_12.2_build`. The repository is
  about 400 MB, so it is read with `git` over HTTPS (`pkgdocs.gitfetch`);
- tree `pdb` is the two HTML help pages in `Ghidra/Features/PDB/src/main/help/help/topics/Pdb/`. That tree is
  fetched as one `GitSubtree` folder, so keys stay relative to it and the measured digest holds;
- trees `help`, `docs` and `notes` are fetched by `fetch_pin`, which picks a `GitSubtree` from the pin: help uses
  `HELP_TOPICS` as `subdirs` (full repository-path keys), docs uses `GhidraDocs` (keys relative to that folder),
  notes uses `NOTE_FILES` as `extra` (full repository-path keys);
- the licence is Apache-2.0: the repository's `LICENSE` is the Apache License 2.0, `NOTICE` states the project's
  licensing intent, and GitHub reports Apache-2.0;
- placement is **layer**, as for `dtspec`.

Fetch prefixes (`SPEC.fetch_pin`):

- `pdb`: `PDB_SUBDIR` alone (relative keys);
- `help`: every `Ghidra/**/src/main/help/help/topics` directory (`HELP_TOPICS`);
- `docs`: `GhidraDocs` with `include_docs` (root HTML, `GettingStarted.md`, `languages` HTML);
- `notes`: the named Markdown files in `NOTE_FILES` (`GitSubtree.extra`);
- evidence: `LICENSE`, `NOTICE`.

A help page is HTML 4. It is converted to Markdown with the core HTML reader (`readers.html`) and read as Markdown.
The build strips `<blockquote>` (the pages use it as indent) and maps a heading's `<a name>` to the section anchor.
Javadoc is a separate future extra and is not read. Images, exercise binaries, `.slaspec`, scripts, Java, GhidraMCP,
class-slide HTML and the javadoc zip are left out.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from primarysource import gitrefs
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch, gitfetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, FetchPin, Licence, Pin, Spec, TreeSpec
from primarysource.readers import html

REPO = gitrefs.Repo(
    name="NationalSecurityAgency/ghidra",
    canonical="https://github.com/NationalSecurityAgency/ghidra",
    mirrors=("https://github.com/NationalSecurityAgency/ghidra.git",),
    aliases=(),
)
PDB_SUBDIR = "Ghidra/Features/PDB/src/main/help/help/topics/Pdb"
HELP_TOPICS = (
    "Ghidra/Debug/Debugger-agent-dbgeng/src/main/help/help/topics",
    "Ghidra/Debug/Debugger-agent-drgn/src/main/help/help/topics",
    "Ghidra/Debug/Debugger-agent-gdb/src/main/help/help/topics",
    "Ghidra/Debug/Debugger-agent-lldb/src/main/help/help/topics",
    "Ghidra/Debug/Debugger-agent-x64dbg/src/main/help/help/topics",
    "Ghidra/Debug/Debugger-dap/src/main/help/help/topics",
    "Ghidra/Debug/Debugger-jpda/src/main/help/help/topics",
    "Ghidra/Debug/Debugger-rmi-trace/src/main/help/help/topics",
    "Ghidra/Debug/Debugger/src/main/help/help/topics",
    "Ghidra/Extensions/Jython/src/main/help/help/topics",
    "Ghidra/Extensions/Lisa/src/main/help/help/topics",
    "Ghidra/Extensions/MachineLearning/src/main/help/help/topics",
    "Ghidra/Extensions/SampleTablePlugin/src/main/help/help/topics",
    "Ghidra/Extensions/sample/src/main/help/help/topics",
    "Ghidra/Features/BSim/src/main/help/help/topics",
    "Ghidra/Features/BSimFeatureVisualizer/src/main/help/help/topics",
    "Ghidra/Features/Base/src/main/help/help/topics",
    "Ghidra/Features/BytePatterns/src/main/help/help/topics",
    "Ghidra/Features/ByteViewer/src/main/help/help/topics",
    "Ghidra/Features/DataGraph/src/main/help/help/topics",
    "Ghidra/Features/Decompiler/src/main/help/help/topics",
    "Ghidra/Features/DecompilerDependent/src/main/help/help/topics",
    "Ghidra/Features/FileFormats/src/main/help/help/topics",
    "Ghidra/Features/FunctionGraph/src/main/help/help/topics",
    "Ghidra/Features/FunctionID/src/main/help/help/topics",
    "Ghidra/Features/GhidraGo/src/main/help/help/topics",
    "Ghidra/Features/GraphFunctionCalls/src/main/help/help/topics",
    "Ghidra/Features/GraphServices/src/main/help/help/topics",
    "Ghidra/Features/PDB/src/main/help/help/topics",
    "Ghidra/Features/ProgramDiff/src/main/help/help/topics",
    "Ghidra/Features/ProgramGraph/src/main/help/help/topics",
    "Ghidra/Features/PyGhidra/src/main/help/help/topics",
    "Ghidra/Features/Sarif/src/main/help/help/topics",
    "Ghidra/Features/SourceCodeLookup/src/main/help/help/topics",
    "Ghidra/Features/VersionTracking/src/main/help/help/topics",
    "Ghidra/Features/VersionTrackingBSim/src/main/help/help/topics",
    "Ghidra/Features/WildcardAssembler/src/main/help/help/topics",
    "Ghidra/Framework/Docking/src/main/help/help/topics",
    "Ghidra/Framework/Graph/src/main/help/help/topics",
)
"""Help topic directories at the pin, from the repository tree listing (not a file digest)."""
DOCS_PREFIX = "GhidraDocs"
NOTE_FILES = (
    "DevGuide.md",
    "Ghidra/Configurations/Public_Release/src/global/docs/ChangeHistory.md",
    "Ghidra/Configurations/Public_Release/src/global/docs/WhatsNew.md",
    "Ghidra/Features/PyGhidra/README.md",
    "Ghidra/Features/PyGhidra/src/main/py/README.md",
    "Ghidra/RuntimeScripts/server/svrREADME.md",
    "Ghidra/RuntimeScripts/support/analyzeHeadlessREADME.md",
    "GhidraBuild/EclipsePlugins/GhidraDev/GhidraDevPlugin/README.md",
    "GhidraBuild/EclipsePlugins/GhidraSleighEditor/ghidra.xtext.sleigh/README.md",
)
"""Markdown notes kept from the tag. `GhidraDocs/GettingStarted.md` is in the `docs` tree."""
FETCH_PREFIXES = (*HELP_TOPICS, DOCS_PREFIX, *NOTE_FILES)
"""Prefixes the multi-path fetcher sparse-checkouts. `pdb` stays `PDB_SUBDIR` so its digest holds."""
EVIDENCE = ("LICENSE", "NOTICE")
COMMIT = "8ca9077040cc43cd790babcfccf19475622a3e9a"
LABEL = "Ghidra_12.2_build"
DATE = "2026-10-15"
SOURCES_PDB = tuple(Source(m, strip=0, subdir=PDB_SUBDIR) for m in REPO.mirrors)
SOURCES_HELP = tuple(Source(m, strip=0, subdir="Ghidra") for m in REPO.mirrors)
SOURCES_DOCS = tuple(Source(m, strip=0, subdir=DOCS_PREFIX) for m in REPO.mirrors)
SOURCES_NOTES = tuple(Source(m, strip=0, subdir="") for m in REPO.mirrors)

PIN = Pin(
    commit=COMMIT,
    label=LABEL,
    date=DATE,
    files_sha256="a2ce42e56ed311e9f355e3aa8e6d282aa66ab331372ad995d06ac988fd680d72",
    sources=SOURCES_PDB,
    refspec=LABEL,
    ref_kind=gitrefs.TAG,
    repository=REPO.name,
)
PIN_HELP = Pin(
    commit=COMMIT,
    label=LABEL,
    date=DATE,
    files_sha256="cf8e6ef481e335448e9e9fb06e9b796643a52d16cc73a0c4c9cf67af06b92413",
    sources=SOURCES_HELP,
    refspec=LABEL,
    ref_kind=gitrefs.TAG,
    repository=REPO.name,
)
PIN_DOCS = Pin(
    commit=COMMIT,
    label=LABEL,
    date=DATE,
    files_sha256="75f82757ea145ccd643a6a6c0d96521abec73f3eb5bd766bb05a9e5eea8e6dfd",
    sources=SOURCES_DOCS,
    refspec=LABEL,
    ref_kind=gitrefs.TAG,
    repository=REPO.name,
)
PIN_NOTES = Pin(
    commit=COMMIT,
    label=LABEL,
    date=DATE,
    files_sha256="1073f71bfbd1d6f99d324249729543d51503aab1c45e86151e1055304ba967b7",
    sources=SOURCES_NOTES,
    refspec=LABEL,
    ref_kind=gitrefs.TAG,
    repository=REPO.name,
)

LICENCE = Licence(
    spdx="Apache-2.0",
    redistribute="layer",
    attribution="Ghidra contributors; Apache-2.0",
    evidence=(
        "LICENSE of NationalSecurityAgency/ghidra at tag Ghidra_12.2_build (read 2026-12-20): the Apache License, "
        "Version 2.0; NOTICE at the same tag states the Ghidra software is released under the Apache License, "
        "Version 2.0; the GitHub repository metadata reports Apache-2.0."
    ),
)

_HTML = (".htm", ".html")
_HELP_PATH = re.compile(r"(?:^|/)src/main/help/help/topics/.+\.html?$", re.IGNORECASE)
_QUOTE = re.compile(r"(?i)</?blockquote\b[^<>]*>")
_HEADING = re.compile(r"(?is)<h([1-6])\b[^<>]*>(.*?)</h\1>")
_NAME = re.compile(r"""(?i)<a\s+(?:name|id)\s*=\s*["']([^"']+)["']""")
_NOTE_SET = frozenset(NOTE_FILES)
_DOCS_ROOT_HTML = frozenset({"CheatSheet.html", "GhidraCodingStandards.html", "GhidraFilesystemStorage.html"})
_DOCS_STEMS = frozenset({"GettingStarted", "CheatSheet", "GhidraCodingStandards", "GhidraFilesystemStorage"})
"""Stems the `docs` tree already aliases. A help page with the same stem is read by its path."""


def _norm(path: str) -> str:
    return path.replace("\\", "/").lstrip("/")


def _suffix(path: str) -> str:
    name = _norm(path).rsplit("/", 1)[-1]
    dot = name.rfind(".")
    return name[dot:].lower() if dot >= 0 else ""


def _stem_name(path: str) -> str:
    name = _norm(path).rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[0] if "." in name else name


def _without_suffix(path: str) -> str:
    path = _norm(path)
    return path[: -len(_suffix(path))] if _suffix(path) else path


def include(path: str) -> bool:
    """An HTML page directly in the PDB help folder (not its `images/`). Names are relative to `PDB_SUBDIR`."""
    path = _norm(path)
    return "/" not in path and _suffix(path) in _HTML


def include_help(path: str) -> bool:
    """A help HTML page under `Ghidra/**/src/main/help/help/topics/`. Images and other files are left out."""
    path = _norm(path)
    if path.startswith("GhidraBuild/"):
        return False
    return bool(_HELP_PATH.search(path)) and (path.startswith("Ghidra/") or "/src/main/help/help/topics/" in path)


def include_docs(path: str) -> bool:
    """GhidraDocs prose and SLEIGH HTML. Class slides, images, CSS and exercise files are left out."""
    path = _norm(path)
    rest = path[len(DOCS_PREFIX) + 1 :] if path.startswith(DOCS_PREFIX + "/") else path
    if rest.startswith("GhidraClass/") or rest.startswith("images/") or "/images/" in rest:
        return False
    if rest == "GettingStarted.md" or rest in _DOCS_ROOT_HTML:
        return True
    return rest.startswith("languages/") and _suffix(rest) in _HTML


def include_notes(path: str) -> bool:
    """A named Markdown note, keyed by its path in the repository."""
    return _norm(path) in _NOTE_SET


def fetch_pin(
    pin: Pin,
    include: Callable[[str], bool],
    expect: str | None,
    limits: fetch.Limits | None,
    throttle: fetch.Throttle | None,
) -> tuple[fetch.Fetched, dict[str, Any]]:
    """Fetch one tree. PDB stays one folder so its digest holds; other trees use prefixes or extra files."""
    subdir = pin.sources[0].subdir if pin.sources else PDB_SUBDIR
    if subdir == "Ghidra":
        fetcher = gitfetch.GitSubtree(HELP_TOPICS[0], "ghidrahelp", EVIDENCE, subdirs=HELP_TOPICS)
    elif subdir == DOCS_PREFIX:
        fetcher = gitfetch.GitSubtree(DOCS_PREFIX, "ghidrahelp", EVIDENCE)
    elif subdir == "":
        fetcher = gitfetch.GitSubtree(PDB_SUBDIR, "ghidrahelp", EVIDENCE, extra=NOTE_FILES)
    else:
        fetcher = gitfetch.GitSubtree(PDB_SUBDIR, "ghidrahelp", EVIDENCE)
    return fetcher(pin, include, expect, limits, throttle)


FETCH_PIN: FetchPin = fetch_pin


def _anchors(page: str) -> dict[str, str]:
    """Heading text -> the `<a name>` inside that heading, which the page's own links use."""
    found: dict[str, str] = {}
    for match in _HEADING.finditer(page):
        name = _NAME.search(match.group(2))
        if name:
            found[" ".join(re.sub(r"<[^<>]*>", "", match.group(2)).split())] = name.group(1)
    return found


def _html_doc(data: bytes, path: str, doc_id: str, repo_path: str) -> Doc:
    # The pages indent their sections with <blockquote>, which would turn each heading into quoted text.
    source = _QUOTE.sub("", decode(data, path))
    page = html.convert(source, path)
    doc = read_markdown(page.markdown.encode("utf-8"), doc_id, page.title or doc_id)
    names = _anchors(source)
    doc = replace(doc, sections=tuple(replace(s, anchor=names.get(s.title, s.anchor)) for s in doc.sections))
    return doc.with_meta(path=repo_path, licence="Apache-2.0")


def _md_doc(data: bytes, doc_id: str, repo_path: str) -> Doc:
    return read_markdown(data, doc_id).with_meta(path=repo_path, licence="Apache-2.0")


def _aliases(docs: tuple[Doc, ...], key: Callable[[Doc], str]) -> dict[str, str]:
    counts = Counter(key(doc) for doc in docs)
    found: dict[str, str] = {}
    for doc in docs:
        alias = key(doc)
        if alias and alias != doc.id and counts[alias] == 1:
            found[alias] = doc.id
    return found


def _build_html(
    files: Mapping[str, bytes],
    *,
    keep: Callable[[str], bool],
    doc_id: Callable[[str], str],
    repo_path: Callable[[str], str],
    alias_key: Callable[[Doc], str] | None,
) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        if not keep(path):
            skipped["not selected"] += 1
            continue
        try:
            docs.append(_html_doc(files[path], path, doc_id(path), repo_path(path)))
        except LibError:
            skipped["not UTF-8 text"] += 1
    built = tuple(docs)
    aliases = _aliases(built, alias_key) if alias_key is not None else {}
    return Build(built, aliases, skipped)


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    """PDB folder: ids are file stems (`LoadPDB`, `PDB`) so existing refs keep working."""

    def repo_path(path: str) -> str:
        path = _norm(path)
        return path if path.startswith(PDB_SUBDIR + "/") else f"{PDB_SUBDIR}/{path}"

    return _build_html(
        files,
        keep=lambda path: include(path) or (_norm(path).startswith(PDB_SUBDIR + "/") and _suffix(path) in _HTML),
        doc_id=_stem_name,
        repo_path=repo_path,
        alias_key=lambda doc: _without_suffix(str(doc.meta.get("path", ""))),
    )


def build_help(files: Mapping[str, bytes], pin: Pin) -> Build:
    """Help HTML: the id is the repository path without its extension."""

    def repo_path(path: str) -> str:
        path = _norm(path)
        return path if path.startswith("Ghidra/") else f"Ghidra/{path}"

    def doc_id(path: str) -> str:
        return _without_suffix(repo_path(path))

    return _build_html(
        files,
        keep=include_help,
        doc_id=doc_id,
        repo_path=repo_path,
        alias_key=lambda doc: (
            ""
            if _stem_name(str(doc.meta.get("path", ""))) in _DOCS_STEMS
            else _stem_name(str(doc.meta.get("path", "")))
        ),
    )


def build_docs(files: Mapping[str, bytes], pin: Pin) -> Build:
    """GhidraDocs: Markdown is read as Markdown; HTML uses the help conversion. Tag Markdown is kept, not a twin."""
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        if not include_docs(path):
            skipped["not selected"] += 1
            continue
        repo = _norm(path)
        if not repo.startswith(DOCS_PREFIX + "/"):
            repo = f"{DOCS_PREFIX}/{repo}"
        doc_id = _without_suffix(repo)
        try:
            if _suffix(path) == ".md":
                docs.append(_md_doc(files[path], doc_id, repo))
            else:
                docs.append(_html_doc(files[path], path, doc_id, repo))
        except LibError:
            skipped["not UTF-8 text"] += 1
    built = tuple(docs)
    return Build(built, _aliases(built, lambda doc: _stem_name(str(doc.meta.get("path", "")))), skipped)


def build_notes(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        if not include_notes(path):
            skipped["not selected"] += 1
            continue
        repo = _norm(path)
        try:
            docs.append(_md_doc(files[path], _without_suffix(repo), repo))
        except LibError:
            skipped["not UTF-8 text"] += 1
    built = tuple(docs)
    return Build(built, _aliases(built, lambda doc: _stem_name(str(doc.meta.get("path", "")))), skipped)


SPEC = Spec(
    name="ghidrahelp",
    title="Ghidra help, GhidraDocs and selected notes",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="pdb",
            title="Ghidra/Features/PDB help topics of NationalSecurityAgency/ghidra (HTML)",
            pins=(PIN,),
            include=include,
            build=build,
        ),
        TreeSpec(
            name="help",
            title="Ghidra module help topics of NationalSecurityAgency/ghidra (HTML)",
            pins=(PIN_HELP,),
            include=include_help,
            build=build_help,
        ),
        TreeSpec(
            name="docs",
            title="GhidraDocs prose and SLEIGH HTML of NationalSecurityAgency/ghidra",
            pins=(PIN_DOCS,),
            include=include_docs,
            build=build_docs,
        ),
        TreeSpec(
            name="notes",
            title="Selected Markdown notes of NationalSecurityAgency/ghidra",
            pins=(PIN_NOTES,),
            include=include_notes,
            build=build_notes,
        ),
    ),
    fetch_pin=FETCH_PIN,
    instructions=(
        "Ghidra 12.2 documentation from the user's imported copy: module help HTML (including Load PDB and symbol "
        "servers), GhidraDocs prose, SLEIGH HTML, and selected Markdown notes (GettingStarted, DevGuide, PyGhidra, "
        "analyzeHeadless, the Ghidra Server readme, WhatsNew, ChangeHistory, Eclipse plugin readmes). Loop: "
        "ghidrahelp_search('<words>') -> ghidrahelp_outline('LoadPDB') -> ghidrahelp_read('<ref>'). The PDB tree "
        "keeps file-stem ids (`LoadPDB`, `PDB`). Other trees use the repository path without its extension; a unique "
        "file stem also resolves. `interpreter` names two help pages, so use the path. A section is an id, an "
        "anchor, a heading or a unique part of one. Help describes what Ghidra does, not a third-party "
        "specification. "
        "Javadoc is not in this collection."
    ),
    example_refs=(
        "ghidrahelp:LoadPDB§Symbol Servers and Symbol Storage",
        "ghidrahelp:PDB",
        "ghidrahelp:GhidraDocs/GettingStarted",
        "ghidrahelp:Ghidra/Features/PyGhidra/src/main/help/help/topics/PyGhidra/interpreter",
    ),
)
