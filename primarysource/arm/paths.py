"""Where the arm collection keeps its files.

The home is `$PRIMARYSOURCE_ARM_HOME`, else `$PRIMARYSOURCE_HOME/arm`, else the per-user `primarysource/arm`. In it:
`pins.json` (sha256 of each document as first imported), `raw/` (the PDFs as imported), `corpus/` (`index.json`,
`install.json`, `text/`, `sections.sqlite`: the ABI documents and any manual the owner imported) and `mrs/` (the
Arm machine-readable architecture archive as fetched, and the register and instruction index built from it).
`PRIMARYSOURCE_ARM_CORPUS` moves just the documents' corpus. Nothing is created until a command writes.
"""

from __future__ import annotations

from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("arm")


def corpus_dir() -> Path:
    return home() / "corpus"


def mrs_dir() -> Path:
    return home() / "mrs"


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"


def bundles_file() -> Path:
    return PACKAGE_DATA / "mrs.toml"
