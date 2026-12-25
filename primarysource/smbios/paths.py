"""Where the smbios collection keeps its files.

The home is `$PRIMARYSOURCE_SMBIOS_HOME`, else `$PRIMARYSOURCE_HOME/smbios`, else the per-user `primarysource/smbios`.
In it: `pins.json` (sha256 of each document as first fetched), `raw/` (the PDFs as fetched) and `corpus/`
(`index.json`, `install.json`, `text/`, `sections.sqlite`). `PRIMARYSOURCE_SMBIOS_CORPUS` moves just the corpus.
Nothing is created until a command writes.
"""

from __future__ import annotations

from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("smbios")


def corpus_dir() -> Path:
    return home() / "corpus"


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"
