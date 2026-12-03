"""Has ``usnistgov/oscal-content`` moved past the commit every ``[[oscal]]`` entry is pinned to?

``python -m primarysource.nist.ingest.oscal_pin`` reads the pins from ``sources.toml``, asks GitHub for the head of
``main`` (one read-only API call) and says whether any pin is behind it. It changes nothing: moving a pin is a
deliberate edit of ``sources.toml`` followed by a re-render. The head lookup is a parameter so the check runs
offline in tests.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from primarysource.errors import LibError
from primarysource.nist.ingest.oscal import OscalError, OscalSource, load_oscal_sources
from primarysource.nist.paths import data_dir, sources_file

HEAD_URL = "https://api.github.com/repos/usnistgov/oscal-content/commits/main"
USER_AGENT = "primarysource-oscal-pin/0.1 (one read-only request)"
_SHA = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class PinReport:
    head: str
    pins: dict[str, tuple[str, ...]]  # pinned commit -> the doc_ids pinned to it

    @property
    def behind(self) -> dict[str, tuple[str, ...]]:
        return {commit: docs for commit, docs in self.pins.items() if commit != self.head}

    @property
    def drifted(self) -> bool:
        return bool(self.behind)

    def as_text(self) -> str:
        lines = [f"head: {self.head}"]
        for commit, docs in sorted(self.pins.items()):
            state = "current" if commit == self.head else "behind head"
            lines.append(f"pin {commit} ({state}): {', '.join(docs)}")
        lines.append(
            "drift: yes, "
            f"{sum(len(d) for d in self.behind.values())} of {sum(len(d) for d in self.pins.values())} "
            "catalogues are pinned to an older commit"
            if self.drifted
            else "drift: none"
        )
        return "\n".join(lines)


def fetch_head() -> str:
    """The commit ``main`` points at, from the GitHub API (the only network call this module makes)."""
    request = urllib.request.Request(
        HEAD_URL, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            sha = json.loads(response.read().decode("utf-8")).get("sha", "")
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise LibError(f"cannot read the head of usnistgov/oscal-content ({error})", "retry when online") from error
    return str(sha)


def check_pins(sources: Sequence[OscalSource], head: Callable[[], str] = fetch_head) -> PinReport:
    """Compare every pinned commit with the repository head. A head that is not a commit id is an error."""
    if not sources:
        raise LibError("sources.toml has no [[oscal]] entries to check", "add them with their commit and blob")
    sha = head().strip().lower()
    if not _SHA.match(sha):
        raise LibError(f"the repository head {sha!r} is not a 40-digit commit id", "retry; report it if it persists")
    pins: dict[str, list[str]] = {}
    for source in sources:
        pins.setdefault(source.commit.lower(), []).append(source.doc_id)
    return PinReport(sha, {commit: tuple(docs) for commit, docs in pins.items()})


def main(argv: Sequence[str] | None = None, head: Callable[[], str] = fetch_head) -> int:
    """Print the report; exit 0 when every pin is the head, 1 on drift, 2 when the check could not run."""
    args = list(sys.argv[1:] if argv is None else argv)
    path = Path(args[0]) if args else sources_file(data_dir())
    try:
        report = check_pins(load_oscal_sources(path), head)
    except (LibError, OscalError) as error:
        text = error.as_text() if isinstance(error, LibError) else f"error: {error}"
        print(text, file=sys.stderr)
        return 2
    print(report.as_text())
    return 1 if report.drifted else 0


if __name__ == "__main__":
    raise SystemExit(main())
