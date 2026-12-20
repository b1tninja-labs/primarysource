"""NVD and GitHub Advisories fetched by `sync`: the NVD's CVE API through an invented server, the advisory database
through a real git repository on this disk. No request leaves here, and neither source asks for a terms variable."""

from __future__ import annotations

import json
import shutil
import subprocess
import urllib.parse
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from primarysource.cve import config, store, sync
from primarysource.cve.errors import CvelibError
from primarysource.cve.sync import Response
from primarysource.settings import NetworkDisabled

from .test_enrich import GHSA, NVD_ONLY, OSV_ONLY, nvd_cve, osv

STAMP = "2026-02-01T11:30:00.000"
NOW = datetime(2026, 2, 1, 12, 0, tzinfo=UTC)


class NvdServer:
    """The CVE API 2.0 over invented records: `startIndex`, `resultsPerPage` and the last-modified window."""

    def __init__(self, *cves: Any) -> None:
        self.cves = list(cves)
        self.calls: list[tuple[str, dict[str, str]]] = []
        self.failures: list[str] = []

    def __call__(self, url: str, headers: dict[str, str]) -> Response:
        self.calls.append((url, dict(headers)))
        if self.failures:
            raise CvelibError(self.failures.pop(0) + f" fetching {url}", "Try again later.")
        query = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        chosen = self.cves
        if "lastModStartDate" in query:
            first, last = query["lastModStartDate"][:19], query["lastModEndDate"][:19]
            chosen = [c for c in chosen if first <= c["lastModified"][:19] <= last]
        start, size = int(query["startIndex"]), int(query["resultsPerPage"])
        page = chosen[start : start + size]
        body = {
            "resultsPerPage": len(page),
            "startIndex": start,
            "totalResults": len(chosen),
            "format": "NVD_CVE",
            "version": "2.0",
            "timestamp": STAMP,
            "vulnerabilities": [{"cve": c} for c in page],
        }
        return Response(200, json.dumps(body).encode(), Message())

    def queries(self) -> list[dict[str, str]]:
        return [
            {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
            for url, _ in self.calls
        ]


def cve(number: int, modified: str = "2026-01-05T00:00:00.000") -> Any:
    return nvd_cve(f"CVE-2025-{number}", modified=modified)


def run(server: NvdServer, now: datetime = NOW, **options: Any) -> tuple[str, list[float]]:
    pauses: list[float] = []
    conn = store.open_write()
    try:
        outcome = sync.sync_nvd(conn, (), server, sleep=pauses.append, now=now, **options)
        conn.commit()
    finally:
        conn.close()
    return outcome, pauses


def held() -> dict[str, str]:
    conn = store.open_read()
    try:
        return store.existing_updated(conn, "nvd")
    finally:
        conn.close()


def test_a_first_run_pages_through_every_record_and_pauses_for_the_rate_limit(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sync, "NVD_PAGE", 2)
    server = NvdServer(*(cve(n) for n in (3001, 3002, 3003, 3004, 3005)))
    outcome, pauses = run(server)
    assert outcome == "5 records read, 5 written"
    assert [q["startIndex"] for q in server.queries()] == ["0", "2", "4"]
    assert all("lastModStartDate" not in q for q in server.queries())
    assert sorted(held()) == [f"CVE-2025-{n}" for n in (3001, 3002, 3003, 3004, 3005)]
    assert pauses == [6.5, 6.5], "5 requests per 30 seconds without a key: a pause between pages, none after the last"
    assert all("apiKey" not in headers for _, headers in server.calls)


@pytest.mark.parametrize("variable", ["NVD_API_KEY", "PRIMARYSOURCE_CVE_NVD_API_KEY"])
def test_an_api_key_is_sent_as_a_header_and_shortens_the_pause(
    home: Path, monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    monkeypatch.setattr(sync, "NVD_PAGE", 1)
    monkeypatch.setenv(variable, "invented-key")
    server = NvdServer(cve(3001), cve(3002))
    _, pauses = run(server)
    assert [headers for _, headers in server.calls] == [{"apiKey": "invented-key"}] * 2
    assert pauses == [0.7]


def test_no_api_key_and_no_terms_variable_are_needed(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("NVD_API_KEY", "PRIMARYSOURCE_CVE_NVD_API_KEY", "PRIMARYSOURCE_CVE_ACCEPT_TERMS"):
        monkeypatch.delenv(name, raising=False)
    outcome, _ = run(NvdServer(cve(3001)))
    assert outcome == "1 records read, 1 written"


def test_a_later_run_asks_only_for_what_changed_and_never_rolls_a_record_back(home: Path) -> None:
    server = NvdServer(cve(3001), cve(3002))
    run(server)
    again, _ = run(server, now=NOW + timedelta(hours=1))
    assert again == "unchanged: synced under two hours ago"
    assert len(server.calls) == 1, "no request within two hours of the last"
    server.cves = [
        cve(3001, modified="2026-02-02T00:00:00.000"),
        cve(3002),
        cve(3003, modified="2026-02-02T01:00:00.000"),
    ]
    later = NOW + timedelta(days=2)
    outcome, _ = run(server, now=later)
    query = server.queries()[-1]
    assert query["lastModStartDate"] == "2026-02-01T11:30:00.000Z"
    assert query["lastModEndDate"] == "2026-02-03T12:00:00.000Z"
    assert outcome == "2 records read, 2 written", "3002 did not change, so it was not asked for"
    assert held()["CVE-2025-3001"].startswith("2026-02-02")
    older = NvdServer(cve(3001, modified="2026-01-01T00:00:00.000"))
    outcome, _ = run(older, now=later + timedelta(days=1), full=True)
    assert outcome == "1 records read, 0 written"
    assert held()["CVE-2025-3001"].startswith("2026-02-02")


def test_a_gap_over_the_apis_window_is_asked_for_in_windows_of_at_most_119_days(home: Path) -> None:
    server = NvdServer(cve(3001))
    run(server)
    server.calls.clear()
    run(server, now=NOW + timedelta(days=300))
    windows = [
        (
            datetime.fromisoformat(q["lastModStartDate"].replace("Z", "+00:00")),
            datetime.fromisoformat(q["lastModEndDate"].replace("Z", "+00:00")),
        )
        for q in server.queries()
    ]
    assert len(windows) == 3
    assert all(end - start <= timedelta(days=119) for start, end in windows)
    assert windows[1][0] == windows[0][1] and windows[2][0] == windows[1][1]
    assert windows[-1][1] == NOW + timedelta(days=300)


def test_a_gap_over_a_year_is_a_full_pull(home: Path) -> None:
    server = NvdServer(cve(3001))
    run(server)
    server.calls.clear()
    run(server, now=NOW + timedelta(days=400))
    assert "lastModStartDate" not in server.queries()[0]


def test_a_rate_limited_request_is_retried_after_a_pause_and_other_errors_are_not(home: Path) -> None:
    server = NvdServer(cve(3001))
    server.failures = ["HTTP 429"]
    outcome, pauses = run(server)
    assert outcome == "1 records read, 1 written"
    assert pauses == [30.0]
    broken = NvdServer(cve(3001))
    broken.failures = ["HTTP 404"]
    with pytest.raises(CvelibError, match="HTTP 404"):
        run(broken, now=NOW + timedelta(days=500))
    assert len(broken.calls) == 1


def test_a_reply_that_is_not_the_api_format_fails_the_source_and_keeps_what_was_loaded(home: Path) -> None:
    run(NvdServer(cve(3001)))

    def odd(url: str, headers: dict[str, str]) -> Response:
        return Response(200, b'{"unexpected": true}', Message())

    results = sync.sync(["nvd"], fetch=odd, sleep=lambda _: None, force=True)
    assert results["nvd"].startswith("FAILED")
    assert list(held()) == ["CVE-2025-3001"]


@pytest.mark.parametrize("source", ["nvd", "github"])
def test_offline_stops_a_fetched_optional_source_before_any_request_or_file(
    home: Path, monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_CVE_NETWORK", "offline")
    server = NvdServer(cve(3001))
    with pytest.raises(NetworkDisabled):
        sync.sync([source], fetch=server)
    assert server.calls == []
    assert not config.index_path().exists()


# --- the GitHub advisory database, through a real repository on this disk -----------------------------------------

GIT = shutil.which("git") or "git"
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def git(repo: Path, *args: str) -> None:
    done = subprocess.run(  # noqa: S603 - git, on a repository this test just made
        [GIT, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr


def publish(repo: Path, folder: str, document: Mapping[str, Any]) -> None:
    target = repo / "advisories" / folder / "2026" / "01" / str(document["id"])
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{document['id']}.json").write_text(json.dumps(document), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", f"add {document['id']}")


@needs_git
def test_the_advisory_database_is_cloned_sparsely_and_updated_in_place(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "-q")
    publish(upstream, "github-reviewed", osv(GHSA, [OSV_ONLY]))
    publish(upstream, "unreviewed", osv("GHSA-unrv-unrv-unrv", ["CVE-2025-4999"]))
    monkeypatch.setattr(config, "ADVISORY_REPO_URL", upstream.as_uri())
    results = sync.sync(["github"])
    assert results["github"].startswith("ok: 1 of 1 advisories, 1 CVEs"), results
    checkout = config.advisory_repo_dir()
    assert (checkout / ".git").is_dir()
    assert not (checkout / "advisories" / "unreviewed").exists(), "only the reviewed advisories are checked out"
    conn = store.open_read()
    try:
        assert sorted(store.existing_updated(conn, "github")) == [OSV_ONLY]
        row = store.source_row(conn, "github")
        assert row is not None and len(str(row["version"])) == 40
    finally:
        conn.close()
    publish(upstream, "github-reviewed", osv("GHSA-dddd-eeee-ffff", ["CVE-2025-4001"]))
    again = sync.sync(["github"])
    assert again["github"].startswith("ok: 2 of 2 advisories, 2 CVEs"), again
    conn = store.open_read()
    try:
        assert sorted(store.existing_updated(conn, "github")) == [OSV_ONLY, "CVE-2025-4001"]
    finally:
        conn.close()


def test_a_named_optional_source_with_files_needs_no_network(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_CVE_NETWORK", "offline")
    from .test_enrich import advisory_tree, nvd_feed

    feed = nvd_feed(tmp_path / "feed.json", nvd_cve(NVD_ONLY))
    tree = advisory_tree(tmp_path / "ghsa", osv(GHSA, [OSV_ONLY]))
    results = sync.sync(["nvd", "github"], nvd_feeds=[feed], github_advisories=tree)
    assert all(value.startswith("ok:") for value in results.values()), results
