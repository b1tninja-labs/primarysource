"""Where the openid collection keeps its files.

The home is `$PRIMARYSOURCE_OPENID_HOME`, else `$PRIMARYSOURCE_HOME/openid`, else the per-user
`primarysource/openid`. In it: `pins.json` (sha256 of each document as first fetched) and `corpus/` (`index.json`,
`install.json`, `text/`, `sections.sqlite`); the pages themselves are not kept. `PRIMARYSOURCE_OPENID_CORPUS`
moves just the corpus. Nothing is created until a command writes."""

from __future__ import annotations

from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("openid")


def corpus_dir() -> Path:
    return home() / "corpus"


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"
