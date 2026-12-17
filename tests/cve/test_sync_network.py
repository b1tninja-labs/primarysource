"""The sync's network path against invented upstreams, and the settings that gate it. No request leaves here."""

from __future__ import annotations

import io
import json
import shutil
import sqlite3
import subprocess
import urllib.request
import zipfile
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path

import pytest

from primarysource.cve import config, service, store, sync
from primarysource.cve.errors import CvelibError
from primarysource.cve.parse import Record
from primarysource.cve.sync import Response
from primarysource.errors import LibError
from primarysource.settings import NetworkDisabled

from .conftest import KERNEL_BACKPORT_ID, KERNEL_ID, WEB_ID, cve_doc, cvelist_zip, fake_fetch, kernel_tree

BASELINE_URL = "https://example.invalid/all_CVEs_at_midnight.zip"
DELTA_URL = "https://example.invalid/delta_CVEs_at_now.zip"
NEW_ID = "CVE-2026-7001"
NEW_URL = f"https://example.invalid/raw/{NEW_ID}.json"


def _ok(body: bytes) -> Response:
    return Response(200, body, Message())


def _delta_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            f"cves/2026/7xxx/{NEW_ID}.json", json.dumps(cve_doc(NEW_ID, text="Arrived by the delta zip."))
        )
    return buffer.getvalue()


class FakeUpstream:
    """A release listing, its two assets and a delta log; every request is recorded."""

    def __init__(self, tmp_path: Path, published_at: str) -> None:
        source = tmp_path / "upstream"
        source.mkdir()
        self.zip = cvelist_zip(source)
        self.published_at = published_at
        self.requests: list[str] = []
        self.downloads: list[str] = []
        self.delta_log: list[dict[str, object]] = []
        self.single: dict[str, bytes] = {}

    def fetch(self, url: str, headers: dict[str, str]) -> Response:
        self.requests.append(url)
        if url == config.CVELIST_RELEASE_API:
            release = {
                "tag_name": "cve_2026-01-02_0000Z",
                "published_at": self.published_at,
                "assets": [
                    {"name": "2026-01-02_all_CVEs_at_midnight.zip.zip", "browser_download_url": BASELINE_URL},
                    {"name": "2026-01-02_delta_CVEs_at_1200Z.zip", "browser_download_url": DELTA_URL},
                ],
            }
            return _ok(json.dumps(release).encode())
        if url == DELTA_URL:
            return _ok(_delta_zip())
        if url == config.CVELIST_DELTA_LOG:
            return _ok(json.dumps(self.delta_log).encode())
        if url in self.single:
            return _ok(self.single[url])
        raise AssertionError(f"unexpected request {url}")

    def download(self, url: str, target: Path) -> None:
        self.downloads.append(url)
        assert url == BASELINE_URL
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.zip, target)


def _now() -> str:
    return (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_the_baseline_path_downloads_the_zip_applies_the_delta_and_records_the_release(
    home: Path, tmp_path: Path
) -> None:
    upstream = FakeUpstream(tmp_path, _now())
    conn = store.open_write()
    outcome = sync.sync_cvelist(conn, fetch=upstream.fetch, download=upstream.download, force=True)
    assert outcome.startswith("baseline cve_2026-01-02_0000Z: 5 records read")
    assert upstream.downloads == [BASELINE_URL]
    assert upstream.requests == [config.CVELIST_RELEASE_API, DELTA_URL]
    ids = {row[0] for row in conn.execute("SELECT cve FROM record WHERE source='cvelist'")}
    assert WEB_ID in ids and NEW_ID in ids, "the baseline's records and the delta zip's record are both loaded"
    row = store.source_row(conn, "cvelist")
    assert row is not None
    assert (row["state"], row["version"], row["upstream_date"]) == (
        "ok",
        "cve_2026-01-02_0000Z",
        upstream.published_at,
    )
    assert row["records"] == len(ids)
    assert list((config.raw_dir() / "cvelist").iterdir()) == [], "the downloaded zips are removed after loading"
    conn.close()


def test_a_second_sync_reads_the_delta_log_and_fetches_only_the_changed_files(home: Path, tmp_path: Path) -> None:
    upstream = FakeUpstream(tmp_path, _now())
    conn = store.open_write()
    sync.sync_cvelist(conn, fetch=upstream.fetch, download=upstream.download, force=True)
    upstream.requests.clear()
    upstream.downloads.clear()

    changed = cve_doc(WEB_ID, text="Rewritten by a later delta.", updated="2026-02-01T00:00:00.000Z")
    upstream.single[NEW_URL] = json.dumps(changed).encode()
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    upstream.delta_log = [{"fetchTime": stamp, "new": [], "updated": [{"githubLink": NEW_URL}]}]

    outcome = sync.sync_cvelist(conn, fetch=upstream.fetch, download=upstream.download)
    assert outcome == "delta: 1 changed, 1 written"
    assert upstream.downloads == [], "no baseline is downloaded when a delta will do"
    assert upstream.requests == [config.CVELIST_DELTA_LOG, NEW_URL]
    description = conn.execute(
        "SELECT description FROM record WHERE cve=? AND source='cvelist'", (WEB_ID,)
    ).fetchone()
    assert description[0] == "Rewritten by a later delta."
    conn.close()


def test_a_release_without_a_baseline_asset_is_an_error_with_a_hint(home: Path, tmp_path: Path) -> None:
    def fetch(url: str, headers: dict[str, str]) -> Response:
        return _ok(json.dumps({"tag_name": "x", "assets": []}).encode())

    conn = store.open_write()
    with pytest.raises(CvelibError) as caught:
        sync.sync_cvelist(conn, fetch=fetch, force=True)
    assert "no baseline asset" in caught.value.message and caught.value.hint
    conn.close()


# --- the network and read-only settings ---------------------------------------------------------------------------


@pytest.fixture
def requests_are_failures(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Any request the sync makes lands here instead of reaching urllib or git."""
    seen: list[str] = []

    def refuse(*args: object, **kwargs: object) -> None:
        seen.append(repr(args))
        raise AssertionError("a request was made")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    return seen


@pytest.mark.parametrize("variable", ["CVELIB_NETWORK", "PRIMARYSOURCE_CVE_NETWORK", "PRIMARYSOURCE_NETWORK"])
def test_offline_stops_a_network_sync_before_any_request(
    home: Path, monkeypatch: pytest.MonkeyPatch, requests_are_failures: list[str], variable: str
) -> None:
    monkeypatch.setenv(variable, "offline")
    for source in config.SOURCES:
        with pytest.raises(NetworkDisabled) as caught:
            sync.sync([source])
        assert variable in caught.value.message
        assert caught.value.hint
    assert requests_are_failures == []
    assert not config.index_path().exists(), "nothing was opened, let alone marked syncing"


def test_the_fetchers_refuse_on_their_own_when_offline(
    home: Path, monkeypatch: pytest.MonkeyPatch, requests_are_failures: list[str]
) -> None:
    monkeypatch.setenv("CVELIB_NETWORK", "offline")
    with pytest.raises(NetworkDisabled):
        sync.http_fetch(config.KEV_URL, {})
    with pytest.raises(NetworkDisabled):
        sync.http_download(BASELINE_URL, home / "x.zip")
    with pytest.raises(NetworkDisabled):
        sync.update_kernel_repo(home / "repo", force=True)
    assert requests_are_failures == []


def test_offline_still_ingests_a_local_tree_and_a_local_zip(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, requests_are_failures: list[str]
) -> None:
    monkeypatch.setenv("CVELIB_NETWORK", "offline")
    source = tmp_path / "src"
    source.mkdir()
    results = sync.sync(
        ["kernel", "cvelist"], kernel_tree=kernel_tree(source), cvelist_zip=cvelist_zip(source), force=True
    )
    assert all(value.startswith("ok:") for value in results.values()), results
    assert requests_are_failures == []


def test_read_only_refuses_every_sync_even_a_local_one(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, requests_are_failures: list[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_CVE_READONLY", "1")
    source = tmp_path / "src"
    source.mkdir()
    with pytest.raises(NetworkDisabled) as caught:
        sync.sync(["kernel"], kernel_tree=kernel_tree(source))
    assert "PRIMARYSOURCE_CVE_READONLY" in caught.value.message
    assert not config.index_path().exists()


def test_a_misspelt_network_setting_is_an_error_not_a_fetch(
    home: Path, monkeypatch: pytest.MonkeyPatch, requests_are_failures: list[str]
) -> None:
    monkeypatch.setenv("CVELIB_NETWORK", "ofline")
    with pytest.raises(LibError) as caught:
        sync.sync(["kev"])
    assert "CVELIB_NETWORK" in caught.value.message
    assert requests_are_failures == []


def test_the_cli_exits_2_with_the_remedy_when_offline(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from primarysource.cve.cli import main

    monkeypatch.setenv("CVELIB_NETWORK", "offline")
    assert main(["sync", "--source", "kev"]) == 2
    err = capsys.readouterr().err
    assert "CVELIB_NETWORK=offline" in err and "hint:" in err


# --- the kernel index is updated in place ----------------------------------------------------------------------


def _kernel_state(conn: sqlite3.Connection) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
    records = [
        tuple(r) for r in conn.execute("SELECT cve, state, title FROM record WHERE source='kernel' ORDER BY cve")
    ]
    pairs = [tuple(r) for r in conn.execute("SELECT cve, start, fix FROM kernel_pair ORDER BY cve, start, fix")]
    return records, pairs


def test_an_unchanged_kernel_tree_is_not_rewritten(home: Path, tmp_path: Path) -> None:
    tree = kernel_tree(tmp_path / "s")
    conn = store.open_write()
    first = sync.sync_kernel(conn, tree)
    assert "2 published, 1 rejected, 3 changed, 0 removed" in first
    rowids = [r[0] for r in conn.execute("SELECT rowid FROM record WHERE source='kernel' ORDER BY rowid")]
    before = _kernel_state(conn)

    second = sync.sync_kernel(conn, tree)
    assert "2 published, 1 rejected, 0 changed, 0 removed" in second
    assert [r[0] for r in conn.execute("SELECT rowid FROM record WHERE source='kernel' ORDER BY rowid")] == rowids
    assert _kernel_state(conn) == before
    conn.close()


def test_only_a_changed_kernel_file_is_rewritten_and_its_pairs_are_replaced(home: Path, tmp_path: Path) -> None:
    tree = kernel_tree(tmp_path / "s")
    conn = store.open_write()
    sync.sync_kernel(conn, tree)
    untouched = conn.execute(
        "SELECT rowid FROM record WHERE cve=? AND source='kernel'", (KERNEL_BACKPORT_ID,)
    ).fetchone()[0]

    dyad = tree / "cve" / "published" / "2026" / f"{KERNEL_ID}.dyad"
    dyad.write_text("5.15:bbbb:5.15.9:cccc\n", encoding="utf-8")
    outcome = sync.sync_kernel(conn, tree)
    assert "1 changed, 0 removed" in outcome
    pairs = [tuple(r) for r in conn.execute("SELECT start, fix FROM kernel_pair WHERE cve=?", (KERNEL_ID,))]
    assert pairs == [("5.15", "5.15.9")], "the old pairs are gone, not added to"
    now = conn.execute("SELECT rowid FROM record WHERE cve=? AND source='kernel'", (KERNEL_BACKPORT_ID,)).fetchone()
    assert now[0] == untouched
    conn.close()


def test_a_cve_that_leaves_the_tree_or_moves_to_rejected_is_updated_in_place(home: Path, tmp_path: Path) -> None:
    tree = kernel_tree(tmp_path / "s")
    conn = store.open_write()
    sync.sync_kernel(conn, tree)
    published = tree / "cve" / "published" / "2026"
    rejected = tree / "cve" / "rejected" / "2026"

    (published / f"{KERNEL_BACKPORT_ID}.dyad").unlink()
    moved = published / f"{KERNEL_BACKPORT_ID}.json"
    shutil.move(moved, rejected / moved.name)
    (published / f"{KERNEL_ID}.json").unlink()
    (published / f"{KERNEL_ID}.dyad").unlink()

    outcome = sync.sync_kernel(conn, tree)
    assert "0 published, 2 rejected, 1 changed, 1 removed" in outcome
    records, pairs = _kernel_state(conn)
    assert [(r[0], r[1]) for r in records] == [(KERNEL_BACKPORT_ID, "REJECTED"), ("CVE-2026-1003", "REJECTED")]
    assert pairs == [], "a removed or rejected CVE keeps no version pairs"
    assert store.kernel_digests(conn).keys() == {"CVE-2026-1003", KERNEL_BACKPORT_ID}
    conn.close()


def test_an_index_from_before_the_digests_is_rebuilt_once_and_keeps_no_stale_record(
    home: Path, tmp_path: Path
) -> None:
    tree = kernel_tree(tmp_path / "s")
    conn = store.open_write()
    sync.sync_kernel(conn, tree)
    conn.execute("DELETE FROM kernel_file")
    store.put_record(conn, "kernel", _stale_record())
    conn.commit()

    outcome = sync.sync_kernel(conn, tree)
    assert "3 changed, 1 removed" in outcome
    assert (
        conn.execute("SELECT count(*) FROM record WHERE cve='CVE-2026-9999' AND source='kernel'").fetchone()[0] == 0
    )
    assert sync.sync_kernel(conn, tree).count("0 changed") == 1
    conn.close()


def _stale_record() -> Record:
    from primarysource.cve.parse import parse_cve_record

    record = parse_cve_record(cve_doc("CVE-2026-9999", text="Left over from a full reload."))
    assert record is not None
    return record


# ---- first use ----------------------------------------------------------------------------------------------


class Recorder:
    """`fake_fetch` that remembers every URL asked for, and can be made to fail."""

    def __init__(self, fail: bool = False) -> None:
        self.urls: list[str] = []
        self.fail = fail

    def __call__(self, url: str, headers: dict[str, str]) -> Response:
        self.urls.append(url)
        if self.fail:
            raise CvelibError("network error fetching " + url, "Check connectivity and retry.")
        return fake_fetch(url, headers)


@pytest.fixture
def online(home: Path, monkeypatch: pytest.MonkeyPatch) -> Recorder:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    recorder = Recorder()
    monkeypatch.setattr(sync, "http_fetch", recorder)
    return recorder


def test_first_use_fetches_only_kev_and_epss_and_then_answers(online: Recorder, home: Path) -> None:
    answer = service.kev(WEB_ID)
    assert answer["ref"] == WEB_ID
    assert sorted(online.urls) == sorted([config.KEV_URL, config.EPSS_URL])
    gaps = " | ".join(answer["partial"])
    assert "cvelist: not synced" in gaps and "kernel: not synced" in gaps
    assert not (home / "repos").exists() and not (home / "raw").exists()


def test_first_use_says_the_cve_list_is_not_synced_when_a_record_is_asked_for(online: Recorder) -> None:
    with pytest.raises(CvelibError) as caught:
        service.search("widget login")
    assert "no CVE records have been synced" in caught.value.message
    assert "cvelist" in caught.value.action
    assert config.CVELIST_RELEASE_API not in online.urls


def test_a_second_call_does_not_fetch_again(online: Recorder) -> None:
    service.kev(WEB_ID)
    asked = len(online.urls)
    service.kev(WEB_ID)
    service.kev(WEB_ID)
    assert len(online.urls) == asked == 2


def test_offline_first_use_leaves_the_no_index_error(
    online: Recorder, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    with pytest.raises(CvelibError) as caught:
        service.kev(WEB_ID)
    assert "no cve index" in caught.value.message and caught.value.hint and caught.value.action
    assert online.urls == [] and not (home / "index.sqlite").exists()


def test_read_only_first_use_leaves_the_no_index_error(
    online: Recorder, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_CVE_READONLY", "1")
    with pytest.raises(CvelibError) as caught:
        service.read(WEB_ID)
    assert "no cve index" in caught.value.message
    assert online.urls == [] and not (home / "index.sqlite").exists()


def test_a_failing_first_use_fetch_leaves_the_original_error_and_no_index(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    failing = Recorder(fail=True)
    monkeypatch.setattr(sync, "http_fetch", failing)
    with pytest.raises(CvelibError) as caught:
        service.kev(WEB_ID)
    assert "no cve index" in caught.value.message
    assert failing.urls and not list(home.glob("index.sqlite*"))


def test_info_never_fetches(online: Recorder, home: Path) -> None:
    assert service.info()["status"] == "not_synced"
    assert online.urls == [] and not (home / "index.sqlite").exists()
