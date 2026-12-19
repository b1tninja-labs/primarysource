"""Where the globalplatform collection keeps its files.

The home is `$PRIMARYSOURCE_GLOBALPLATFORM_HOME`, else `$PRIMARYSOURCE_HOME/globalplatform`, else the per-user
`primarysource/globalplatform`. In it: `pins.json` (sha256 of each document as first fetched), `raw/` (the PDFs
as fetched) and `corpus/` (`index.json`, `install.json`, `text/`, `sections.sqlite`).
`PRIMARYSOURCE_GLOBALPLATFORM_CORPUS` moves just the corpus. Nothing is created until a command writes."""

from __future__ import annotations

from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("globalplatform")


def corpus_dir() -> Path:
    return home() / "corpus"


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"
