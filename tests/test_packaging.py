"""cl.packaging_serving: the container and registry files agree with the package and with each other.

Nothing here runs Docker or touches a registry. It checks what can be checked from the repository: `server.json`
parses and names the package, version and entry point that `pyproject.toml` and `primarysource/__init__.py`
declare; the Dockerfile copies files that exist, runs an entrypoint that exists and installs extras that exist; the
entrypoint uses only flags `primarysource mcp` accepts; the image workflow triggers on tags only.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

from primarysource import __version__, cli

ROOT = Path(__file__).resolve().parents[1]
OWNER_REPO = "b1tninja-labs/primarysource"


def _server() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    return data


def _package(kind: str) -> dict[str, Any]:
    found = [p for p in _server()["packages"] if p["registryType"] == kind]
    assert len(found) == 1, f"server.json must carry exactly one {kind} package"
    package: dict[str, Any] = found[0]
    return package


def _pyproject() -> dict[str, Any]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _text(*parts: str) -> str:
    return (ROOT.joinpath(*parts)).read_text(encoding="utf-8")


def test_server_json_names_the_package_version_and_repository() -> None:
    server = _server()
    project = _pyproject()["project"]
    assert server["name"] == "io.github.b1tninja-labs/primarysource"
    assert len(server["description"]) <= 100
    assert server["version"] == __version__
    assert server["repository"] == {"url": f"https://github.com/{OWNER_REPO}", "source": "github"}
    pypi = _package("pypi")
    assert pypi["identifier"] == project["name"]
    assert pypi["version"] == __version__
    assert pypi["transport"] == {"type": "stdio"}


def test_server_json_pypi_entry_point_is_the_console_script_and_mcp_command() -> None:
    pypi = _package("pypi")
    assert "primarysource" in _pyproject()["project"]["scripts"]
    # uvx --from <spec> primarysource mcp --collection rfc: the spec names the extras that exist
    spec = next(a["value"] for a in pypi["runtimeArguments"] if a["name"] == "--from")
    match = re.fullmatch(r"primarysource\[([a-z0-9,-]+)\]", spec)
    assert match, spec
    extras = _pyproject()["project"]["optional-dependencies"]
    for extra in match.group(1).split(","):
        assert extra in extras, f"--from names the extra {extra!r}, which pyproject.toml does not declare"
    positional = [a["value"] for a in pypi["packageArguments"] if a["type"] == "positional"]
    assert positional == ["mcp"]
    parser_help = cli._parser().format_help()
    assert "mcp" in parser_help
    collections = [a["value"] for a in pypi["packageArguments"] if a.get("name") == "--collection"]
    assert collections == ["rfc"]
    assert "rfc" in extras


def test_server_json_oci_package_is_the_ghcr_image_for_this_version() -> None:
    oci = _package("oci")
    assert oci["identifier"] == f"ghcr.io/{OWNER_REPO}:{__version__}"
    assert oci["transport"]["type"] == "streamable-http"
    assert oci["transport"]["url"].endswith("/mcp")
    # the image's http transport is selected by the variable the entrypoint reads
    env = {e["name"]: e for e in oci["environmentVariables"]}
    assert env["PRIMARYSOURCE_TRANSPORT"]["value"] == "http"
    entrypoint = _text("docker", "entrypoint.sh")
    for name in env:
        assert name in entrypoint or name in _text("Dockerfile") or name == "PRIMARYSOURCE_NETWORK"
    # the published port and volume are the ones the Dockerfile declares
    dockerfile = _text("Dockerfile")
    volume = next(a["value"] for a in oci["runtimeArguments"] if a["name"] == "-v")
    assert volume.endswith(":/data") and "VOLUME /data" in dockerfile
    port = next(a["value"] for a in oci["runtimeArguments"] if a["name"] == "-p")
    assert port.startswith("127.0.0.1:") and f"EXPOSE {port.rsplit(':', 1)[1]}" in dockerfile


def test_the_image_label_matches_server_json_so_the_registry_can_verify_ownership() -> None:
    label = re.search(r'io\.modelcontextprotocol\.server\.name="([^"]+)"', _text("Dockerfile"))
    assert label and label.group(1) == _server()["name"]
    readme = _text("README.md")
    assert f"mcp-name: {_server()['name']}" in readme


def test_the_dockerfile_copies_files_that_exist_and_runs_an_entrypoint_that_exists() -> None:
    dockerfile = _text("Dockerfile")
    copied = re.findall(r"^COPY (?:--chmod=\d+ )?(?!--from)(.+) \./?\S*$", dockerfile, flags=re.M)
    assert copied, "no COPY from the build context found"
    for line in copied:
        for source in line.split():
            assert (ROOT / source).exists(), f"Dockerfile copies {source}, which is not in the repository"
    entrypoint_copy = re.search(r"COPY --chmod=755 (\S+) (\S+)", dockerfile)
    assert entrypoint_copy
    assert (ROOT / entrypoint_copy.group(1)).is_file()
    assert f'ENTRYPOINT ["{entrypoint_copy.group(2)}"]' in dockerfile
    script = (ROOT / entrypoint_copy.group(1)).read_bytes()
    assert script.startswith(b"#!/bin/sh\n") and b"\r" not in script, "the entrypoint must be LF: sh cannot run CRLF"
    assert "exec primarysource mcp" in script.decode()


def test_the_dockerfile_installs_extras_that_exist_and_bakes_in_no_corpus() -> None:
    dockerfile = _text("Dockerfile")
    extras = _pyproject()["project"]["optional-dependencies"]
    default = re.search(r"^ARG EXTRAS=(\S+)$", dockerfile, flags=re.M)
    assert default
    for extra in default.group(1).split(","):
        assert extra in extras
    assert "mcp" in default.group(1).split(",")
    # the library is a volume; nothing is fetched or copied in at build time
    assert re.search(r"^ENV PRIMARYSOURCE_HOME=/data", dockerfile, flags=re.M)
    assert "VOLUME /data" in dockerfile
    assert not re.search(r"^(?:RUN|COPY|ADD) .*(?:sync|fetch|\.pdf|\.zim)", dockerfile, flags=re.M)
    ignore = _text(".dockerignore").splitlines()
    for excluded in (".git", ".env", "tests", "*.pdf", "*.zim", "data"):
        assert excluded in ignore, f".dockerignore must exclude {excluded}"


def test_the_entrypoint_uses_only_flags_the_mcp_command_accepts() -> None:
    lines = _text("docker", "entrypoint.sh").splitlines()
    code = " ".join(line for line in lines if not line.lstrip().startswith("#"))
    flags = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]+)", code))
    assert flags == {"--collection", "--transport", "--host", "--port", "--allowed-host", "--read-only"}
    host = "0.0.0.0"  # noqa: S104 - the address the entrypoint binds inside the container
    args = cli._parser().parse_args(
        ["mcp", "--collection", "rfc", "--read-only", "--transport", "http", "--host", host, "--port", "8765"]
        + ["--allowed-host", "localhost:*"]
    )
    assert args.collection == ["rfc"] and args.read_only and args.transport == "http" and args.port == 8765


def test_the_image_workflow_triggers_on_tags_only_and_checks_the_version() -> None:
    workflow = _text(".github", "workflows", "image.yml")
    on_block = re.search(r"^on:\n((?:[ \t]+.*\n|\n)+)", workflow, flags=re.M)
    assert on_block
    trigger = on_block.group(1)
    assert "tags:" in trigger and "branches" not in trigger and "pull_request" not in trigger
    assert "workflow_dispatch" not in trigger
    assert "ghcr.io/${{ github.repository }}" in workflow
    assert "primarysource/__init__.py" in workflow and "server.json" in workflow
    assert "packages: write" in workflow
    # every step that pushes does so inside the tag-triggered workflow; there is no second, untagged trigger
    assert workflow.count("push: true") == 1
