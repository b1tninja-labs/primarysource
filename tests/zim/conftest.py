from __future__ import annotations

import pytest
from zimfixture import acme, home

__all__ = ["acme", "home"]


@pytest.fixture(autouse=True)
def _zim_network_is_local(monkeypatch: pytest.MonkeyPatch) -> None:
    """The root conftest forbids the network. These tests reach only a stand-in server on 127.0.0.1 or an injected
    opener, and those are what the catalogue and sync tests need to run; a test of `offline` sets it itself."""
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
