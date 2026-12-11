"""Fetch one schema version's class files, pin them and index them.

**Pacing.** `schemas.dmtf.org` has no robots.txt (looked 2026-12-10); requests are `MIN_INTERVAL` seconds apart, to
that host only. The directory listing names the files. A run that stops part way is resumed by running it again:
stored files are skipped, and the record is saved every `SAVE_EVERY` files.

**Pins.** `install.json` records each file's sha256 as first fetched; `--force` fetches again and refuses different
bytes unless `--repin`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from primarysource.cimschema import store, xmlclass
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.fsutil import atomic_write, sha256

HOSTS = ("schemas.dmtf.org",)
BASE = "https://schemas.dmtf.org/wbem/cim-xml/2.2.0/cim-schema/"
DEFAULT_VERSION = "2.55.0"
MIN_INTERVAL = 1.0
SAVE_EVERY = 50
MAX_LISTING = 4 * 1024 * 1024
VERSION = re.compile(r"\d+\.\d+\.\d+\+?")
_FILE = re.compile(r'href="([A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+)\.xml"')
_NOT_A_CLASS = {"class_index"}


@dataclass(frozen=True, slots=True)
class Outcome:
    name: str
    status: str  # imported | unchanged | changed | failed
    note: str = ""


def new_fetcher(min_interval: float = MIN_INTERVAL) -> Fetcher:
    return Fetcher(HOSTS, min_interval=min_interval, collection="cimschema")


def listing(fetcher: Fetcher, version: str) -> list[str]:
    """The class names the version's directory lists."""
    if not VERSION.fullmatch(version):
        raise LibError(f"not a schema version: {version!r}", "versions look like 2.55.0 (a '+' adds experimental)")
    page = fetcher.get(f"{BASE}{version}/", MAX_LISTING).decode("utf-8", "replace")
    names = sorted(set(_FILE.findall(page)) - _NOT_A_CLASS)
    if not names:
        raise LibError(f"the listing of schema {version} names no class files", "check the version exists")
    return names


def fetch(
    home: Path,
    version: str,
    fetcher: Fetcher,
    names: Sequence[str] = (),
    *,
    force: bool = False,
    repin: bool = False,
    progress: Callable[[Outcome], None] | None = None,
) -> list[Outcome]:
    listed = listing(fetcher, version)
    unknown = [n for n in names if n not in listed]
    if unknown:
        raise LibError(f"schema {version} has no class {', '.join(unknown)}", "names are case-sensitive here")
    record = store.read_record(home)
    classes = record["versions"].setdefault(version, {})
    record["active"] = version
    outcomes: list[Outcome] = []
    for count, name in enumerate(names or listed, 1):
        try:
            outcome = _one(home, version, name, fetcher, classes, force, repin)
        except LibError as exc:
            outcome = Outcome(name, "failed", exc.message)
        outcomes.append(outcome)
        if progress:
            progress(outcome)
        if count % SAVE_EVERY == 0:
            store.write_record(home, record)
    store.write_record(home, record)
    store.rebuild_index(home)
    return outcomes


def _one(
    home: Path,
    version: str,
    name: str,
    fetcher: Fetcher,
    classes: dict[str, dict[str, object]],
    force: bool,
    repin: bool,
) -> Outcome:
    have = classes.get(name)
    if have is not None and not force:
        return Outcome(name, "unchanged")
    data = fetcher.get(f"{BASE}{version}/{name}.xml", xmlclass.MAX_FILE)
    digest = sha256(data)
    if have is not None and have["sha256"] != digest and not repin:
        return Outcome(name, "changed", "the bytes differ from the pin; --repin accepts them")
    found = xmlclass.parse(data)
    if found.name != name:
        raise LibError(f"{name}.xml defines {found.name}", "the publisher's listing and file disagree")
    atomic_write(store.class_path(home, version, name), data)
    classes[name] = {"sha256": digest, "size": len(data), "superclass": found.superclass}
    return Outcome(name, "imported")
