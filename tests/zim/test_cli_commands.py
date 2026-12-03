"""The CLI commands whose output no libzim-backed test reaches: `resolve`, `outline`, `links`, `catalog`, `get` and
`outdated`. The service and the catalogue are replaced by invented payloads, so these run with no libzim and no
network; they pin the command wiring (arguments passed through, the human text, `--json`, the exit code)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from primarysource.zim import catalog, cli, library, service

FRESH = {"date": "2026-10-01", "age_days": 12, "stale": False}


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def entry(name: str, date: str, *, mb: float = 2.0, articles: int = 7) -> catalog.CatalogEntry:
    return catalog.CatalogEntry(
        name=name,
        title=f"{name} title",
        date=date,
        language="eng",
        summary="invented",
        creator="tests",
        articles=articles,
        approx_bytes=int(mb * 1e6),
        url=f"https://download.kiwix.org/zim/{name}_{date[:7]}.zim",
        tags=("demo",),
    )


def book(name: str, date: str) -> library.Book:
    return library.Book(
        name=name,
        title=name,
        date=date,
        language="eng",
        creator="",
        publisher="",
        description="",
        tags=(),
        license="",
        source="",
        path=Path(f"{name}_{date}.zim"),
        uuid="u",
        articles=1,
        size=1,
        has_fulltext=True,
        has_titles=True,
    )


def test_resolve_passes_the_name_and_prints_the_row_and_the_version(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[str] = []

    def fake(name: str) -> dict[str, Any]:
        seen.append(name)
        return {
            "name": "acme_en_widgets",
            "family": "acme",
            "title": "Acme Widgets Docs",
            "search": "full-text",
            "articles": 12,
            "size_bytes": 3_000_000,
            "freshness": FRESH,
            "version": {"upstream": "2.1.0", "selected": "newest installed"},
            "other_versions": ["1.9.0"],
        }

    monkeypatch.setattr(service, "resolve", fake)
    code, out, _ = run(capsys, "resolve", "acme")
    assert code == 0 and seen == ["acme"]
    assert "Acme Widgets Docs" in out and "upstream version: 2.1.0 (newest installed); also installed: 1.9.0" in out
    code, out, _ = run(capsys, "resolve", "acme", "--json")
    assert json.loads(out)["version"]["upstream"] == "2.1.0"


def test_outline_of_an_article_and_of_a_library_pass_every_option_through(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[Any, ...]] = []

    def fake(ref: str, library: str, start: int, limit: int, prefix: str) -> dict[str, Any]:
        calls.append((ref, library, start, limit, prefix))
        if prefix:
            return {
                "library": "acme_en_widgets",
                "freshness": FRESH,
                "entries": [{"ref": "acme_en_widgets§guide/a", "title": "A guide"}],
                "next": 10,
            }
        return {
            "ref": ref,
            "title": "Config",
            "total": 2,
            "outline": [{"text": "Timeouts", "level": 2, "anchor": "timeouts"}, {"text": "spin()", "kind": "def"}],
        }

    monkeypatch.setattr(service, "outline", fake)
    code, out, _ = run(capsys, "outline", "acme§guide/config")
    assert code == 0 and "acme§guide/config  Config  [2 rows]" in out
    assert " Timeouts  #timeouts" in out and "spin()  (definition)" in out
    code, out, _ = run(capsys, "outline", "acme", "--prefix", "guide/", "--start", "5", "--limit", "10")
    assert "acme_en_widgets§guide/a  A guide" in out and "next: start=10" in out
    assert calls[1] == ("acme", "", 5, 10, "guide/")


def test_links_say_which_targets_are_not_in_the_zim(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake(ref: str, library: str, limit: int, *, start: int) -> dict[str, Any]:
        assert (ref, limit, start) == ("acme§guide/config", 5, 0)
        return {
            "ref": ref,
            "total": 3,
            "links": [
                {"text": "inside", "ref": "acme_en_widgets§guide/a", "in_zim": True},
                {"text": "gone", "ref": "acme_en_widgets§guide/zzz", "in_zim": False},
                {"text": "web", "url": "https://example.org/x"},
            ],
        }

    monkeypatch.setattr(service, "links", fake)
    code, out, _ = run(capsys, "links", "acme§guide/config", "--limit", "5")
    assert code == 0 and "[3 links]" in out
    assert "inside  ->  acme_en_widgets§guide/a\n" in out
    assert "gone  ->  acme_en_widgets§guide/zzz  (not in this ZIM)" in out
    assert "web  ->  https://example.org/x" in out


def test_catalog_needs_a_query_or_a_tag_and_shows_only_the_newest_edition_of_each_name(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, err = run(capsys, "catalog")
    assert code == 2 and "give a search query or --tag" in err

    asked: dict[str, Any] = {}

    def fake_query(text: str = "", **kwargs: Any) -> tuple[list[catalog.CatalogEntry], int]:
        asked.update(text=text, **kwargs)
        rows = [entry("devdocs_en_acme", "2026-08-01"), entry("devdocs_en_acme", "2026-10-01", mb=0.6, articles=59)]
        return rows, 2

    monkeypatch.setattr(catalog, "query", fake_query)
    code, out, _ = run(capsys, "catalog", "acme", "--tag", "devdocs", "--count", "5", "--max-mb", "1")
    assert code == 0 and asked["tag"] == "devdocs" and asked["count"] == 5 and asked["max_bytes"] == 1_000_000
    assert "devdocs_en_acme  devdocs_en_acme title  [2026-10-01; ~0.6 MB; 59 articles]" in out
    assert "2026-08-01" not in out and "(1 shown of 2 catalogue entries" in out
    code, out, _ = run(capsys, "catalog", "acme", "--json")
    assert [e["date"] for e in json.loads(out)["entries"]] == ["2026-10-01"]


def test_catalog_refresh_and_offline_cannot_be_combined(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "catalog", "--refresh", "--offline")
    assert code == 2 and "choose one" in err


def test_get_downloads_the_newest_edition_and_says_what_happened(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    got: list[Any] = []
    target = home / "zim" / "devdocs_en_acme_2026-10.zim"

    def fake_download(chosen: catalog.CatalogEntry, directory: Path, **kwargs: Any) -> catalog.Downloaded:
        got.append((chosen.date, directory, kwargs["replace"]))
        kwargs["progress"](6_000_000, 6_000_000)
        return catalog.Downloaded(target, "replaced")

    monkeypatch.setattr(catalog, "editions_of", lambda name: [entry(name, "2026-08-01"), entry(name, "2026-10-01")])
    monkeypatch.setattr(catalog, "download_result", fake_download)
    monkeypatch.setattr(library, "read_book", lambda path: object())
    monkeypatch.setattr(service, "licence_note", lambda b: "invented licence")
    code, out, err = run(capsys, "get", "devdocs_en_acme", "--replace")
    assert code == 0 and got[0][0] == "2026-10-01" and got[0][2] is True
    assert "verified (SHA-256) and replaced: " in out and "licence: invented licence" in out
    assert "6.0 / 6.0 MB" in err and "devdocs_en_acme 2026-10-01" in err


def test_get_of_a_name_the_catalogue_lacks_names_the_remedy(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(catalog, "editions_of", lambda name: [])
    code, _, err = run(capsys, "get", "nonesuch")
    assert code == 2 and "has no ZIM named 'nonesuch'" in err and "primarysource zim catalog <words>" in err


def test_outdated_compares_each_installed_name_with_the_newest_catalogue_edition(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    installed = [
        book("devdocs_en_old", "2026-01-01"),
        book("devdocs_en_old", "2026-03-01"),
        book("devdocs_en_new", "2026-10-01"),
        book("devdocs_en_lost", "2026-10-01"),
        book("devdocs_en_undated", ""),
    ]
    editions = {
        "devdocs_en_old": [entry("devdocs_en_old", "2026-02-01"), entry("devdocs_en_old", "2026-09-01")],
        "devdocs_en_new": [entry("devdocs_en_new", "2026-10-01")],
        "devdocs_en_lost": [],
        "devdocs_en_undated": [entry("devdocs_en_undated", "2026-09-01")],
    }
    monkeypatch.setattr(library, "scan", lambda *a, **k: library.Scan(books=installed))
    monkeypatch.setattr(catalog, "editions_of", lambda name: editions[name])
    code, out, _ = run(capsys, "outdated")
    lines = {line.split()[0]: line for line in out.splitlines()}
    assert code == 0
    assert lines["devdocs_en_old"].endswith("installed 2026-03-01  catalogue 2026-09-01  NEWER AVAILABLE")
    assert lines["devdocs_en_new"].endswith("current")
    assert lines["devdocs_en_lost"].endswith("catalogue None  not in catalogue")
    assert lines["devdocs_en_undated"].endswith("date unknown, cannot compare")
    code, out, _ = run(capsys, "outdated", "--json")
    rows = {r["name"]: r for r in json.loads(out)["rows"]}
    assert rows["devdocs_en_old"]["outdated"] is True and rows["devdocs_en_new"]["outdated"] is False
    assert rows["devdocs_en_undated"]["outdated"] is None
