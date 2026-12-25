"""`data/mrs.toml`: the machine-readable architecture archives the `arm mrs` reader fetches, each pinned by sha256."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from primarysource.errors import LibError

_ID = re.compile(r"[a-z0-9-]+")
_DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class Bundle:
    bundle_id: str
    number: str
    title: str
    version: str
    date: str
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


def parse(text: str) -> BundleList:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise LibError(f"mrs.toml is not valid TOML: {exc}", "") from exc
    out: list[Bundle] = []
    for entry in data.get("bundle", []):
        label = str(entry.get("bundle_id", "?"))
        problems = [
            message
            for bad, message in (
                (not _ID.fullmatch(label), "bundle_id is lowercase letters, digits and hyphens"),
                (not str(entry.get("url", "")).startswith("https://"), "url is https"),
                (entry.get("sha256") and not _DIGEST.fullmatch(str(entry["sha256"])), "sha256 is 64 hex digits"),
                (not entry.get("licence"), "a licence reading is recorded"),
            )
            if bad
        ]
        if problems:
            raise LibError(f"bundle {label}: {'; '.join(problems)}", "fix data/mrs.toml")
        out.append(
            Bundle(
                bundle_id=label,
                number=str(entry["number"]),
                title=str(entry["title"]),
                version=str(entry["version"]),
                date=str(entry.get("date", "")),
                url=str(entry["url"]),
                licence=str(entry["licence"]),
                sha256=str(entry.get("sha256", "")),
                size=int(entry.get("size", 0)),
                note=str(entry.get("note", "")),
            )
        )
    ids = [b.bundle_id for b in out]
    if not out or len(set(ids)) != len(ids):
        raise LibError("mrs.toml is empty or repeats a bundle_id", "")
    interval = float(data.get("interval", 1.0))
    if interval < 1.0:
        raise LibError(f"interval {interval} is under the 1 second floor", "")
    return BundleList(tuple(data.get("hosts", ())), tuple(out), interval)


def load(path: Path) -> BundleList:
    try:
        return parse(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise LibError(f"cannot read {path}: {exc}", "") from exc
