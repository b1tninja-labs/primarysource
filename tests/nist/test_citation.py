"""Every nist tool answer that quotes or points into a document names its number, and so its edition (ns.citation).
Invented documents only; the shipped `sources.toml` is read for its numbers, not for any text."""

from __future__ import annotations

import json
import re
import tomllib
from collections import Counter
from pathlib import Path

import pytest

from primarysource.nist.collection import main
from primarysource.nist.paths import PACKAGE_DATA
from primarysource.nist.server import mcp as server_mcp

COMMIT = "0123456789abcdef0123456789abcdef01234567"
PDF_NUMBER = "NIST SP 999-1 Rev. 2"
OSCAL_NUMBER = "NIST SP 999-1 Rev. 2 (OSCAL)"


def entry(doc_id: str, number: str, url: str) -> dict:
    return {
        "doc_id": doc_id,
        "number": number,
        "title": "Invented",
        "date": "2000-01",
        "status": "final",
        "url": url,
        "sha256": "0" * 64,
        "text_file": f"{doc_id}.txt",
        "sections": [{"id": "1", "heading": "Zebras", "start_line": 1, "end_line": 4}],
    }


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    documents = [
        entry("sp999-1r2", PDF_NUMBER, "https://example.invalid/a.pdf"),
        entry("sp999-1r2-oscal", OSCAL_NUMBER, f"https://x.invalid/usnistgov/oscal-content/{COMMIT}/c.xml"),
    ]
    (tmp_path / "index.json").write_text(json.dumps({"schema": 1, "documents": documents}), encoding="utf-8")
    for document in documents:
        (tmp_path / document["text_file"]).write_text("1 Zebras\nquokka one\nquokka two\nquokka three\n", "utf-8")
    monkeypatch.setenv("NISTLIB_CORPUS", str(tmp_path))
    assert main(["index"]) == 0
    server_mcp.SERVER.reset()
    yield server_mcp.SERVER
    server_mcp.SERVER.reset()


def cite_line(text: str) -> str:
    return next(line for line in text.splitlines() if line.startswith("cite: "))


def test_every_tool_path_names_the_number_of_what_it_quotes(served) -> None:  # type: ignore[no-untyped-def]
    for doc_id, number in (("sp999-1r2", PDF_NUMBER), ("sp999-1r2-oscal", OSCAL_NUMBER)):
        release = f" (oscal-content {COMMIT[:12]})" if doc_id.endswith("oscal") else ""
        assert cite_line(served.read(doc_id, section="1")) == f"cite: {number} §1{release}"
        assert cite_line(served.read(doc_id, lines="2-3")) == f"cite: {number}, lines 2-3{release}"
        cut = served.read(f"{doc_id}§1", max_tokens=1)
        assert cite_line(cut) == f"cite: {number} §1{release}" and "next: " in cut
        rest = re.search(r"^next: (.+)$", cut, re.M)
        assert rest is not None and number in cite_line(served.read(rest[1]))
        assert served.cite(doc_id, "1").splitlines()[0] == f"{number} §1{release}"
        assert served.cite(f"{doc_id}:2-3").splitlines()[0] == f"{number}, lines 2-3{release}"
        assert served.cite(doc_id).splitlines()[0] == f"{number}{release}"
        assert served.outline(doc_id).splitlines()[0].startswith(f"{number}, ")
        assert f"number: {number}" in served.info(doc_id)
        hit = next(line for line in served.search("quokka", doc=doc_id).splitlines() if line.startswith(doc_id))
        assert hit.endswith(f"  {number}")


def test_every_shipped_number_carries_the_revision_in_its_id_and_names_one_document() -> None:
    raw = tomllib.loads((PACKAGE_DATA / "sources.toml").read_text(encoding="utf-8"))
    entries = [*raw["source"], *raw["oscal"]]
    short = []
    for source in entries:
        wanted = re.findall(r"\d+", source["doc_id"])
        printed = iter(re.findall(r"\d+", source["number"]))
        if not all(digits in printed for digits in wanted):  # the id's digits, in order, within the number's
            short.append((source["doc_id"], source["number"]))
    assert not short
    assert not [number for number, count in Counter(s["number"] for s in entries).items() if count > 1]
