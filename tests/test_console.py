from __future__ import annotations

import io
import sys
import types

import pytest

from primarysource import cli, console, registry


def _cp1252() -> tuple[io.BytesIO, io.TextIOWrapper]:
    raw = io.BytesIO()
    return raw, io.TextIOWrapper(raw, encoding="cp1252", errors="strict", newline="\n", write_through=True)


def test_main_writes_utf8_to_a_non_utf8_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    raw, stream = _cp1252()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(sys, "stderr", _cp1252()[1])
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    monkeypatch.setattr(registry, "available", lambda: ["demo"])
    monkeypatch.setattr(registry, "load", lambda name: types.SimpleNamespace(cli="x"))
    monkeypatch.setattr(registry, "attribute", lambda *_a: lambda argv: print("demo§1.2¶3 – ok") or 0)
    assert cli.main(["demo", "read"]) == 0
    assert raw.getvalue() == "demo§1.2¶3 – ok\n".encode()
    assert b"\xc2\xa7" in raw.getvalue()


def test_an_explicit_pythonioencoding_is_honoured(monkeypatch: pytest.MonkeyPatch) -> None:
    _raw, stream = _cp1252()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    console.utf8_console(["rfc", "read"])
    assert stream.encoding == "cp1252"


def test_streams_without_reconfigure_are_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    class Bare:
        def write(self, text: str) -> int:
            return len(text)

    monkeypatch.setattr(sys, "stdout", Bare())
    monkeypatch.setattr(sys, "stderr", Bare())
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    console.utf8_console(["rfc", "read"])


def test_the_mcp_stdio_path_is_not_reconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("mcp")
    seen: dict[str, str] = {}

    class FakeServer:
        def run(self, transport: str, **_kw: object) -> None:
            seen["encoding"] = sys.stdout.encoding

    raw, stream = _cp1252()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    monkeypatch.setattr(cli, "build_server", lambda names, bare=False, **_: FakeServer())
    assert cli.main(["mcp", "--collection", "rfc"]) == 0
    assert seen["encoding"] == "cp1252"
    assert raw.getvalue() == b""
    # and a collection's own `mcp` subcommand, as `python -m primarysource.itu mcp` reaches it
    console.utf8_console(["mcp"])
    assert stream.encoding == "cp1252"
