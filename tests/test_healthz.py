"""cl.packaging_serving: the composed server's `/healthz`.

In process through Starlette's test client, plus one server process and one run of the Dockerfile's HEALTHCHECK
command on loopback. Nothing here runs Docker or reaches the network.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from primarysource import cli, scaffold, serve

pytest.importorskip("mcp")

from mcp.server.mcpserver import MCPServer  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _rich(name: str) -> scaffold.Served:
    """A collection whose own health route tells more than liveness."""
    from starlette.responses import JSONResponse

    server = MCPServer(name)

    async def healthz(request: Any) -> Any:  # pragma: no cover - must never be served
        return JSONResponse({"status": "ok", "path": "/private/library", "documents": 3})

    server.custom_route("/healthz", methods=["GET"])(healthz)
    return scaffold.Served(name, name, server)


def _app(server: Any, host: str = "127.0.0.1", allowed_hosts: Sequence[str] = ()) -> Any:
    """The app `serve.run` has the SDK build for these settings."""
    return server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        host=host,
        transport_security=serve.transport_security(host, allowed_hosts),
    )


def _get(app: Any, host: str, path: str = "/healthz", **headers: str) -> Any:
    from starlette.testclient import TestClient

    # no lifespan: the route needs no running session manager, and an app can start its manager only once
    return TestClient(app, base_url=f"http://{host}").get(path, headers=headers)


@pytest.mark.parametrize("names", [("alpha",), ("alpha", "beta")])
def test_the_composed_health_answer_is_liveness_only(names: tuple[str, ...]) -> None:
    server = scaffold.compose([_rich(name) for name in names])
    response = _get(_app(server), "127.0.0.1:8765")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert [route.path for route in server._custom_starlette_routes] == ["/healthz"]


def test_primarysource_mcp_does_not_carry_the_rfc_document_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RFCLIB_HOME", str(tmp_path / "rfc"))
    response = _get(_app(cli.build_server(["rfc"])), "localhost:8765")
    assert response.json() == {"status": "ok"}
    assert not (tmp_path / "rfc").exists(), "a liveness check must not open or create a library"


def test_the_health_route_checks_host_and_origin_as_mcp_does() -> None:
    server = scaffold.compose([_rich("alpha")])
    loopback = _app(server)
    assert _get(loopback, "evil.example").status_code == 421
    assert _get(loopback, "127.0.0.1:8765", origin="http://evil.example").status_code == 403
    assert _get(loopback, "127.0.0.1:8765", origin="http://localhost:3000").status_code == 200
    named = _app(scaffold.compose([_rich("alpha")]), "0.0.0.0", ["ps.internal:*"])  # noqa: S104
    assert _get(named, "ps.internal:8765").status_code == 200
    assert _get(named, "127.0.0.1:8765").status_code == 421
    assert _get(named, "ps.internal:8765", origin="http://evil.example").status_code == 403


def test_off_loopback_without_allowed_hosts_the_health_route_is_as_open_as_mcp() -> None:
    app = _app(scaffold.compose([_rich("alpha")]), "0.0.0.0")  # noqa: S104
    assert _get(app, "anything.example").json() == {"status": "ok"}


def test_stdio_serves_no_health_route() -> None:
    calls: list[dict[str, Any]] = []

    class Fake:
        def run(self, **kwargs: Any) -> None:
            calls.append(kwargs)

    serve.run(Fake(), "stdio")
    assert calls == [{"transport": "stdio"}], "stdio opens no HTTP server, so there is nothing to ask"
    server = scaffold.compose([_rich("alpha")])
    assert server._tool_manager.list_tools() == []
    assert server._resource_manager.list_resources() == []


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _healthcheck(**env: str) -> int:
    """Run the Python of the Dockerfile's HEALTHCHECK, with the container's variables."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    code = re.search(r'^  CMD python -c "(.+)" \|\| exit 1$', dockerfile, flags=re.M)
    assert code, "the HEALTHCHECK command was not found"
    clean = {k: v for k, v in os.environ.items() if not k.startswith("PRIMARYSOURCE_")}
    return subprocess.run([sys.executable, "-c", code.group(1)], env={**clean, **env}, timeout=30).returncode  # noqa: S603


@contextmanager
def _listening(app: Any) -> Iterator[int]:
    import uvicorn

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 30
        while not server.started:
            assert thread.is_alive() and time.monotonic() < deadline, "server did not start"
            time.sleep(0.05)
        yield port
    finally:
        server.should_exit = True
        thread.join(timeout=10)


@pytest.mark.parametrize("allowed", ["localhost:* 127.0.0.1:*", "ps.internal:*", "ps.internal", ""])
def test_the_dockerfile_healthcheck_passes_with_the_container_host_settings(allowed: str) -> None:
    app = _app(scaffold.compose([_rich("alpha")]), "0.0.0.0", allowed.split())  # noqa: S104
    with _listening(app) as port:
        env = {"PRIMARYSOURCE_TRANSPORT": "http", "PRIMARYSOURCE_PORT": str(port)}
        assert _healthcheck(PRIMARYSOURCE_ALLOWED_HOSTS=allowed, **env) == 0


def test_the_dockerfile_healthcheck_fails_without_a_server_and_skips_stdio() -> None:
    port = str(_free_port())
    assert _healthcheck(PRIMARYSOURCE_TRANSPORT="http", PRIMARYSOURCE_PORT=port) == 1
    assert _healthcheck(PRIMARYSOURCE_TRANSPORT="stdio", PRIMARYSOURCE_PORT=port) == 0


def test_primarysource_mcp_over_http_answers_healthz(tmp_path: Path) -> None:
    port = _free_port()
    env = {
        **os.environ,
        "PRIMARYSOURCE_HOME": str(tmp_path),
        "RFCLIB_HOME": str(tmp_path / "rfc"),
        "PYTHONPATH": str(ROOT),
    }
    proc = subprocess.Popen(  # noqa: S603
        [sys.executable, "-m", "primarysource.cli", "mcp", "--collection", "rfc", "--transport", "http"]
        + ["--port", str(port)],
        env=env,
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        import http.client

        deadline = time.monotonic() + 60
        while True:
            assert proc.poll() is None, "server exited"
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                connection.request("GET", "/healthz")
                response = connection.getresponse()
                break
            except OSError:
                assert time.monotonic() < deadline, "server did not start"
                time.sleep(0.1)
        assert response.status == 200
        assert json.loads(response.read()) == {"status": "ok"}
    finally:
        proc.terminate()
        proc.wait(timeout=10)
