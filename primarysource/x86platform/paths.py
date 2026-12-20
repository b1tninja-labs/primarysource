"""Where the x86platform collection keeps its files.

The home is `$PRIMARYSOURCE_X86PLATFORM_HOME`, else `$PRIMARYSOURCE_HOME/x86platform`, else the per-user
`primarysource/x86platform`. In it: `pins.json` (sha256 of each document as first fetched or imported), `raw/` (the
PDFs as fetched or imported) and `corpus/` (`index.json`, `install.json`, `text/`, `sections.sqlite`).
`PRIMARYSOURCE_X86PLATFORM_CORPUS` moves just the corpus. Nothing is created until a command writes."""

from __future__ import annotations

from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("x86platform")


def corpus_dir() -> Path:
    return home() / "corpus"


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"
