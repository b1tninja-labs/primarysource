"""`zim_docs_plan` and the SBOM coverage report: offline, read-only, invented inputs only.

Every test runs with the network made unreachable (the `offline` fixture), so a lookup that slipped in would fail
loudly. Registry evidence comes from fake resolvers; no ZIM is needed (a `Scan` of invented `Book`s stands in).
"""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

import pytest
from zimfixture import contract_server, tool_error, tool_text

from primarysource.zim import cli, docsplan, library, sbom, service
from primarysource.zim.errors import ZimloreError

GUAVA = "pkg:maven/com.example.acme/acme-core@2.1.0"
FLASKY = "pkg:pypi/widgetlib@3.1.0"


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    real = socket.getaddrinfo

    def refuse_name(host: Any, *args: Any, **kwargs: Any) -> Any:
        if host not in (None, "", "localhost", "127.0.0.1", "::1"):
            raise AssertionError(f"the network was touched: name lookup of {host!r}")
        return real(host, *args, **kwargs)

    def refuse_connect(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the network was touched: socket.create_connection")

    monkeypatch.setattr(socket, "getaddrinfo", refuse_name)
    monkeypatch.setattr(socket, "create_connection", refuse_connect)
    monkeypatch.delenv(docsplan.NETWORK_ENV, raising=False)
    monkeypatch.setenv(library.HOME_ENV, str(tmp_path / "empty-home"))


def book(name: str, purl_tag: str) -> library.Book:
    return library.Book(
        name=name,
        title=name,
        date="2026-10-01",
        language="eng",
        creator="",
        publisher="",
        description="",
        tags=(f"purl:{purl_tag}",),
        license="",
        source="",
        path=Path(f"{name}.zim"),
        uuid="u",
        articles=1,
        size=1,
        has_fulltext=False,
        has_titles=False,
    )


def scan_of(*books: library.Book) -> library.Scan:
    return library.Scan(books=list(books))


def with_runtime(present: bool) -> Any:
    return lambda: present


def plan(text: str, **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("scanned", scan_of())
    kwargs.setdefault("runtime", with_runtime(True))
    return docsplan.plan(text, **kwargs)


def tiers(payload: dict[str, Any]) -> list[str]:
    return [o["tier"] for o in payload["options"]]


def test_a_maven_purl_gets_a_computed_t0_and_a_t2_in_trust_order() -> None:
    payload = plan(GUAVA)
    assert tiers(payload) == ["T0", "T2"]
    t0, t2 = payload["options"]
    assert t0["executes_code"] is False and t2["executes_code"] is True
    assert "com/example/acme/acme-core/2.1.0/acme-core-2.1.0-javadoc.jar" in t0["summary"]
    assert "not checked offline" in t0["evidence"]
    assert t0["command"].endswith("--option T0") and GUAVA in t0["command"] and t0["cost"]
    assert payload["offline"] is True and payload["installed"] == []


def test_a_plan_without_a_version_offers_nothing_and_says_why() -> None:
    payload = plan("pkg:pypi/widgetlib")
    assert payload["options"] == [] and "no version" in payload["notes"][0]


def test_t2_is_skipped_with_a_reason_when_there_is_no_container_runtime() -> None:
    payload = plan(FLASKY, runtime=with_runtime(False))
    (t2,) = payload["options"]
    assert t2["tier"] == "T2" and t2["status"] == "skipped" and "container runtime" in t2["reason"]


def test_an_exact_version_zim_is_reported_installed_by_its_purl_tag() -> None:
    scanned = scan_of(book("pypi_widgetlib_3.1.0", "pkg:pypi/widgetlib@3.1.0"))
    payload = plan("pkg:pypi/WidgetLib@3.1.0", scanned=scanned)
    assert [row["name"] for row in payload["installed"]] == ["pypi_widgetlib_3.1.0"]
    assert payload["other_versions_installed"] == []
    assert sbom_class(payload) == "installed"


def sbom_class(payload: dict[str, Any]) -> str:
    return docsplan.coverage(payload)[0]


def test_another_version_is_listed_as_t3_and_refused_never_substituted() -> None:
    scanned = scan_of(book("pypi_widgetlib_2.0.0", "pkg:pypi/widgetlib@2.0.0"))
    payload = plan(FLASKY, scanned=scanned)
    assert payload["installed"] == [] and "T3" in tiers(payload)
    t3 = next(o for o in payload["options"] if o["tier"] == "T3")
    assert t3["status"] == "refused" and "2.0.0" in t3["summary"] and t3["command"] == ""
    assert tiers(payload)[-1] == "T3", "T3 sorts after the tiers that could be built"


def test_an_installed_pkgdocs_edition_counts_as_installed() -> None:
    payload = plan(FLASKY, pkgdocs=lambda p: [f"widgetlib-docs@{p.version}"])
    assert payload["installed_pkgdocs"] == ["widgetlib-docs@3.1.0"]
    assert docsplan.coverage(payload) == ("installed", "package docs widgetlib-docs@3.1.0")


def test_an_injected_resolver_adds_t1_and_is_the_only_source_of_registry_evidence() -> None:
    seen: list[str] = []

    def resolver(package: Any) -> list[docsplan.Option]:
        seen.append(str(package))
        return [
            docsplan.Option(
                "T1",
                "official hosted docs",
                "https://docs.example.org/widgetlib/3.1.0/",
                cost="a polite crawl, about 5 MB",
                evidence="fake registry record",
                command="primarysource zim docs build X --option T1",
            )
        ]

    payload = plan(FLASKY, resolver=resolver)
    assert seen == [FLASKY] and tiers(payload) == ["T1", "T2"] and payload["offline"] is False


def test_a_missing_resolver_is_reported_not_silently_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "offline" in plan(FLASKY)["notes"][0]
    allowed = plan(FLASKY, env={docsplan.NETWORK_ENV: "1"})
    assert allowed["network_allowed"] is True and "no registry resolver is built" in allowed["notes"][0]


def test_garbage_and_unsupported_purls_are_errors_that_say_what_to_write() -> None:
    for text in ("flask", "pkg:", "pkg:deb/debian/curl@7", "pkg:pypi/"):
        with pytest.raises(ZimloreError) as caught:
            plan(text)
        assert "purl" in caught.value.message


def test_the_mcp_tool_is_read_only_text_and_uses_no_network(home: Path) -> None:
    server = contract_server()
    tool = next(t for t in server._tool_manager.list_tools() if t.name == "zim_docs_plan")
    assert tool.annotations is not None and tool.annotations.read_only_hint and not tool.annotations.open_world_hint
    text = tool_text(server, "zim_docs_plan", purl=GUAVA)
    assert text.startswith(GUAVA) and "T0  maven javadoc jar" in text and "runs package code: yes" in text
    assert "warning: " in text and "offline" in text
    error = tool_error(server, "zim_docs_plan", purl="not-a-purl")
    assert "not a usable purl" in error["error"] and "pkg:" in error["hint"]


def test_the_cli_prints_the_same_plan_and_json(
    home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(docsplan, "_container_runtime", lambda: True)
    assert cli.main(["plan", GUAVA]) == 0
    assert "T0  maven javadoc jar" in capsys.readouterr().out
    assert cli.main(["plan", GUAVA, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["package"] == "pkg:maven/com.example.acme/acme-core"


# --- the SBOM front end ---------------------------------------------------------------------------------------


def write(tmp_path: Path, document: Any, name: str = "bom.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


CYCLONEDX = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "metadata": {"component": {"name": "the-app", "version": "1"}},
    "components": [
        {"name": "widgetlib", "version": "3.1.0", "purl": "pkg:pypi/widgetlib@3.1.0"},
        {
            "name": "acme-core",
            "version": "2.1.0",
            "purl": GUAVA,
            "components": [{"name": "nested", "version": "1.0", "purl": "pkg:npm/%40acme/nested@1.0"}],
        },
        {"name": "unpinned", "version": "9.9.9", "purl": "pkg:pypi/unpinned"},
        {"name": "no-purl", "version": "1"},
        {"name": "odd", "version": "1", "purl": "pkg:deb/debian/odd@1"},
    ],
}


def report(path: Path, scanned: library.Scan, runtime: bool = True) -> dict[str, Any]:
    return sbom.report(path, scanned=scanned, runtime=with_runtime(runtime))


def test_a_cyclonedx_file_is_read_with_nested_components_and_classified(tmp_path: Path) -> None:
    installed = scan_of(book("pypi_widgetlib_3.1.0", "pkg:pypi/widgetlib@3.1.0"))
    result = report(write(tmp_path, CYCLONEDX), installed)
    by_name = {row["name"]: row for row in result["components"]}
    assert result["format"] == "CycloneDX 1.5" and len(by_name) == 6
    assert by_name["widgetlib"]["docs"] == "installed"
    assert by_name["acme-core"]["docs"] == "buildable" and by_name["acme-core"]["cost"]
    assert by_name["nested"]["docs"] == "buildable"
    assert by_name["unpinned"]["docs"] == "buildable", "the component's own version pins the plan"
    assert by_name["no-purl"]["docs"] == "none" and "no purl" in by_name["no-purl"]["why"]
    assert by_name["odd"]["docs"] == "none" and "not supported" in by_name["odd"]["why"]
    assert result["counts"] == {"installed": 1, "buildable": 3, "none": 2}


def test_without_a_container_runtime_a_pypi_component_has_no_way_to_get_docs(tmp_path: Path) -> None:
    result = report(write(tmp_path, CYCLONEDX), scan_of(), runtime=False)
    by_name = {row["name"]: row for row in result["components"]}
    assert by_name["widgetlib"]["docs"] == "none" and "container runtime" in by_name["widgetlib"]["why"]
    assert by_name["acme-core"]["docs"] == "buildable", "the Maven T0 needs only HTTPS"


def test_an_spdx_file_is_read_by_its_purl_external_reference(tmp_path: Path) -> None:
    document = {
        "spdxVersion": "SPDX-2.3",
        "packages": [
            {
                "name": "widgetlib",
                "versionInfo": "3.1.0",
                "externalRefs": [
                    {"referenceCategory": "SECURITY", "referenceType": "cpe23Type", "referenceLocator": "cpe:x"},
                    {"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl", "referenceLocator": FLASKY},
                ],
            },
            {"name": "bare", "versionInfo": "1", "externalRefs": "garbage"},
        ],
    }
    result = report(write(tmp_path, document), scan_of())
    assert result["format"] == "SPDX-2.3"
    assert [(r["name"], r["docs"]) for r in result["components"]] == [("widgetlib", "buildable"), ("bare", "none")]


@pytest.mark.parametrize(
    "content",
    ["<bom/>", "[1, 2]", '{"hello": "world"}', "SPDXVersion: SPDX-2.3\n", "\xff\xfe"],
)
def test_a_file_that_is_not_a_supported_sbom_is_an_error_with_the_formats(tmp_path: Path, content: str) -> None:
    path = tmp_path / "x.json"
    path.write_bytes(content.encode("latin-1"))
    with pytest.raises(ZimloreError) as caught:
        sbom.components(path)
    assert "not a usable SBOM" in caught.value.message and "CycloneDX" in caught.value.cli_hint


def test_a_missing_file_and_a_hostile_one_do_not_crash_or_run_anything(tmp_path: Path) -> None:
    with pytest.raises(ZimloreError):
        sbom.components(tmp_path / "absent.json")
    hostile = {
        "bomFormat": "CycloneDX",
        "components": [
            "text",
            None,
            {"name": ["x"], "purl": {"a": 1}, "version": 3},
            {"name": "evil", "version": "1", "purl": "pkg:pypi/evil@1?download_url=https://attacker.invalid/x"},
        ],
    }
    result = report(write(tmp_path, hostile), scan_of())
    assert len(result["components"]) == 2
    assert next(r for r in result["components"] if r["name"] == "evil")["docs"] == "buildable"


def test_the_cli_prints_the_coverage_table_and_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write(tmp_path, CYCLONEDX)
    assert cli.main(["sbom", str(path)]) == 0
    out = capsys.readouterr().out
    assert "widgetlib 3.1.0  pkg:pypi/widgetlib@3.1.0  docs: " in out and "(6 components:" in out
    assert cli.main(["sbom", str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["counts"]["none"] >= 2
    assert service.sbom_docs(str(path))["file"] == "bom.json"
