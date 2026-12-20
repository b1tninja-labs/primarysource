"""Where the mips collection keeps its files.

The home is `$PRIMARYSOURCE_MIPS_HOME`, else `$PRIMARYSOURCE_HOME/mips`, else the per-user `primarysource/mips`. In
it: `pins.json` (sha256 of each document as first imported), `raw/` (the PDFs as imported) and `corpus/`
(`index.json`, `install.json`, `text/`, `sections.sqlite`). `PRIMARYSOURCE_MIPS_CORPUS` moves just the corpus.
Nothing is created until a command writes.
"""

from __future__ import annotations

from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("mips")


def corpus_dir() -> Path:
    return home() / "corpus"


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"
