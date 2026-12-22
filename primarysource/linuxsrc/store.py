"""What `fetch` keeps under the collection's home.

    <home>/repos/<repo path with / as __>/refs.json            refspec -> commit, kind and when it was resolved
                                          /<commit>/edition.json      the edition: repo, refspecs, files fetched
                                          /<commit>/files/<path>.json one file: text, digest, licence, sections
                                          /<commit>/index.sqlite      the full-text index of the edition
    <home>/pins.json    the digests recorded the first time a catalogue path was fetched at the pinned commit

An edition is one repository at one commit; `fetch` adds files to it one at a time, so an edition holds only the
paths a human asked for. Files are written through a temporary file and renamed, so a reader never sees half of one.
Nothing here writes under the source tree.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from primarysource.errors import LibError
from primarysource.fsutil import atomic_write
from primarysource.linuxsrc.csections import CSection

INDEX = "index.sqlite"
_COMMIT = re.compile(r"[0-9a-f]{40}")


def slug(repo_path: str) -> str:
    return repo_path.replace("/", "__")


def _write_json(path: Path, value: Any) -> None:
    atomic_write(path, (json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def _read_json(path: Path, name: str = "linuxsrc") -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LibError(
            f"{path} is unreadable ({exc})", "", f"primarysource {name} fetch <path>@<refspec> --force"
        ) from exc


@dataclass(frozen=True, slots=True)
class StoredFile:
    path: str
    sha256: str
    size: int
    licence: str
    text: str
    sections: tuple[CSection, ...]
    warnings: tuple[str, ...]
    blob: str = ""
    """The git object id of the file's bytes."""

    @property
    def lines(self) -> list[str]:
        out = self.text.split("\n")
        if out and out[-1] == "":
            out.pop()
        return out


class Edition:
    """One repository at one commit, opened for reading."""

    def __init__(self, path: Path, name: str = "linuxsrc") -> None:
        self.path = path
        self.name = name
        self.record: dict[str, Any] = _read_json(path / "edition.json", name)

    @property
    def commit(self) -> str:
        return str(self.record["commit"])

    @property
    def repo_path(self) -> str:
        return str(self.record["repo_path"])

    @property
    def files(self) -> dict[str, Any]:
        found: dict[str, Any] = self.record["files"]
        return found

    @property
    def index_path(self) -> Path:
        return self.path / INDEX

    def recut(self, path: str, sections: tuple[CSection, ...], warnings: tuple[str, ...]) -> None:
        """Replace the sections of an imported file, for a scanner that now cuts its stored text differently."""
        target = self.path / "files" / (urllib.parse.quote(path, safe="") + ".json")
        data = _read_json(target, self.name)
        data["sections"] = [s.to_json() for s in sections]
        data["warnings"] = list(warnings)
        _write_json(target, data)
        self.files[path]["sections"] = len(sections)
        _write_json(self.path / "edition.json", self.record)

    def load(self, path: str) -> StoredFile:
        if path not in self.files:
            raise LibError(
                f"{path} is not imported at {self.commit[:12]}", f"primarysource {self.name} list shows what is"
            )
        data = _read_json(self.path / "files" / (urllib.parse.quote(path, safe="") + ".json"), self.name)
        return StoredFile(
            str(data["path"]),
            str(data["sha256"]),
            int(data["size"]),
            str(data["licence"]),
            str(data["text"]),
            tuple(CSection.from_json(row) for row in data["sections"]),
            tuple(str(w) for w in data["warnings"]),
            str(data.get("blob", "")),
        )


class Home:
    """The collection's home folder."""

    def __init__(self, root: Path, name: str = "linuxsrc") -> None:
        self.root = root
        self.name = name

    def repo_dir(self, repo_path: str) -> Path:
        return self.root / "repos" / slug(repo_path)

    def refs(self, repo_path: str) -> dict[str, dict[str, str]]:
        path = self.repo_dir(repo_path) / "refs.json"
        if not path.is_file():
            return {}
        found: dict[str, dict[str, str]] = _read_json(path, self.name)
        return found

    def record_ref(self, repo_path: str, refspec: str, kind: str, commit: str, when: str) -> None:
        refs = self.refs(repo_path)
        refs[refspec] = {"commit": commit, "kind": kind, "resolved": when}
        _write_json(self.repo_dir(repo_path) / "refs.json", refs)

    def editions(self, repo_path: str | None = None) -> list[Edition]:
        """Every readable edition (of one repository, or all), newest first."""
        base = self.root / "repos"
        found: list[Edition] = []
        if not base.is_dir():
            return found
        for repo_dir in sorted(base.iterdir()):
            if repo_path is not None and repo_dir.name != slug(repo_path):
                continue
            for child in sorted(repo_dir.iterdir()) if repo_dir.is_dir() else []:
                if child.is_dir() and _COMMIT.fullmatch(child.name) and (child / "edition.json").is_file():
                    try:
                        found.append(Edition(child, self.name))
                    except LibError:
                        continue
        found.sort(key=lambda e: str(e.record.get("updated", "")), reverse=True)
        return found

    def edition(self, repo_path: str, commit: str) -> Edition | None:
        path = self.repo_dir(repo_path) / commit
        return Edition(path, self.name) if (path / "edition.json").is_file() else None

    def write_file(
        self,
        repo_path: str,
        commit: str,
        meta: Mapping[str, Any],
        stored: StoredFile,
        when: str,
    ) -> Edition:
        """Add `stored` to the edition of `commit` (created if new). `meta` is what the edition records on creation:
        the repository alias, the refspecs, the URL and how the bytes were read."""
        base = self.repo_dir(repo_path) / commit
        record: dict[str, Any] = {}
        if (base / "edition.json").is_file():
            record = _read_json(base / "edition.json", self.name)
        else:
            record = {"commit": commit, "repo_path": repo_path, "created": when, "files": {}, "refspecs": []}
        for refspec in meta.get("refspecs", []):
            if refspec not in record["refspecs"]:
                record["refspecs"].append(refspec)
        record["repo"] = meta.get("repo", record.get("repo", repo_path))
        for key in ("user_agent", "url", "canonical", "fetched_with", "commit_date"):
            record[key] = meta.get(key, record.get(key, ""))
        record["updated"] = when
        record["files"][stored.path] = {
            "sha256": stored.sha256,
            "blob": stored.blob,
            "size": stored.size,
            "licence": stored.licence,
            "lines": len(stored.lines),
            "sections": len(stored.sections),
            "fetched": when,
        }
        payload = {
            "path": stored.path,
            "sha256": stored.sha256,
            "blob": stored.blob,
            "size": stored.size,
            "licence": stored.licence,
            "text": stored.text,
            "sections": [s.to_json() for s in stored.sections],
            "warnings": list(stored.warnings),
        }
        _write_json(base / "files" / (urllib.parse.quote(stored.path, safe="") + ".json"), payload)
        _write_json(base / "edition.json", record)
        return Edition(base, self.name)

    # -- digests recorded the first time a catalogue path was fetched at the pinned commit -----------------

    def pins(self) -> dict[str, dict[str, dict[str, str]]]:
        path = self.root / "pins.json"
        if not path.is_file():
            return {}
        found: dict[str, dict[str, dict[str, str]]] = _read_json(path, self.name)
        return found

    def record_pin(self, commit: str, path: str, sha256: str, blob: str) -> None:
        pins = self.pins()
        pins.setdefault(commit, {})[path] = {"sha256": sha256, "blob": blob}
        _write_json(self.root / "pins.json", pins)
