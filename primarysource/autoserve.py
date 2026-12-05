"""`primarysource mcp --collection auto`: serve every registered collection that has local data.

A client config that names collections one by one must be edited, and the client restarted, for each collection
that gains data, and a collection left out has no tools and no hint why. `auto` replaces the list: a collection is
served when its home folder (the one `status` reads) exists and holds something, and its server imports. One that
does not qualify is skipped, and `primarysource_collections` (a tool of the composed server) says why. Named
collections beside `auto` are always served, and failing to serve one of them is still an error.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from primarysource import registry, status
from primarysource.errors import LibError

AUTO = "auto"


@dataclass(frozen=True, slots=True)
class Detection:
    served: tuple[str, ...]
    skipped: dict[str, str] = field(default_factory=dict)


def _has_data(home: Path) -> bool:
    try:
        return home.is_dir() and any(home.iterdir())
    except OSError:
        return False


def detect(names: tuple[str, ...] | None = None) -> Detection:
    """Which of `names` (default: every registered collection) to serve, and why each other is not."""
    served: list[str] = []
    skipped: dict[str, str] = {}
    for name in names if names is not None else registry.available():
        try:
            collection = registry.load(name)
        except LibError as exc:
            skipped[name] = f"not loadable: {exc.message}" + (f" ({exc.hint})" if exc.hint else "")
            continue
        if not collection.server:
            skipped[name] = "has no MCP tools"
            continue
        home = status._resolve_home(name, status.INDEXED.get(name))
        if not _has_data(home):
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
        "A collection is served when its home folder has data. Import or fetch it (`primarysource <name> --help`),",
        "or set PRIMARYSOURCE_HOME / the collection's own home variable, then restart the MCP client.",
    ]
    return "\n".join(lines) + "\n"
