"""`data/bundles.toml`: the ZIPs the schema reader fetches (DSP8010, DSP8011), each pinned by sha256."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from primarysource.errors import LibError

_ID = re.compile(r"[a-z0-9]+")
_DIGEST = re.compile(r"[0-9a-f]{64}")
KINDS = ("schema", "registry")


@dataclass(frozen=True, slots=True)
class Bundle:
    bundle_id: str
    number: str
    title: str
    version: str
    date: str
    kind: str
    """`schema` (JSON Schema files under `json-schema/`) or `registry` (message registry JSON files)."""
    url: str
    licence: str
    sha256: str = ""
    size: int = 0
    note: str = ""


@dataclass(frozen=True, slots=True)
class BundleList:
    hosts: tuple[str, ...]
    bundles: tuple[Bundle, ...]
    interval: float = 1.0
    robots: bool = False
    """`robots = true` in the list: each host's `robots.txt` is read before its first request."""


def parse(text: str) -> BundleList:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise LibError(f"bundles.toml is not valid TOML: {exc}", "") from exc
    out: list[Bundle] = []
    for entry in data.get("bundle", []):
        label = str(entry.get("bundle_id", "?"))
        problems = [
            message
            for bad, message in (
                (not _ID.fullmatch(label), "bundle_id is lowercase letters and digits"),
                (entry.get("kind") not in KINDS, f"kind is one of {', '.join(KINDS)}"),
                (not str(entry.get("url", "")).startswith("https://"), "url is https"),
                (entry.get("sha256") and not _DIGEST.fullmatch(str(entry["sha256"])), "sha256 is 64 hex digits"),
                (not entry.get("licence"), "a licence reading is recorded"),
            )
            if bad
        ]
        if problems:
            raise LibError(f"bundle {label}: {'; '.join(problems)}", "fix data/bundles.toml")
        out.append(
            Bundle(
                bundle_id=label,
                number=str(entry["number"]),
                title=str(entry["title"]),
                version=str(entry["version"]),
                date=str(entry.get("date", "")),
                kind=str(entry["kind"]),
                url=str(entry["url"]),
                licence=str(entry["licence"]),
                sha256=str(entry.get("sha256", "")),
                size=int(entry.get("size", 0)),
                note=str(entry.get("note", "")),
            )
        )
    ids = [b.bundle_id for b in out]
    if len(set(ids)) != len(ids):
        raise LibError("bundles.toml repeats a bundle_id", "")
    return BundleList(
        tuple(data.get("hosts", ())), tuple(out), float(data.get("interval", 1.0)), bool(data.get("robots", False))
    )


def load(path: Path) -> BundleList:
    try:
        return parse(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise LibError(f"cannot read {path}: {exc}", "") from exc
