"""The repository must contain no document text beyond the RFC fixtures (AGENTS.md, "No document text in the tree").

The easy way to make a search test pass is to commit the PDF, and once it is in history the only repair is a
rewrite. ITU and USB-IF text cannot be redistributed; RFCs can, under the IETF Trust Legal Provisions, so
`tests/rfc/fixtures/library/` is the one place real text may live.

These are tripwires, not proofs. They catch a committed document binary, a prose-sized text file where only code
and measurements belong, a copyright notice that forbids reproduction pasted into a docstring or fixture, and a
fixture directory that stopped being RFCs. They cannot catch every possible copy; the honest statement of that
limit is here rather than in a claim of completeness. `tests/itu/test_license.py` is the narrower, older guard
over the itu package and its tests.
"""

from __future__ import annotations

from pathlib import Path

from repotree import ROOT, tree_files

ALLOWED = ROOT / "tests" / "rfc" / "fixtures" / "library"
GUARDS = {"test_license.py", "test_tree_licence.py"}

# Formats a publisher distributes a specification in; the tests build the bytes they need in memory instead.
BINARY_SUFFIXES = {
    ".pdf", ".doc", ".docx", ".epub", ".pdb", ".chm", ".zim", ".djvu", ".xls", ".xlsx", ".ppt", ".pptx",
    ".zip", ".gz", ".tgz", ".tar", ".7z",
}  # fmt: skip

# Notices that forbid reproduction, which only a copied document carries.
NOTICE_PHRASES = (
    "No part of this publication may be reproduced",
    "No part of this document may be reproduced",
    "reproduced or transmitted in any form",
)

PROSE_SUFFIXES = {".txt", ".xml", ".html", ".htm", ".xhtml", ".rst", ".csv"}
PROSE_LIMIT = 40_000
# Catalogues and measurements are data about documents, not their text; each collection keeps them under data/.
DATA_SUFFIXES = {".json", ".toml"}


def _inside(path: Path, folder: Path) -> bool:
    return folder in path.parents


def _outside_allowed() -> list[Path]:
    return [p for p in tree_files() if not _inside(p, ALLOWED)]


def _rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def test_no_document_binaries_anywhere_in_the_tree() -> None:
    offenders = [_rel(p) for p in tree_files() if p.suffix.lower() in BINARY_SUFFIXES]
    assert not offenders, f"document binaries may not be vendored; build the bytes in the test: {offenders}"


def test_no_prose_sized_text_outside_the_rfc_fixtures() -> None:
    """A big .txt/.xml/.html/.rst is where an extract lands; data files are measured separately."""
    offenders = [
        f"{_rel(p)} ({p.stat().st_size} bytes)"
        for p in _outside_allowed()
        if p.suffix.lower() in PROSE_SUFFIXES and p.stat().st_size > PROSE_LIMIT
    ]
    assert not offenders, f"text files over {PROSE_LIMIT} bytes are only allowed in {_rel(ALLOWED)}: {offenders}"


def test_data_files_live_in_a_data_directory_or_are_a_catalogue() -> None:
    """A JSON or TOML file in the package is a catalogue or a measurement; a large one elsewhere is suspect."""
    offenders = []
    for path in _outside_allowed():
        if path.suffix.lower() not in DATA_SUFFIXES or path.stat().st_size <= PROSE_LIMIT:
            continue
        if "data" in path.relative_to(ROOT).parts or path.name == "catalogue.json":
            continue
        offenders.append(f"{_rel(path)} ({path.stat().st_size} bytes)")
    assert not offenders, f"large data files belong under a data/ directory: {offenders}"


def test_no_copyright_notice_that_forbids_reproduction_is_pasted_in() -> None:
    offenders = []
    for path in _outside_allowed():
        if path.name in GUARDS or path.suffix not in {".py", ".md", ".toml", ".txt", ".json"}:
            continue
        body = path.read_text(encoding="utf-8", errors="replace")
        offenders += [f"{_rel(path)}: {phrase!r}" for phrase in NOTICE_PHRASES if phrase in body]
    assert not offenders, f"a notice that forbids reproduction means a copied document: {offenders}"


def test_the_guards_are_two_named_files_and_still_scanned_by_the_others() -> None:
    """Naming the phrases is how they are forbidden, so the guards cannot scan themselves; nothing else is exempt."""
    here = {p.name for p in tree_files() if p.suffix == ".py"}
    assert here >= GUARDS, "a guard was renamed: update GUARDS rather than widening the exception"
    assert "test_budget.py" in here, "the exclusion must be named files, not a directory"


def test_the_one_allowed_directory_holds_only_rfc_text_and_says_why() -> None:
    readme = (ALLOWED / "README.md").read_text(encoding="utf-8")
    assert "IETF Trust Legal Provisions" in readme
    stray = [
        _rel(p)
        for p in ALLOWED.rglob("*")
        if p.is_file() and p.name != "README.md" and p.suffix not in {".txt", ".xml", ".json"}
    ]
    assert not stray, f"{_rel(ALLOWED)} is for RFC mirrors and their indexes only: {stray}"
    mirrored = [p.name for p in (ALLOWED / "mirror").rglob("*") if p.is_file()]
    assert mirrored and all(name.startswith("rfc") for name in mirrored), mirrored


def test_no_test_needs_a_corpus_that_is_not_in_the_tree() -> None:
    """A test that needs a fetched PDF cannot run in CI, and a suite that skips quietly reports green."""
    offenders = [
        _rel(p)
        for p in (ROOT / "tests").glob("test_*.py")
        if p.name not in GUARDS and "corpus.require" in p.read_text(encoding="utf-8")
    ]
    assert not offenders, offenders
