"""Where the unicode collection keeps its files.

The home is `$PRIMARYSOURCE_UNICODE_HOME`, else `$PRIMARYSOURCE_HOME/unicode`, else the per-user
`primarysource/unicode`. In it: `pins.json` (sha256 of each document as first fetched) and `corpus/` (`index.json`,
`install.json` with the terms acknowledgement, `text/`, `sections.sqlite`). `PRIMARYSOURCE_UNICODE_CORPUS` moves just
the corpus. Nothing is created until a command writes.
"""

from __future__ import annotations

from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("unicode")


def corpus_dir() -> Path:
    return home() / "corpus"


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"
