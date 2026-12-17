"""The test-wide network guard in `tests/conftest.py`: other machines are refused, this machine is not."""

from __future__ import annotations

import socket
import urllib.error
import urllib.request

import pytest


def test_a_name_lookup_for_another_machine_is_refused() -> None:
    with pytest.raises(OSError, match="does not touch the network"):
        socket.getaddrinfo("example.invalid", 443)


def test_a_connect_to_another_address_is_refused() -> None:
    with socket.socket() as sock, pytest.raises(OSError, match="does not touch the network"):
        sock.connect(("192.0.2.1", 9))


def test_a_request_to_another_host_fails_as_an_unreachable_host() -> None:
    with pytest.raises(urllib.error.URLError):
        urllib.request.urlopen("https://example.invalid/", timeout=2)  # noqa: S310


def test_loopback_still_works_for_a_stand_in_server() -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.socket() as client:
            client.connect(("127.0.0.1", server.getsockname()[1]))
