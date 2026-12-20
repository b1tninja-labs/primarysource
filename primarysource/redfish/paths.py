"""Where the redfish collection keeps its files.

The home is `$PRIMARYSOURCE_REDFISH_HOME`, else `$PRIMARYSOURCE_HOME/redfish`, else the per-user
`primarysource/redfish`. In it: `pins.json` (sha256 of each PDF as first fetched), `raw/` (the PDFs as fetched),
`corpus/` (`index.json`, `install.json`, `text/`, `sections.sqlite`: the two specifications) and `schema/` (the
schema bundle and message registries as fetched, and the index built from them). `PRIMARYSOURCE_REDFISH_CORPUS`
moves just the specifications' corpus. Nothing is created until a command writes.
"""

from __future__ import annotations

from pathlib import Path

from primarysource.home import collection_home

PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def home() -> Path:
    return collection_home("redfish")


def corpus_dir() -> Path:
    return home() / "corpus"


def schema_dir() -> Path:
    return home() / "schema"


def sources_file() -> Path:
    return PACKAGE_DATA / "sources.toml"


def bundles_file() -> Path:
    return PACKAGE_DATA / "bundles.toml"
