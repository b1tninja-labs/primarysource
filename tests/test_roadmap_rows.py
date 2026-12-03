"""The ROADMAP row gate: an `[ok]` row must name tests, and every test it names must exist."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ROADMAP = ROOT / "ROADMAP.md"
NAMED = re.compile(r"`(tests/[\w/.\-]+\.py)::(\w+)`")
CONTINUED = re.compile(r"`::(\w+)`")
# Rows that read `[ok]` while naming a test that does not exist, or no test at all, found when this gate was added.
# Each is a debt owed by the row's own owner: fix the row (name a test that exists, or demote it) and delete the
# entry here. The gate fails when an entry is no longer needed, so this list can only shrink.
KNOWN_STALE = frozenset(
    {
        "cl.terms_gate",
        "cl.localpdf_volume",
        "cl.reader_pdf_pages",
        "cve.sync_real",
        "cve.sync_delta_real",
        "col.gm_obd",
        "ia.series_admission",
    }
)
ROW = re.compile(r"^\| `(?P<id>[\w.]+)` \|(?P<rest>.*)$")


def ok_rows(text: str) -> list[tuple[str, str]]:
    """(row id, where-cell) for every table row whose status cell reads `[ok]`."""
    rows = []
    for line in text.splitlines():
        match = ROW.match(line)
        if match is None:
            continue
        cells = [cell.strip() for cell in match.group("rest").split("|")]
        if len(cells) >= 3 and cells[1] == "`[ok]`":
            rows.append((match.group("id"), "|".join(cells[2:])))
    return rows


def named_tests(where: str) -> list[tuple[str, str]]:
    """(file, test name) pairs; a bare `::name` continues the file named before it in the same cell."""
    out: list[tuple[str, str]] = []
    current = ""
    for token in re.finditer(r"`(tests/[\w/.\-]+\.py)(?:::(\w+))?`|`::(\w+)`", where):
        if token.group(1):
            current = token.group(1)
            if token.group(2):
                out.append((current, token.group(2)))
        elif current:
            out.append((current, token.group(3)))
    return out


def defined_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def test_the_parser_reads_ok_rows_and_continued_names() -> None:
    text = (
        "| `a.b` | spec | `[ok]` | `tests/x.py::one`, `::two`, `tests/y/z.py::three` |\n"
        "| `c.d` | spec | `[part]` | `tests/x.py::nope` |\n"
    )
    rows = ok_rows(text)
    assert [row_id for row_id, _ in rows] == ["a.b"]
    assert named_tests(rows[0][1]) == [("tests/x.py", "one"), ("tests/x.py", "two"), ("tests/y/z.py", "three")]


def row_problems() -> dict[str, list[str]]:
    problems: dict[str, list[str]] = {}
    cache: dict[str, set[str] | None] = {}
    rows = ok_rows(ROADMAP.read_text(encoding="utf-8"))
    assert rows, "no [ok] rows found: the parser or the table changed"
    for row_id, where in rows:
        named = named_tests(where)
        if not named:
            problems.setdefault(row_id, []).append("`[ok]` names no test")
        for file, name in named:
            if file not in cache:
                path = ROOT / file
                cache[file] = defined_names(path) if path.is_file() else None
            names = cache[file]
            if names is None:
                problems.setdefault(row_id, []).append(f"{file} does not exist")
            elif name not in names:
                problems.setdefault(row_id, []).append(f"{file} has no test {name}")
    return problems


def test_every_ok_row_names_a_test_that_exists() -> None:
    new = {row: lines for row, lines in row_problems().items() if row not in KNOWN_STALE}
    if new:
        report = "\n".join(f"{row}: {line}" for row, lines in new.items() for line in lines)
        pytest.fail("ROADMAP rows name tests that do not exist:\n" + report)


def test_the_known_stale_list_holds_only_rows_that_are_still_stale() -> None:
    fixed = sorted(KNOWN_STALE - row_problems().keys())
    assert not fixed, f"these rows are clean now, remove them from KNOWN_STALE: {fixed}"
