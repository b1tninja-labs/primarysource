"""ROADMAP.md cannot name a test that does not exist.

The rule in the ROADMAP header: a row reads `[ok]` only when a named test would fail if the behaviour regressed.
The first half of that, that the named test is real, is mechanical. This reads every obligation table (first
column `Obligation`, with a `Status` column) and, for each `[ok]` row, requires at least one
`tests/<file>.py::<test>` reference; for every `[ok]` or `[part]` row with such references it requires that the
file exists and defines that exact name. A bare `::name` continues the test file of the reference before it, as
the rows are written; a `primarysource/<file>.py::<name>` reference is a code pointer and ends that run.

It checks existence, not strength: whether a test fails on a regression is shown by breaking the code, which no
test can do for itself. `pytest.fail` is used rather than `assert` so that `python -O` cannot turn it into a pass.
"""

from __future__ import annotations

import ast
import re

import pytest
from repotree import ROOT

REF = re.compile(r"((?:[\w.-]+/)+[\w.-]+\.py)(?:::(\w+))?|::(\w+)")
STATUSES = {"[ok]", "[part]", "[ ]", "[no]"}


def _cells(line: str) -> list[str]:
    bars = [i for i, ch in enumerate(line) if ch == "|" and (i == 0 or line[i - 1] != "\\")]
    return [line[bars[k] + 1 : bars[k + 1]].strip() for k in range(len(bars) - 1)]


def table_rows() -> list[tuple[int, str, str, str]]:
    """(line number, id, status, where) for every data row of every obligation table."""
    lines = (ROOT / "ROADMAP.md").read_text(encoding="utf-8").split(chr(10))
    found: list[tuple[int, str, str, str]] = []
    index = 0
    while index < len(lines):
        lines[index] = lines[index].rstrip(chr(13))
        if not lines[index].startswith("|"):
            index += 1
            continue
        start = index
        while index < len(lines) and lines[index].startswith("|"):
            index += 1
        table = lines[start:index]
        if len(table) < 3 or not all(c and set(c) <= set("-: ") for c in _cells(table[1])):
            continue
        header = [h.lower() for h in _cells(table[0])]
        if not header or header[0] not in {"obligation", "id"} or "status" not in header:
            continue
        status_at = header.index("status")
        where_at = status_at + 1
        for offset, line in enumerate(table[2:], start=start + 3):
            cells = _cells(line.rstrip(chr(13)))
            if len(cells) <= where_at:
                continue
            status = cells[status_at].strip("`").lower()
            found.append((offset, cells[0].strip("`"), status, " | ".join(cells[where_at:])))
    return found


def named_tests(where: str) -> list[tuple[str, str]]:
    """The (test file, test name) pairs a Where cell names; a continuation after a code path names nothing."""
    current = ""
    refs: list[tuple[str, str]] = []
    for match in REF.finditer(where):
        path, name, bare = match.group(1), match.group(2), match.group(3)
        if path:
            current = path if path.startswith("tests/") else ""
            if name and current:
                refs.append((current, name))
        elif bare and current:
            refs.append((current, bare))
    return refs


def _defined(path_text: str) -> set[str]:
    tree = ast.parse((ROOT / path_text).read_text(encoding="utf-8"))
    return {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)}


def test_the_matrix_is_found_and_every_status_is_known() -> None:
    found = table_rows()
    if len(found) < 50:
        pytest.fail(f"expected the obligation tables to hold well over 50 rows, found {len(found)}")
    unknown = [(n, i, s) for n, i, s, _ in found if s not in STATUSES]
    if unknown:
        pytest.fail(f"unknown status in ROADMAP.md: {unknown}")


def test_every_ok_row_names_tests_and_every_named_test_exists() -> None:
    cache: dict[str, set[str]] = {}
    problems: list[str] = []
    for line, row, status, where in table_rows():
        if status in {"[ ]", "[no]"}:
            continue
        refs = named_tests(where)
        if status == "[ok]" and not refs:
            problems.append(f"line {line} {row}: [ok] but no tests/<file>.py::<test> reference")
        for file, name in refs:
            if not (ROOT / file).is_file():
                problems.append(f"line {line} {row}: {file} does not exist")
                continue
            if file not in cache:
                cache[file] = _defined(file)
            if name not in cache[file]:
                problems.append(f"line {line} {row}: {file}::{name} is not defined")
    if problems:
        pytest.fail("ROADMAP.md names tests that do not exist:\n  " + "\n  ".join(problems))


def test_the_gate_reads_continuations_and_ignores_code_pointers() -> None:
    where = "`primarysource/a.py::helper`, `tests/test_x.py::test_one`, `::test_two`, "
    where += "`primarysource/b.py::other`, `::nope`"
    assert named_tests(where) == [("tests/test_x.py", "test_one"), ("tests/test_x.py", "test_two")]
