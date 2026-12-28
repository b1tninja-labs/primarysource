"""Test-wide guard: no test may reach the network by accident.

A collection with nothing imported fetches its own data on first use unless the network setting says `offline`
(`primarysource/settings.py`). A test that expects the "not imported" answer would otherwise start a real download
the first time it ran on a machine with a connection. Rather than set the network mode for every test (which would
also refuse tests that hand a collection an injected opener or talk to a stand-in server of their own), this
fixture refuses the connection itself: a name lookup or a connect to anything but this machine raises `OSError`,
which the first-use fetch treats as a failed fetch and the callers' own errors as an unreachable host. Loopback
and Unix sockets are left alone, so the stand-in servers some tests start keep working.
"""

from __future__ import annotations

import ipaddress
import socket
from typing import Any

import pytest

_LOCAL_NAMES = {"localhost", "localhost.localdomain", "ip6-localhost"}


def _is_local(host: object) -> bool:
    if host is None or host == "":
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    text = str(host).strip("[]")
    if text.lower() in _LOCAL_NAMES:
        return True
    try:
        return ipaddress.ip_address(text.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _refuse(host: object) -> OSError:
    return OSError(
        f"the test suite does not touch the network (refused {host!r}); use an injected opener or a local server"
    )


@pytest.fixture(autouse=True)
def _no_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    """The checkout `.env` must not answer a test's terms gate or library location.

    `cli.main` calls `load_env()` at start, which merges the developer's `.env` into the real `os.environ` for the
    whole process. A test that exercises the gate would otherwise be answered by whatever the owner has accepted in
    their own file, and the value would leak into every later test in the session. Patching the CLI's reference to
    `load_env` (the established pattern; `cli` imports it directly) keeps the developer's file out of the suite.
    A test that wants the file loaded can re-patch or call `load_env` itself."""
    from primarysource import cli

    monkeypatch.setattr(cli, "load_env", lambda: ())


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    real_getaddrinfo = socket.getaddrinfo
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not _is_local(host):
            raise _refuse(host)
        return real_getaddrinfo(host, *args, **kwargs)

    def connect(self: socket.socket, address: Any) -> Any:
        if isinstance(address, tuple) and address and not _is_local(address[0]):
            raise _refuse(address[0])
        return real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> Any:
        if isinstance(address, tuple) and address and not _is_local(address[0]):
            raise _refuse(address[0])
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
