"""Test support every collection needs: a machine with no corpus, and invented corpora to put on it.

Tests must pass with no corpus anywhere (AGENTS.md), and must not read the owner's: a developer's machine sets
`PRIMARYSOURCE_HOME`, per-collection `*_HOME` variables and a checkout `.env`. `isolate` removes all of it and
refuses the network. `install` then puts an invented corpus of the named collections in that empty home, using
the per-format builders the collections' own tests use.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import c2sp_fixture
import iana_fixture
import pytest
import usbids_fixture

from primarysource import cli
from primarysource.iana import index as iana_index

SETTINGS = ("PRIMARYSOURCE_", "RFCLIB_", "ITULIB_", "NISTLIB_", "USBLIB_", "CVELIB_", "ZIMLORE_")
"""Variable prefixes that point a collection at a corpus or change how it reads one."""

_USER_DIRECTORIES = ("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "XDG_DATA_HOME")


def _c2sp(home: Path) -> None:
    c2sp_fixture.install(home / "c2sp")


def _iana(home: Path) -> None:
    iana_fixture.install(home)
    iana_index.build(home / "iana")


def _usbids(home: Path) -> None:
    usbids_fixture.install(home)


INSTALLERS: dict[str, Callable[[Path], None]] = {"c2sp": _c2sp, "iana": _iana, "usbids": _usbids}
"""Collection name -> a function that puts an invented corpus of it, search index included, under a
`PRIMARYSOURCE_HOME`."""


def isolate(monkeypatch: pytest.MonkeyPatch, root: Path) -> Path:
    """Point every collection at an empty home under `root` and return it: no setting of this machine is left,
    the per-user directories are under `root` too, no `.env` is loaded and the network is off."""
    for key in list(os.environ):
        if key.startswith(SETTINGS):
            monkeypatch.delenv(key)
    user = root / "user"
    user.mkdir(parents=True, exist_ok=True)
    for name in _USER_DIRECTORIES:
        monkeypatch.setenv(name, str(user))
    home = root / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(home))
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    monkeypatch.setattr(cli, "load_env", lambda: ())
    return home


def install(monkeypatch: pytest.MonkeyPatch, home: Path, *collections: str) -> None:
    """Put the invented corpus of each named collection under `home` (as `isolate` returned it). The importers
    run as they do for a user, over fake transports, so the network setting is lifted while they do."""
    with monkeypatch.context() as open_network:
        open_network.setenv("PRIMARYSOURCE_NETWORK", "auto")
        for name in collections:
            INSTALLERS[name](home)
