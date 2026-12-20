"""Fetch the machine-readable architecture archive, pin it and keep it as fetched.

**Pacing.** One request to `developer.arm.com` (the permalink of the download), with the shared
`primarysource-importer`
User-Agent, never under a second after another request. `developer.arm.com`'s `robots.txt` answers 403 to this client
(read 2026-12-19), so nothing is crawled: the one address the download page publishes is requested, once, and only
when the user runs the command.

**Pins.** `mrs.toml` carries the archive's sha256 once it is first fetched; bytes that differ are refused. A bundle
with no sha256 there is pinned in `install.json` when first fetched, and changed bytes are refused unless `repin`.
"""

from __future__ import annotations

import tarfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from primarysource.arm.mrs import store
from primarysource.arm.mrs.bundles import Bundle, BundleList
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.fsutil import atomic_write, sha256

MAX_BUNDLE = 128 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Outcome:
    bundle_id: str
    status: str  # imported | unchanged | changed | failed
    note: str = ""


def new_fetcher(listed: BundleList) -> Fetcher:
    return Fetcher(listed.hosts, min_interval=listed.interval, collection="arm")


def select(listed: BundleList, ids: Sequence[str]) -> list[Bundle]:
    by_id = {b.bundle_id: b for b in listed.bundles}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise LibError(f"not in the bundle list: {', '.join(missing)}", "run `mrs list` to see the ids")
    return [by_id[i] for i in ids] if ids else list(listed.bundles)


def _check_archive(data: bytes, bundle: Bundle) -> None:
    """The bytes are a gzip tar holding the three JSON files the reader needs; nothing is unpacked."""
    try:
        names = store.member_names(data)
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise LibError(f"{bundle.url} is not a gzip tar archive: {exc}", "nothing was written") from exc
    missing = [w for w in store.WANTED if not any(n.endswith(w) for n in names)]
    if missing:
        raise LibError(
            f"{bundle.url} holds no {', '.join(missing)}",
            "the publisher may have changed the layout; nothing was written",
        )


def fetch(
    home: Path,
    bundles: Sequence[Bundle],
    fetcher: Fetcher,
    *,
    force: bool = False,
    repin: bool = False,
    progress: Callable[[Outcome], None] | None = None,
) -> list[Outcome]:
    record = store.read_record(home)
    outcomes: list[Outcome] = []
    changed = False
    for bundle in bundles:
        have = record["bundles"].get(bundle.bundle_id)
        path = store.archive_path(home, bundle.bundle_id)
        try:
            if have is not None and path.is_file() and not (force or repin) and have["sha256"] == bundle.sha256:
                outcome = Outcome(bundle.bundle_id, "unchanged")
            else:
                outcome = _one(home, bundle, fetcher, record, repin)
                changed = changed or outcome.status == "imported"
        except LibError as exc:
            outcome = Outcome(bundle.bundle_id, "failed", exc.message + (f" ({exc.hint})" if exc.hint else ""))
        outcomes.append(outcome)
        if progress:
            progress(outcome)
    if (changed or not (home / store.INDEX_FILE).is_file()) and record["bundles"]:
        store.Store(home).rebuild_index()
    return outcomes


def _one(home: Path, bundle: Bundle, fetcher: Fetcher, record: dict[str, object], repin: bool) -> Outcome:
    data = fetcher.get(bundle.url, MAX_BUNDLE)
    digest = sha256(data)
    if bundle.sha256 and digest != bundle.sha256:
        raise LibError(
            f"sha256 {digest} is not the {bundle.sha256} that mrs.toml records",
            "the publisher replaced the file; check the new one, then update mrs.toml",
        )
    bundles = record["bundles"]
    assert isinstance(bundles, dict)  # noqa: S101
    pinned = bundles.get(bundle.bundle_id, {}).get("sha256")
    if pinned and pinned != digest and not repin:
        return Outcome(
            bundle.bundle_id, "changed", f"the bytes differ from the pin ({pinned[:12]}); --repin accepts them"
        )
    _check_archive(data, bundle)
    atomic_write(store.archive_path(home, bundle.bundle_id), data)
    bundles[bundle.bundle_id] = {
        "number": bundle.number,
        "version": bundle.version,
        "url": bundle.url,
        "sha256": digest,
        "size": len(data),
        "retrieved": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    store.write_record(home, record)
    return Outcome(bundle.bundle_id, "imported", f"{len(data):,} bytes, sha256 {digest[:12]}")
