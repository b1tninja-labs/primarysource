"""Where the elf collection keeps its files.

The home is `$PRIMARYSOURCE_ELF_HOME`, else `$PRIMARYSOURCE_HOME/elf`, else the per-user `primarysource/elf`.
In it: `pins.json` (sha256 of each document as first fetched), `raw/` (the PDFs as fetched) and `corpus/`
(`index.json`, `install.json`, `text/`, `sections.sqlite`). `PRIMARYSOURCE_ELF_CORPUS` moves just the corpus.
Nothing is created until a command writes.
"""

from __future__ import annotations

import os
from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("elf")


def corpus_dir() -> Path:
    return home() / "corpus"


def probe_home() -> Path:
    """Where `status` and `auto` look: the corpus when `PRIMARYSOURCE_ELF_CORPUS` moves it, else the home."""
    moved = os.environ.get("PRIMARYSOURCE_ELF_CORPUS")
    return Path(moved) if moved else home()


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"
