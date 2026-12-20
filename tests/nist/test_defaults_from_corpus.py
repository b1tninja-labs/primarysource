"""`primarysource nist status` builds `defaults.json` from a corpus and the server resolves bare names through it
(ns.defaults_written_from_corpus). The corpus, the OSCAL metadata and the listing are invented."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.nist.collection import main
from primarysource.nist.server import mcp as server_mcp

OSCAL = """<?xml version="1.0" encoding="UTF-8"?>
<catalog xmlns="http://csrc.nist.gov/ns/oscal/1.0">
  <metadata>
    <version>{version}</version>
    <revisions><revision><version>{version}</version><last-modified>2001-02-03</last-modified></revision></revisions>
    <prop name="publication-status" value="final"/>
    {framework}
  </metadata>
</catalog>
"""


def document(doc_id: str) -> dict:
    return {
        "doc_id": doc_id,
        "number": f"INVENTED {doc_id}",
        "title": "Invented",
        "date": "2001-02",
        "status": "final",
        "url": "https://example.invalid/d",
        "sha256": "0" * 64,
        "text_file": f"{doc_id}.txt",
        "sections": [],
    }


def listed(number: str, status: str, reason: str) -> dict:
    return {"series": "SP 999", "number": number, "status": status, "reason": reason}


def test_status_writes_defaults_from_the_corpus_and_the_server_resolves_through_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    ids = ["sp999-1r1", "sp999-1r2", "sp999-1r2-oscal", "sp999-1r2-low-oscal", "gadget-oscal"]
    (corpus / "index.json").write_text(
        json.dumps({"schema": 1, "documents": [document(d) for d in ids]}), encoding="utf-8"
    )
    for doc_id in ids:
        (corpus / f"{doc_id}.txt").write_text("Invented text\n", encoding="utf-8")
    for doc_id in ids[2:4]:
        (corpus / f"{doc_id}.xml").write_text(OSCAL.format(version="2.1.0", framework=""), encoding="utf-8")
    framework = '<prop name="framework-identifier" value="GADGET"/>'
    (corpus / "gadget-oscal.xml").write_text(OSCAL.format(version="3", framework=framework), encoding="utf-8")
    catalog = tmp_path / "catalog.json"
    entries = [
        listed("999-1 Rev. 2", "Final", "final and current"),
        listed("999-1 Rev. 1", "Withdrawn", "status Withdrawn"),
    ]
    catalog.write_text(json.dumps({"schema": 1, "entries": entries}), encoding="utf-8")
    monkeypatch.setenv("NISTLIB_CORPUS", str(corpus))

    server_mcp.SERVER.reset()
    with pytest.raises(LibError):
        server_mcp.SERVER.info("NIST SP 999-1")  # no defaults.json yet

    assert main(["status", str(corpus), str(catalog)]) == 0
    written = json.loads((corpus / "defaults.json").read_text(encoding="utf-8"))["defaults"]
    assert written == {
        "999-1": "sp999-1r2-oscal",
        "999-1 low": "sp999-1r2-low-oscal",
        "999-1 rev. 1": "sp999-1r1",
        "999-1 rev. 2": "sp999-1r2-oscal",
        "gadget": "gadget-oscal",
        "gadget 3.0": "gadget-oscal",
    }
    assert "999-1: sp999-1r2-oscal" in capsys.readouterr().out

    server_mcp.SERVER.reset()
    for name, doc_id in (
        ("NIST SP 999-1", "sp999-1r2-oscal"),
        ("SP 999-1 low", "sp999-1r2-low-oscal"),
        ("999-1r1", "sp999-1r1"),
        ("NIST SP 999-1 Revision 2", "sp999-1r2-oscal"),
        ("gadget", "gadget-oscal"),
    ):
        assert f"doc_id: {doc_id}\n" in server_mcp.SERVER.info(name), name
    server_mcp.SERVER.reset()
