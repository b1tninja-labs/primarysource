"""The network setting, `sync_cvelist`'s network path against an in-process fake release, and the kernel update
that must equal a full reload. Nothing here touches a network: every fetch is a function in this file."""

from __future__ import annotations

import json
import shutil
import zipfile
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from primarysource.cve import config, store, sync
from primarysource.cve.errors import CvelibError
from primarysource.cve.sync import Response
from primarysource.errors import LibError
from primarysource.settings import NetworkDisabled

from .conftest import KERNEL_ID, KERNEL_ORG, WEB_ID, cve_doc, cvelist_zip, kernel_tree

RAW = "https://raw.invalid/cves/2026/2xxx/"


def _resp(body: bytes) -> Response:
    return Response(200, body, Message())


def _dir(path: Path) -> Path:
    path.mkdir(parents=True)
    return path


class FakeRelease:
    """Serves a GitHub-release-shaped answer, a deltaLog, single records and a baseline zip, and logs every URL."""

    def __init__(self, tmp_path: Path, published: datetime) -> None:
        folder = _dir(tmp_path / "rel")
        self.baseline = cvelist_zip(folder)
        self.published = published
        self.requests: list[str] = []
        self.downloads: list[str] = []
        self.delta_log: list[dict[str, Any]] = []
        self.files: dict[str, bytes] = {}
        delta = folder / "delta.zip"
        with zipfile.ZipFile(delta, "w") as archive:
            doc = cve_doc("CVE-2026-9001", title="from the delta asset", updated="2026-01-03T00:00:00.000Z")
            archive.writestr("deltaCves/CVE-2026-9001.json", json.dumps(doc))
        self.delta_zip = delta.read_bytes()

    def fetch(self, url: str, headers: dict[str, str]) -> Response:
        self.requests.append(url)
        if url == config.CVELIST_RELEASE_API:
            release = {
                "tag_name": "cve_2026-01-03_0000Z",
                "published_at": self.published.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "assets": [
                    {
                        "name": "2026-01-03_all_CVEs_at_midnight.zip.zip",
                        "browser_download_url": "https://dl.invalid/b",
                    },
                    {"name": "2026-01-03_delta_CVEs_at_0000Z.zip", "browser_download_url": "https://dl.invalid/d"},
                ],
            }
            return _resp(json.dumps(release).encode())
        if url == "https://dl.invalid/d":
            return _resp(self.delta_zip)
        if url == config.CVELIST_DELTA_LOG:
            return _resp(json.dumps(self.delta_log).encode())
        return _resp(self.files[url])

    def download(self, url: str, target: Path) -> None:
        self.downloads.append(url)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.baseline, target)


def _count(conn: Any, cve: str) -> int:
    return int(conn.execute("SELECT count(*) FROM record WHERE cve=? AND source='cvelist'", (cve,)).fetchone()[0])


def test_sync_cvelist_baseline_from_a_fake_release_then_a_delta(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sync, "DELTA_REQUEST_DELAY", 0)
    fake = FakeRelease(tmp_path, datetime.now(UTC) - timedelta(days=1))
    conn = store.open_write()
    outcome = sync.sync_cvelist(conn, fetch=fake.fetch, download=fake.download, force=True)
    assert outcome.startswith("baseline cve_2026-01-03_0000Z: 5 records read")
    assert fake.downloads == ["https://dl.invalid/b"]
    assert _count(conn, WEB_ID) == 1 and _count(conn, "CVE-2026-9001") == 1  # baseline and the delta asset
    row = store.source_row(conn, "cvelist")
    assert row is not None and row["state"] == "ok" and row["version"] == "cve_2026-01-03_0000Z"
    assert row["records"] == 6
    assert not list((config.raw_dir() / "cvelist").glob("*"))  # the zips were removed

    # A fresh baseline makes the next run a deltaLog run: one changed file, no second download.
    link = RAW + "CVE-2026-9002.json"
    fake.files[link] = json.dumps(cve_doc("CVE-2026-9002", title="single file")).encode()
    fetched_at = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    fake.delta_log = [{"fetchTime": fetched_at, "new": [{"githubLink": link}], "updated": []}]
    again = sync.sync_cvelist(conn, fetch=fake.fetch, download=fake.download)
    assert again == "delta: 1 changed, 1 written"
    assert fake.downloads == ["https://dl.invalid/b"]
    assert _count(conn, "CVE-2026-9002") == 1
    conn.close()


def test_sync_cvelist_without_a_baseline_asset_is_an_error_naming_the_cause(home: Path) -> None:
    def fetch(url: str, headers: dict[str, str]) -> Response:
        return _resp(json.dumps({"assets": []}).encode())

    conn = store.open_write()
    with pytest.raises(CvelibError, match="no baseline asset"):
        sync.sync_cvelist(conn, fetch=fetch, force=True)
    conn.close()


# ---- the network setting ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("variable", ["CVELIB_NETWORK", "PRIMARYSOURCE_CVE_NETWORK", "PRIMARYSOURCE_NETWORK"])
def test_offline_stops_a_sync_before_any_request(home: Path, monkeypatch: pytest.MonkeyPatch, variable: str) -> None:
    monkeypatch.setenv(variable, "offline")
    with pytest.raises(NetworkDisabled) as caught:
        sync.sync(["kev", "epss"])
    assert variable in str(caught.value.hint)
    assert not config.index_path().exists()  # nothing was opened or marked


def test_the_fetchers_check_the_setting_themselves(
    home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_CVE_NETWORK", "offline")
    with pytest.raises(NetworkDisabled):
        sync.http_fetch("https://example.invalid/x", {})
    with pytest.raises(NetworkDisabled):
        sync.http_download("https://example.invalid/x", tmp_path / "x.zip")
    with pytest.raises(NetworkDisabled):
        sync.update_kernel_repo(tmp_path / "repo", False)
    assert not (tmp_path / "x.zip.part").exists()


def test_offline_still_ingests_a_local_tree_and_zip(
    home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CVELIB_NETWORK", "offline")
    tree = kernel_tree(_dir(tmp_path / "a"))
    archive = cvelist_zip(_dir(tmp_path / "b"))
    results = sync.sync(["kernel", "cvelist"], tree, archive, force=True)
    assert all(value.startswith("ok") for value in results.values()), results


def test_the_legacy_variable_is_the_most_specific(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    monkeypatch.setenv("CVELIB_NETWORK", "auto")
    sync.require_network("anything")  # no raise


def test_read_only_forbids_a_sync_even_of_a_local_tree(
    home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_CVE_READONLY", "1")
    with pytest.raises(NetworkDisabled):
        sync.sync(["kernel"], kernel_tree(_dir(tmp_path / "t")))


def test_a_value_not_understood_is_an_error_not_a_fetch(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CVELIB_NETWORK", "ofline")
    with pytest.raises(LibError, match="CVELIB_NETWORK"):
        sync.sync(["kev"])


# ---- the kernel update equals a full reload --------------------------------------------------------------------


def _dump(conn: Any) -> dict[str, list[tuple[Any, ...]]]:
    return {
        "record": sorted(
            tuple(r)
            for r in conn.execute(
                "SELECT cve, source, state, title, description, products, files, updated FROM record"
            )
        ),
        "metric": sorted(tuple(r) for r in conn.execute("SELECT cve, source, label, vector FROM metric")),
        "pair": sorted(tuple(r) for r in conn.execute("SELECT cve, start, start_git, fix, fix_git FROM kernel_pair")),
    }


def _fts_cves(conn: Any, term: str) -> list[str]:
    return sorted(
        r[0]
        for r in conn.execute(
            "SELECT record.cve FROM fts JOIN record ON record.rowid = fts.rowid WHERE fts MATCH ?", (term,)
        )
    )


def _write(tree: Path, cve: str, state: str, text: str, dyad: str | None) -> None:
    folder = tree / "cve" / ("published" if state == "PUBLISHED" else "rejected") / "2026"
    folder.mkdir(parents=True, exist_ok=True)
    doc = cve_doc(cve, org=KERNEL_ORG, short="Linux", state=state, text=text, title=f"title {cve}")
    (folder / f"{cve}.json").write_text(json.dumps(doc), encoding="utf-8")
    if dyad is not None:
        (folder / f"{cve}.dyad").write_text(dyad, encoding="utf-8")


def _remove(tree: Path, cve: str) -> None:
    for path in list((tree / "cve").rglob(f"{cve}.*")):
        path.unlink()


def test_an_incremental_kernel_update_equals_a_full_reload(home: Path, tmp_path: Path) -> None:
    tree = kernel_tree(_dir(tmp_path / "t"))
    incremental = store.open_write(tmp_path / "inc.sqlite")
    sync.ingest_kernel_tree(incremental, tree, "v1", "")

    # Change a record and its pairs, add one, delete one, reject one that was published, leave the rest alone.
    _write(tree, KERNEL_ID, "PUBLISHED", "edited invented text", "5.15:bbbb:5.16:dddd\n")
    _write(tree, "CVE-2026-1100", "PUBLISHED", "a new invented record", "6.1:aaaa:6.1.9:bbbb\n")
    _write(tree, "CVE-2026-1004", "PUBLISHED", "will move", "5.0:aaaa:5.1:bbbb\n")
    _remove(tree, "CVE-2026-1002")
    sync.ingest_kernel_tree(incremental, tree, "v2", "")
    _remove(tree, "CVE-2026-1004")
    _write(tree, "CVE-2026-1004", "REJECTED", "moved to rejected", None)
    sync.ingest_kernel_tree(incremental, tree, "v3", "")
    incremental.commit()

    full = store.open_write(tmp_path / "full.sqlite")
    sync.rebuild_kernel_tree(full, tree, "v3", "")
    full.commit()

    assert _dump(incremental) == _dump(full)
    assert _fts_cves(incremental, "invented") == _fts_cves(full, "invented")
    assert _fts_cves(incremental, "edited") == _fts_cves(full, "edited") == [KERNEL_ID]
    assert "CVE-2026-1002" not in {r[0] for r in incremental.execute("SELECT cve FROM record")}
    assert [r[0] for r in incremental.execute("SELECT state FROM record WHERE cve='CVE-2026-1004'")] == ["REJECTED"]
    assert not incremental.execute("SELECT 1 FROM kernel_pair WHERE cve='CVE-2026-1004'").fetchall()
    incremental.close()
    full.close()


def test_an_unchanged_tree_writes_nothing(home: Path, tmp_path: Path) -> None:
    tree = kernel_tree(_dir(tmp_path / "t"))
    conn = store.open_write(tmp_path / "x.sqlite")
    first = sync.ingest_kernel_tree(conn, tree, "v1", "")
    assert "0 rows written" not in first
    before = conn.execute("SELECT max(rowid) FROM record").fetchone()[0]
    second = sync.ingest_kernel_tree(conn, tree, "v1", "")
    assert "0 rows written, 0 removed" in second
    assert conn.execute("SELECT max(rowid) FROM record").fetchone()[0] == before
    conn.close()
