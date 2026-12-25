"""Fetch each source and load it into the index. One source failing does not stop the others.

Each source is marked `syncing` before work and `ok` or `failed` after, so an interrupted run is reported as such by
every tool instead of looking like a complete corpus.

Network use is deliberately small: KEV uses an ETag, the CVE List is one daily baseline zip plus deltaLog-driven
single files, the kernel CNA is a shallow sparse git fetch, and EPSS is one 3 MB file. See docs/sources.md.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any

from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock, replace
from primarysource.settings import NetworkDisabled, Settings, settings

from . import config, store
from .enrich import (
    Advisory,
    iter_advisory_files,
    merge_advisories,
    parse_advisory,
    parse_nvd_cve,
    parse_nvd_document,
    read_nvd_feed,
)
from .errors import CvelibError
from .kernel import parse_dyad
from .parse import parse_cve_record, parse_epss, parse_kev

# What a baseline sync needs on the disk holding CVELIB_HOME: the outer zip, the inner zip and the index.
CVELIST_NEED_BYTES = int(3.5 * 1024**3)
KERNEL_NEED_BYTES = int(0.6 * 1024**3)
# Above this many changed records a baseline is cheaper and kinder than that many single-file requests.
DELTA_FILE_LIMIT = 3000
DELTA_REQUEST_DELAY = 0.05
BASELINE_MAX_AGE_DAYS = 25
BATCH = 2000


def cve_settings() -> Settings:
    """The cve collection's network and read-only settings, read now: `CVELIB_NETWORK`, `PRIMARYSOURCE_CVE_NETWORK`,
    `PRIMARYSOURCE_NETWORK` and the `..._READONLY` forms."""
    return settings("cve", "cvelib")


@dataclass
class Response:
    status: int
    body: bytes
    headers: Message


Fetch = Callable[[str, dict[str, str]], Response]


def http_fetch(url: str, headers: dict[str, str]) -> Response:
    cve_settings().require_network(url)
    request = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, **headers})
    try:
        with urllib.request.urlopen(request, timeout=300) as reply:
            return Response(reply.status, reply.read(), reply.headers)
    except urllib.error.HTTPError as error:
        if error.code == 304:
            return Response(304, b"", error.headers)
        raise CvelibError(
            f"HTTP {error.code} fetching {url}", "Try again later; this is not a local fault."
        ) from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise CvelibError(f"network error fetching {url}: {error}", "Check connectivity and retry.") from error


def http_download(url: str, target: Path) -> None:
    """Stream a large file to `target` via a same-directory temporary, so a failure leaves nothing half-named."""
    cve_settings().require_network(url)
    request = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    try:
        with urllib.request.urlopen(request, timeout=600) as reply, partial.open("wb") as out:
            shutil.copyfileobj(reply, out, 1024 * 1024)
    except (urllib.error.URLError, TimeoutError) as error:
        partial.unlink(missing_ok=True)
        raise CvelibError(f"download failed for {url}: {error}", "Check connectivity and retry.") from error
    replace(partial, target)


def check_disk(path: Path, need: int, force: bool) -> None:
    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(path).free
    if not force and free - need < config.min_free_bytes():
        raise CvelibError(
            f"{path} has {free / 1024**3:.1f} GB free; this sync needs about {need / 1024**3:.1f} GB and would leave "
            f"less than the {config.min_free_bytes() / 1024**3:.1f} GB reserve",
            "set CVELIB_HOME to a larger disk, or lower CVELIB_MIN_FREE_GB, or pass --force",
        )


def _log(message: str) -> None:
    # stderr: stdout is the protocol when this runs under the MCP server's process.
    print(f"primarysource cve: {message}", file=sys.stderr, flush=True)


# ---- KEV -----------------------------------------------------------------------------------------------------


def sync_kev(conn: Any, fetch: Fetch = http_fetch, force: bool = False) -> str:
    previous = store.source_row(conn, "kev")
    headers: dict[str, str] = {}
    if previous is not None and previous["etag"] and previous["state"] == "ok" and not force:
        headers["If-None-Match"] = previous["etag"]
    store.mark_source(conn, "kev", "syncing", detail="fetching")
    reply = fetch(config.KEV_URL, headers)
    if reply.status == 304:
        store.mark_source(conn, "kev", "ok", detail="unchanged (ETag)")
        return "unchanged"
    version, released, entries = parse_kev(reply.body)
    store.replace_kev(conn, entries)
    store.mark_source(
        conn,
        "kev",
        "ok",
        version=version,
        upstream_date=released,
        records=len(entries),
        detail="catalog replaced",
        etag=reply.headers.get("ETag") or "",
    )
    return f"{len(entries)} entries, catalog {version}"


# ---- EPSS ----------------------------------------------------------------------------------------------------


def sync_epss(conn: Any, fetch: Fetch = http_fetch) -> str:
    store.mark_source(conn, "epss", "syncing", detail="fetching")
    reply = fetch(config.EPSS_URL, {})
    model, score_date, rows = parse_epss(reply.body)
    store.replace_epss(conn, rows)
    store.mark_source(
        conn, "epss", "ok", version=model, upstream_date=score_date, records=len(rows), detail="scores replaced"
    )
    return f"{len(rows)} scores, {score_date}"


# ---- Kernel CNA ----------------------------------------------------------------------------------------------

KERNEL_SPARSE = (
    "/cve/published/*/*.dyad",
    "/cve/published/*/*.json",
    "/cve/rejected/*/*.json",
    "/LICENSES/cve-tou.txt",
)


def _git(args: list[str], cwd: Path | None = None) -> str:
    # safe.directory: on a non-NTFS or differently owned disk git refuses a repository this process just created.
    repo = cwd.as_posix() if cwd is not None else "*"
    command = ["git", "-c", f"safe.directory={repo}", *args]
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise CvelibError(
            f"git {' '.join(args[:2])} failed: {done.stderr.strip()[:300]}", "Check connectivity and retry."
        )
    return done.stdout.strip()


def update_kernel_repo(repo: Path, force: bool) -> None:
    cve_settings().require_network(config.KERNEL_REPO_URL)
    if (repo / ".git").is_dir():
        _git(["fetch", "--depth", "1", "origin", "HEAD"], repo)
        _git(["reset", "--hard", "FETCH_HEAD"], repo)
        return
    check_disk(repo.parent, KERNEL_NEED_BYTES, force)
    repo.parent.mkdir(parents=True, exist_ok=True)
    _git(["clone", "--depth", "1", "--no-checkout", config.KERNEL_REPO_URL, str(repo)])
    _git(["sparse-checkout", "init", "--no-cone"], repo)
    _git(["sparse-checkout", "set", "--no-cone", *KERNEL_SPARSE], repo)
    _git(["checkout", "-q", "HEAD"], repo)


def ingest_kernel_tree(conn: Any, tree: Path, version: str, upstream_date: str) -> str:
    """Bring the kernel tables up to date with a checkout, changing only what differs from the last run.

    Each CVE's `.json` and `.dyad` are hashed (with the state directory it sits in, since a CVE can move to
    `rejected/`) and compared with `kernel_file`; an unchanged one is not parsed or written again. A CVE that is no
    longer in the tree, or no longer parses, is removed. An index built before `kernel_file` existed has no digests,
    so its first run here rewrites every record once.
    """
    root = tree / "cve"
    if not root.is_dir():
        raise CvelibError(
            f"{tree} is not a checkout of the kernel CNA vulns repository",
            "pass the root of a vulns.git checkout, or leave --kernel-tree out to fetch one",
            "primarysource cve sync --source kernel",
        )
    known = store.kernel_digests(conn)
    seen: set[str] = set()
    published = rejected = changed = 0
    for state, directory in (("PUBLISHED", root / "published"), ("REJECTED", root / "rejected")):
        for path in sorted(directory.glob("*/*.json")):
            dyad = path.with_suffix(".dyad") if state == "PUBLISHED" else None
            try:
                raw = path.read_bytes()
                dyad_raw = dyad.read_bytes() if dyad is not None and dyad.is_file() else b""
                data = json.loads(raw)
            except (ValueError, OSError):
                _log(f"skipped unreadable {path.name}")
                continue
            record = parse_cve_record(data, state)
            if record is None:
                continue
            seen.add(record.cve)
            if state == "PUBLISHED":
                published += 1
            else:
                rejected += 1
            digest = hashlib.sha256(state.encode() + b"\0" + raw + b"\0" + dyad_raw).hexdigest()
            if known.get(record.cve) == digest:
                continue
            changed += 1
            record.state = state if state == "REJECTED" else record.state
            store.drop_kernel_cve(conn, record.cve)
            store.put_record(conn, "kernel", record)
            if dyad_raw:
                store.put_pairs(conn, record.cve, parse_dyad(dyad_raw.decode("utf-8")))
            store.set_kernel_digest(conn, record.cve, digest)
    gone = (set(known) | set(store.existing_updated(conn, "kernel"))) - seen
    for cve in sorted(gone):
        store.drop_kernel_cve(conn, cve)
    store.mark_source(
        conn,
        "kernel",
        "ok",
        version=version,
        upstream_date=upstream_date,
        records=published,
        detail=f"{published} published, {rejected} rejected, {changed} changed, {len(gone)} removed",
    )
    return (
        f"{published} published, {rejected} rejected, {changed} changed, {len(gone)} removed, commit {version[:12]}"
    )


def sync_kernel(conn: Any, local_tree: Path | None = None, force: bool = False) -> str:
    store.mark_source(conn, "kernel", "syncing", detail="fetching")
    if local_tree is not None:
        return ingest_kernel_tree(conn, local_tree, "local-tree", "")
    repo = config.kernel_repo_dir()
    update_kernel_repo(repo, force)
    version, date = _git(["log", "-1", "--format=%H %cI"], repo).split()
    return ingest_kernel_tree(conn, repo, version, date)


# ---- CVE List ------------------------------------------------------------------------------------------------


def iter_zip_records(path: Path) -> Iterator[tuple[str, bytes]]:
    """`(name, json bytes)` for every CVE file in a release zip, opening the nested `cves.zip` when there is one."""
    with zipfile.ZipFile(path) as outer:
        inner_name = next((n for n in outer.namelist() if n.endswith("cves.zip")), None)
        if inner_name is None:
            yield from _iter_cve_members(outer)
            return
        inner_path = path.with_name(path.name + ".inner.zip")
        with outer.open(inner_name) as source, inner_path.open("wb") as out:
            shutil.copyfileobj(source, out, 1024 * 1024)
    try:
        with zipfile.ZipFile(inner_path) as inner:
            yield from _iter_cve_members(inner)
    finally:
        inner_path.unlink(missing_ok=True)


def _iter_cve_members(archive: zipfile.ZipFile) -> Iterator[tuple[str, bytes]]:
    for name in archive.namelist():
        stem = name.rsplit("/", 1)[-1]
        if stem.startswith("CVE-") and stem.endswith(".json"):
            yield stem, archive.read(name)


def load_records(conn: Any, items: Iterator[tuple[str, bytes]], source: str = "cvelist") -> tuple[int, int]:
    """Upsert CVE JSON documents, skipping any whose dateUpdated is what the index already holds."""
    known = store.existing_updated(conn, source)
    written = seen = 0
    for _name, body in items:
        try:
            data = json.loads(body)
        except ValueError:
            continue
        record = parse_cve_record(data)
        if record is None:
            continue
        seen += 1
        if known.get(record.cve) == record.updated and record.updated:
            continue
        store.put_record(conn, source, record)
        written += 1
        if written % BATCH == 0:
            conn.commit()
    conn.commit()
    return seen, written


def _latest_release(fetch: Fetch) -> dict[str, Any]:
    data = json.loads(fetch(config.CVELIST_RELEASE_API, {"Accept": "application/vnd.github+json"}).body)
    if not isinstance(data, dict):
        raise CvelibError("the GitHub release API returned something unexpected", "Retry later.")
    return data


def _asset(release: dict[str, Any], suffix: str) -> tuple[str, str] | None:
    for asset in release.get("assets") or []:
        name = str(asset.get("name") or "")
        if suffix in name:
            return name, str(asset.get("browser_download_url"))
    return None


def _parse_when(text: str) -> datetime | None:
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _delta_targets(log: Any, since: datetime) -> list[str]:
    """The raw URLs of every record changed after `since`, deduplicated. `deltaLog.json` is newest first."""
    targets: dict[str, None] = {}
    if not isinstance(log, list):
        return []
    for entry in log:
        if not isinstance(entry, dict):
            continue
        when = _parse_when(str(entry.get("fetchTime") or ""))
        if when is None or when <= since:
            continue
        for key in ("new", "updated"):
            for item in entry.get(key) or []:
                if isinstance(item, dict) and item.get("githubLink"):
                    targets[str(item["githubLink"])] = None
    return list(targets)


def sync_cvelist(
    conn: Any,
    fetch: Fetch = http_fetch,
    download: Callable[[str, Path], None] = http_download,
    local_zip: Path | None = None,
    force: bool = False,
    full: bool = False,
) -> str:
    store.mark_source(conn, "cvelist", "syncing", detail="fetching")
    if local_zip is not None:
        seen, written = load_records(conn, iter_zip_records(local_zip))
        store.mark_source(conn, "cvelist", "ok", version=local_zip.name, records=_count(conn), detail="local zip")
        return f"{seen} records read, {written} written from {local_zip.name}"

    previous = store.source_row(conn, "cvelist")
    baseline_at = (
        _parse_when(str(previous["upstream_date"])) if previous is not None and previous["upstream_date"] else None
    )
    fresh_enough = (
        baseline_at is not None
        and datetime.now(UTC) - baseline_at < timedelta(days=BASELINE_MAX_AGE_DAYS)
        and previous is not None
        and previous["records"]
    )
    if not full and fresh_enough and baseline_at is not None:
        log = json.loads(fetch(config.CVELIST_DELTA_LOG, {}).body)
        targets = _delta_targets(log, baseline_at)
        if len(targets) <= DELTA_FILE_LIMIT:
            bodies: list[tuple[str, bytes]] = []
            for url in targets:
                bodies.append((url.rsplit("/", 1)[-1], fetch(url, {}).body))
                time.sleep(DELTA_REQUEST_DELAY)
            seen, written = load_records(conn, iter(bodies))
            newest = max(
                (w for e in log[:1] if (w := _parse_when(str(e.get("fetchTime") or ""))) is not None), default=None
            )
            when = newest.strftime("%Y-%m-%dT%H:%M:%SZ") if newest else None
            store.mark_source(
                conn,
                "cvelist",
                "ok",
                upstream_date=when,
                records=_count(conn),
                detail=f"deltaLog: {len(targets)} changed files, {written} written",
            )
            return f"delta: {len(targets)} changed, {written} written"
        _log(f"{len(targets)} changed files is past the delta limit; taking the baseline instead")

    check_disk(config.raw_dir(), CVELIST_NEED_BYTES, force)
    release = _latest_release(fetch)
    baseline = _asset(release, "_all_CVEs_at_midnight")
    delta = _asset(release, "_delta_CVEs_at_")
    if baseline is None:
        raise CvelibError("the latest CVE List release has no baseline asset", "See docs/sources.md and retry later.")
    name, url = baseline
    target = config.raw_dir() / "cvelist" / name
    _log(f"downloading {name}")
    download(url, target)
    try:
        seen, written = load_records(conn, iter_zip_records(target))
    finally:
        target.unlink(missing_ok=True)
    when = str(release.get("published_at") or "")
    if delta is not None:
        delta_body = fetch(delta[1], {}).body
        path = config.raw_dir() / "cvelist" / delta[0]
        path.write_bytes(delta_body)
        try:
            load_records(conn, iter_zip_records(path))
        finally:
            path.unlink(missing_ok=True)
    tag = str(release.get("tag_name") or "")
    store.mark_source(
        conn, "cvelist", "ok", version=tag, upstream_date=when, records=_count(conn), detail=f"baseline {name}"
    )
    return f"baseline {tag}: {seen} records read, {written} written"


def _count(conn: Any) -> int:
    row = conn.execute("SELECT count(*) FROM record WHERE source='cvelist'").fetchone()
    return int(row[0])


# ---- NVD and GitHub Advisories ----------------------------------------------------------------------------
#
# Both are optional sources, fetched by `sync --source nvd,github` and not by a plain sync or a first use. Neither
# needs a terms variable: the NVD's data is public domain (it asks that a product using it say so, see NOTICE) and
# the advisory database is CC BY 4.0. Both can instead be loaded from files you already have.

NVD_PAGE = 2000  # the CVE API's default and its maximum page
NVD_WINDOW = timedelta(days=119)  # a date range may span 120 consecutive days at most
NVD_MIN_INTERVAL = timedelta(hours=2)  # the NVD asks for no more than one update request series every two hours
NVD_FULL_AFTER = timedelta(days=365)  # past this a full pull is cheaper than window after window
NVD_RETRIES = 3
NVD_NOTICE = "This product uses data from the NVD API but is not endorsed or certified by the NVD."
ADVISORY_SPARSE = ("/advisories/github-reviewed/",)
ADVISORY_NEED_BYTES = int(1.0 * 1024**3)


def _nvd_pause() -> float:
    """Seconds between requests: 5 per rolling 30 s without an API key, 50 with one."""
    return 0.7 if config.nvd_api_key() else 6.5


def _nvd_get(fetch: Fetch, url: str, sleep: Callable[[float], None]) -> Response:
    key = config.nvd_api_key()
    headers = {"apiKey": key} if key else {}
    for attempt in range(NVD_RETRIES + 1):
        try:
            return fetch(url, headers)
        except CvelibError as error:
            # 403 and 429 are the rate limit, 503 the NVD being busy; anything else is not worth repeating.
            if attempt == NVD_RETRIES or not re.search(r"HTTP (403|429|503)\b", error.message):
                raise
            sleep(30.0 * (attempt + 1))
    raise AssertionError("unreachable")


def _nvd_pages(
    fetch: Fetch, params: dict[str, str], sleep: Callable[[float], None]
) -> Iterator[tuple[str, list[Mapping[str, Any]]]]:
    """`(timestamp, cve objects)` of each page of one CVE API query, in order, pausing between requests."""
    start = 0
    while True:
        query = urllib.parse.urlencode({**params, "resultsPerPage": NVD_PAGE, "startIndex": start})
        url = f"{config.NVD_API_URL}?{query}"
        reply = _nvd_get(fetch, url, sleep)
        try:
            data = json.loads(reply.body)
        except ValueError as error:
            raise CvelibError(f"the NVD's reply to {url} is not JSON", "Retry later.") from error
        stamp, cves = parse_nvd_document(data, "the NVD's reply", "Retry later; if it keeps failing the API changed.")
        yield stamp, cves
        total = data.get("totalResults")
        start += len(cves)
        if not cves or not isinstance(total, int) or start >= total:
            return
        sleep(_nvd_pause())


def _put_nvd(conn: Any, known: dict[str, str], cves: Sequence[Mapping[str, Any]]) -> tuple[int, int]:
    """Upsert NVD records. One is replaced only by a later `lastModified`, so an older file or a page read after a
    newer one rolls nothing back. Returns (read, written)."""
    seen = written = 0
    for item in cves:
        record = parse_nvd_cve(item)
        if record is None:
            continue
        seen += 1
        if record.cve in known and record.updated <= known[record.cve]:
            continue
        store.put_record(conn, "nvd", record)
        known[record.cve] = record.updated
        written += 1
        if written % BATCH == 0:
            conn.commit()
    return seen, written


def _nvd_stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def sync_nvd(
    conn: Any,
    feeds: Sequence[Path] = (),
    fetch: Fetch = http_fetch,
    *,
    full: bool = False,
    force: bool = False,
    sleep: Callable[[float], None] = time.sleep,
    now: datetime | None = None,
) -> str:
    """Load NVD records: from feed files when given, otherwise from the CVE API, everything on a first run and what
    changed since the last one after that (`lastModStartDate`, in windows the API accepts)."""
    known = store.existing_updated(conn, "nvd")
    previous = store.source_row(conn, "nvd")  # before it is marked syncing: its state decides how much to ask for
    kept = str(previous["upstream_date"] or "") if previous is not None else ""
    store.mark_source(conn, "nvd", "syncing", detail="reading" if feeds else "fetching")
    if feeds:
        seen = written = 0
        newest = kept
        for path in feeds:
            stamp, cves = read_nvd_feed(path)
            newest = max(newest, stamp)
            read, wrote = _put_nvd(conn, known, cves)
            seen, written = seen + read, written + wrote
        detail = f"{len(feeds)} feed file(s): {seen} records read, {written} written"
        store.mark_source(conn, "nvd", "ok", upstream_date=newest, records=len(known), detail=detail)
        return f"{seen} records read, {written} written from {len(feeds)} feed file(s)"
    now = now or datetime.now(UTC)
    since = _parse_when(kept) if previous is not None and previous["state"] == "ok" and not full else None
    if since is not None and since.tzinfo is None:
        since = since.replace(tzinfo=UTC)
    if since is not None and now - since > NVD_FULL_AFTER:
        since = None
    if since is not None and not force and now - since < NVD_MIN_INTERVAL:
        store.mark_source(
            conn, "nvd", "ok", upstream_date=kept, records=len(known), detail="unchanged (under 2 hours)"
        )
        return "unchanged: synced under two hours ago"
    _log(NVD_NOTICE)
    windows: list[dict[str, str]] = []
    if since is None:
        windows.append({})
    else:
        cursor = since
        while cursor < now:
            end = min(cursor + NVD_WINDOW, now)
            windows.append({"lastModStartDate": _nvd_stamp(cursor), "lastModEndDate": _nvd_stamp(end)})
            cursor = end
    seen = written = 0
    first = ""
    for index, params in enumerate(windows):
        if index:
            sleep(_nvd_pause())
        for stamp, cves in _nvd_pages(fetch, params, sleep):
            # The first reply's time, not the last: records changed while a long pull ran are read again next time.
            first = first or stamp
            read, wrote = _put_nvd(conn, known, cves)
            seen, written = seen + read, written + wrote
            conn.commit()
    detail = f"CVE API, {'all records' if since is None else f'changed since {kept}'}: {seen} read, {written} written"
    store.mark_source(conn, "nvd", "ok", upstream_date=first or kept, records=len(known), detail=detail)
    return f"{seen} records read, {written} written"


def update_advisory_repo(repo: Path, force: bool) -> None:
    """A shallow, sparse checkout of the reviewed advisories; a later call fetches the newest commit."""
    cve_settings().require_network(config.ADVISORY_REPO_URL)
    if (repo / ".git").is_dir():
        _git(["fetch", "--depth", "1", "origin", "HEAD"], repo)
        _git(["reset", "--hard", "FETCH_HEAD"], repo)
        return
    check_disk(repo.parent, ADVISORY_NEED_BYTES, force)
    repo.parent.mkdir(parents=True, exist_ok=True)
    _git(["clone", "--depth", "1", "--no-checkout", config.ADVISORY_REPO_URL, str(repo)])
    _git(["sparse-checkout", "init", "--no-cone"], repo)
    _git(["sparse-checkout", "set", "--no-cone", *ADVISORY_SPARSE], repo)
    _git(["checkout", "-q", "HEAD"], repo)


def sync_github(conn: Any, tree: Path | None = None, force: bool = False) -> str:
    """Replace the GitHub rows with what the advisory database holds: a checkout you give, or one fetched here. The
    tree is the whole source: a CVE whose advisory is no longer in it, or is now withdrawn, is removed."""
    store.mark_source(conn, "github", "syncing", detail="reading" if tree is not None else "fetching")
    version = ""
    if tree is None:
        tree = config.advisory_repo_dir()
        update_advisory_repo(tree, force)
        version = _git(["rev-parse", "HEAD"], tree)
    by_cve: dict[str, list[Advisory]] = {}
    files = used = 0
    for document in iter_advisory_files(tree):
        files += 1
        advisory = parse_advisory(document)
        if advisory is None:
            continue
        used += 1
        for cve in advisory.cves:
            by_cve.setdefault(cve, []).append(advisory)
    if not files:
        raise CvelibError(
            f"{tree} holds no OSV advisory files",
            "pass a checkout of github/advisory-database, or its advisories/github-reviewed directory, "
            "or leave --github-advisories out to fetch one",
        )
    gone = set(store.existing_updated(conn, "github")) - set(by_cve)
    for cve in sorted(gone):
        store.drop_record(conn, cve, "github")
    for cve, advisories in sorted(by_cve.items()):
        store.put_record(conn, "github", merge_advisories(cve, advisories))
    newest = max((a.modified for group in by_cve.values() for a in group), default="")
    store.mark_source(
        conn,
        "github",
        "ok",
        version=version,
        upstream_date=newest,
        records=len(by_cve),
        detail=f"{files} advisory files, {used} with a CVE and a package",
    )
    return f"{used} of {files} advisories, {len(by_cve)} CVEs, {len(gone)} removed"


# ---- Orchestration -------------------------------------------------------------------------------------------


def sync(
    sources: list[str],
    kernel_tree: Path | None = None,
    cvelist_zip: Path | None = None,
    force: bool = False,
    full: bool = False,
    fetch: Fetch | None = None,
    nvd_feeds: Sequence[Path] = (),
    github_advisories: Path | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, str]:
    """Sync each named source. Returns `{source: outcome}`; a failed source is recorded and does not stop the rest."""
    every = config.SOURCES + config.OPTIONAL_SOURCES
    unknown = sorted(set(sources) - set(every))
    if unknown:
        raise CvelibError(f"unknown source(s): {', '.join(unknown)}", f"Sources are: {', '.join(every)}")
    current = cve_settings()
    if current.read_only:
        current.require_network("the sync")  # a sync writes the index, which a read-only process must not do
    elif any(
        name in ("kev", "epss")
        or (name == "kernel" and kernel_tree is None)
        or (name == "cvelist" and cvelist_zip is None)
        or (name == "nvd" and not nvd_feeds)
        or (name == "github" and github_advisories is None)
        for name in sources
    ):
        current.require_network("the sync")
    results: dict[str, str] = {}
    conn = store.open_write()
    try:
        for name in sources:
            started = time.monotonic()
            _log(f"syncing {name}")
            try:
                if name == "kev":
                    outcome = sync_kev(conn, fetch or http_fetch, force=force)
                elif name == "epss":
                    outcome = sync_epss(conn, fetch or http_fetch)
                elif name == "nvd":
                    outcome = sync_nvd(conn, nvd_feeds, fetch or http_fetch, full=full, force=force, sleep=sleep)
                elif name == "github":
                    outcome = sync_github(conn, github_advisories, force)
                elif name == "kernel":
                    outcome = sync_kernel(conn, kernel_tree, force)
                else:
                    outcome = sync_cvelist(conn, local_zip=cvelist_zip, force=force, full=full)
                conn.commit()
                results[name] = f"ok: {outcome} ({time.monotonic() - started:.0f}s)"
            except CvelibError as error:
                conn.rollback()
                store.mark_source(conn, name, "failed", detail=error.message)
                results[name] = f"FAILED: {error.message}"
    finally:
        conn.close()
    return results


# ---- First use -----------------------------------------------------------------------------------------------

FIRST_USE_SOURCES = ["kev", "epss"]
"""What a first use fetches: the two small files (about 2 MB and 3 MB). The CVE List (about 650 MB to download, 1.3 GB
on disk) and the kernel CNA clone stay an explicit `primarysource cve sync`."""


def ensure_synced(fetch: Fetch | None = None) -> None:
    """On a first use, with no index yet, sync only `kev` and `epss`, unless the network setting is `offline` or the
    process is read-only. A refused or failed fetch changes nothing: when no source arrived the half-made index is
    removed, so the caller meets the same "no cve index" error as before. An index that exists is never refreshed
    here, so a second call does not fetch again, and `info` does not call this."""
    try:
        cve_settings().require_network("cve:first use")
    except NetworkDisabled:
        return
    index = config.index_path()
    if index.is_file():
        return
    try:
        with bulk_lock(config.home(), "import"):
            if index.is_file():  # another process fetched while this one waited for the lock
                return
            results = sync(FIRST_USE_SOURCES, fetch=fetch)
            if not any(outcome.startswith("ok") for outcome in results.values()):
                for suffix in ("", "-wal", "-shm"):
                    index.with_name(index.name + suffix).unlink(missing_ok=True)
    except (LibError, OSError):
        for suffix in ("", "-wal", "-shm"):
            with contextlib.suppress(OSError):
                index.with_name(index.name + suffix).unlink(missing_ok=True)
