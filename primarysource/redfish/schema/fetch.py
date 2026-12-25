"""Fetch the schema and registry ZIPs, pin them and index them.

**Pacing.** Requests go to `www.dmtf.org` only, `interval` seconds apart (one a second), with the shared
`primarysource-importer` User-Agent. A fetch is two requests (two ZIPs, 77 MB together). `www.dmtf.org`'s
robots.txt disallows several AI crawlers by name; the collection identifies itself as `primarysource`, fetches only
the files the user asked for by running the command, and never crawls.

**Pins.** `bundles.toml` carries each ZIP's sha256 as first fetched; bytes that differ are refused. A bundle with
no sha256 there is pinned in `install.json` when first fetched, and changed bytes are refused unless `repin`.
"""

from __future__ import annotations

import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.fsutil import atomic_write, sha256
from primarysource.redfish.schema import store
from primarysource.redfish.schema.bundles import Bundle, BundleList

MAX_BUNDLE = 256 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Outcome:
    bundle_id: str
    status: str  # imported | unchanged | changed | failed
    note: str = ""


def new_fetcher(listed: BundleList) -> Fetcher:
    return Fetcher(listed.hosts, min_interval=listed.interval, collection="redfish", robots=listed.robots)


def select(listed: BundleList, ids: Sequence[str]) -> list[Bundle]:
    by_id = {b.bundle_id: b for b in listed.bundles}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise LibError(f"not in the bundle list: {', '.join(missing)}", "run `schema list` to see the ids")
    return [by_id[i] for i in ids] if ids else list(listed.bundles)


def _check_zip(data: bytes, bundle: Bundle) -> None:
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile as exc:
        raise LibError(f"{bundle.url} is not a ZIP", "the publisher may have moved it; nothing was written") from exc
    wanted = "json-schema/" if bundle.kind == "schema" else ".json"
    if not any(wanted in n for n in names):
        raise LibError(f"{bundle.url} holds no {wanted} files", "the publisher may have changed the layout")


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
        path = store.zip_path(home, bundle.bundle_id)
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
            f"sha256 {digest} is not the {bundle.sha256} that bundles.toml records",
            "the publisher replaced the file; check the new one, then update bundles.toml",
        )
    bundles = record["bundles"]
    assert isinstance(bundles, dict)  # noqa: S101
    pinned = bundles.get(bundle.bundle_id, {}).get("sha256")
    if pinned and pinned != digest and not repin:
        return Outcome(
            bundle.bundle_id, "changed", f"the bytes differ from the pin ({pinned[:12]}); --repin accepts them"
        )
    _check_zip(data, bundle)
    atomic_write(store.zip_path(home, bundle.bundle_id), data)
    bundles[bundle.bundle_id] = {
        "number": bundle.number,
        "version": bundle.version,
        "kind": bundle.kind,
        "url": bundle.url,
        "sha256": digest,
        "size": len(data),
        "retrieved": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    store.write_record(home, record)
    return Outcome(bundle.bundle_id, "imported", f"{len(data):,} bytes, sha256 {digest[:12]}")
