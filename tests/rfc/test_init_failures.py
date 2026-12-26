"""`rfc init --content` reports downloads that failed and exits 1, with the network and the indexers stubbed."""

from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from primarysource.rfc import cli, graph, library
from primarysource.rfc.index import search as ix_search
from primarysource.rfc.sync import downloader, state


def _stub(monkeypatch: pytest.MonkeyPatch, statuses: dict[str, str]) -> list[str]:
    indexed: list[str] = []
    monkeypatch.setattr(state, "missing_docs", lambda conn, fmts, **_: list(statuses))
    monkeypatch.setattr(
        downloader, "fetch_docs", lambda conn, mirror, todo, fmts, **_: [(d, fmts[0], statuses[d]) for d in todo]
    )
    monkeypatch.setattr(ix_search, "build_chunks", lambda conn, mirror: indexed.append("sections"))
    monkeypatch.setattr(graph, "build", lambda conn: indexed.append("citations"))
    return indexed


def test_a_download_that_errored_is_listed_and_the_rest_is_still_indexed(monkeypatch: pytest.MonkeyPatch) -> None:
    indexed = _stub(monkeypatch, {"RFC1": "ok", "RFC2": "error: timed out", "RFC3": "missing upstream"})
    out = library.init_content(None, SimpleNamespace(mirror=None), "all", embed=False)
    assert out["txt_ok"] == 1 and indexed == ["sections", "citations"]
    assert out["errors"] == ["RFC2.txt: error: timed out", "RFC2.xml: error: timed out"]


def test_a_document_missing_upstream_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub(monkeypatch, {"RFC1": "ok", "RFC3": "missing upstream"})
    assert "errors" not in library.init_content(None, SimpleNamespace(mirror=None), "all", embed=False)


@pytest.mark.parametrize(("content", "code"), [({"errors": ["RFC2.txt: error: timed out"]}, 1), ({}, 0)])
def test_init_exits_1_only_when_a_download_failed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, content: dict[str, Any], code: int
) -> None:
    monkeypatch.setattr(cli, "_paths", lambda: SimpleNamespace(home=tmp_path))
    monkeypatch.setattr(cli, "_db", lambda paths: None)
    monkeypatch.setattr(cli, "_locked", lambda paths: nullcontext())
    monkeypatch.setattr(cli, "_legacy_hint", lambda: None)
    monkeypatch.setattr(library, "init_catalog", lambda conn, paths, **_: {})
    monkeypatch.setattr(library, "init_content", lambda conn, paths, scope, **_: dict(content))
    result = CliRunner().invoke(cli.app, ["init", "--content", "all", "--no-embed"])
    assert result.exit_code == code, result.output
    assert ("1 download(s) failed" in result.output) == bool(code)
