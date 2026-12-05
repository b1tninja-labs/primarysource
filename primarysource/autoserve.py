"""`primarysource mcp --collection auto`: serve every registered collection that has local data.

A client config that names collections one by one must be edited, and the client restarted, for each collection
that gains data, and a collection left out has no tools and no hint why. `auto` replaces the list: a collection is
served when its home folder (the one `status` reads) exists and holds something, and its server imports. One that
does not qualify is skipped, and `primarysource_collections` (a tool of the composed server) says why. Named
collections beside `auto` are always served, and failing to serve one of them is still an error.

"Holds something" means data: a collection with an index probe (`status.INDEXED`) needs an index file the way
`status` finds it; any other needs one regular, non-hidden, non-empty file that is not scratch (a log, a temp or
partial download, a backup, a manifest). `.gitkeep`, empty subfolders and logs alone are no data.
`--exclude-collection NAME` removes a collection from `auto`, and the report says `excluded`.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from primarysource import registry, status
from primarysource.errors import LibError

AUTO = "auto"


@dataclass(frozen=True, slots=True)
class Detection:
    served: tuple[str, ...]
    skipped: dict[str, str] = field(default_factory=dict)


EXCLUDED = "excluded"
SCRATCH_SUFFIXES = (".log", ".tmp", ".temp", ".part", ".partial", ".crdownload", ".bak", ".swp", ".lock", "~")
"""A file ending so is never data: logs, temporary and half-downloaded files, backups, editor and lock files."""


def _is_scratch(name: str) -> bool:
    lowered = name.lower()
    return lowered.startswith(".") or lowered.endswith(SCRATCH_SUFFIXES) or lowered.startswith("manifest")


def _has_file(folder: Path) -> bool:
    """A regular, visible, non-empty, non-scratch file anywhere below `folder`; links are not followed."""
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if _has_file(Path(entry.path)):
                        return True
                elif (
                    not _is_scratch(entry.name)
                    and entry.is_file(follow_symlinks=False)
                    and entry.stat(follow_symlinks=False).st_size > 0
                ):
                    return True
    except OSError:
        return False
    return False


def _has_data(home: Path, name: str | None = None) -> bool:
    """Whether `home` holds data of collection `name`: an index file when the collection has an index probe
    (the files `status` lists), else a real file (`_has_file`). Without a name only the file test applies."""
    try:
        if not home.is_dir():
            return False
        if name is not None and name in status.INDEXED:
            return any(path.stat().st_size > 0 for path in status._walk(home))
        return _has_file(home)
    except OSError:
        return False


def detect(names: tuple[str, ...] | None = None, exclude: Iterable[str] = ()) -> Detection:
    """Which of `names` (default: every registered collection) to serve, and why each other is not.

    A collection in `exclude` is skipped as `excluded` before anything is loaded or looked at."""
    served: list[str] = []
    skipped: dict[str, str] = {}
    excluded = frozenset(exclude)
    for name in names if names is not None else registry.available():
        if name in excluded:
            skipped[name] = EXCLUDED
            continue
        try:
            collection = registry.load(name)
        except LibError as exc:
            skipped[name] = f"not loadable: {exc.message}" + (f" ({exc.hint})" if exc.hint else "")
            continue
        if not collection.server:
            skipped[name] = "has no MCP tools"
            continue
        home = status._resolve_home(name, status.INDEXED.get(name))
        if not _has_data(home, name):
            skipped[name] = f"no data in {home}"
            continue
        served.append(name)
    return Detection(tuple(served), skipped)


def report(detection: Detection) -> str:
    """The text of the `primarysource_collections` tool."""
    lines = [f"served ({len(detection.served)}): {', '.join(detection.served) or 'none'}"]
    if detection.skipped:
        lines += ["", f"not served ({len(detection.skipped)}):"]
        lines += [f"  {name}: {why}" for name, why in sorted(detection.skipped.items())]
    lines += [
        "",
        "A collection is served when its home folder has data (an index, or a real non-scratch file).",
        "Import or fetch it (`primarysource <name> --help`),",
        "or set PRIMARYSOURCE_HOME / the collection's own home variable, then restart the MCP client.",
    ]
    return "\n".join(lines) + "\n"
