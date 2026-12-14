"""NVD and GitHub Advisories: invented records in the published formats, loaded from files and merged when read."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from primarysource.cve import cli, config, service, store, sync, views
from primarysource.cve.errors import CvelibError

from .conftest import KERNEL_ID, OLD_KERNEL_ID, REJECTED_ID, WEB_ID

NVD_ONLY = "CVE-2025-3001"
OSV_ONLY = "CVE-2025-3002"
GHSA = "GHSA-aaaa-bbbb-cccc"
GHSA_2 = "GHSA-dddd-eeee-ffff"


def vector(av: str) -> str:
    return f"CVSS:3.1/AV:{av}/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"


def nvd_cve(cve: str, *, modified: str = "2026-01-05T00:00:00.000", status: str = "Analyzed", text: str = "") -> Any:
    return {
        "id": cve,
        "sourceIdentifier": "cna@example.invalid",
        "vulnStatus": status,
        "published": "2026-01-01T00:00:00.000",
        "lastModified": modified,
        "descriptions": [
            {"lang": "es", "value": "Un fallo inventado."},
            {"lang": "en", "value": text or "NVD wording of an invented flaw in the zorptool."},
        ],
        "references": [{"url": f"https://example.invalid/nvd/{cve}"}],
        "weaknesses": [
            {"source": "nvd@nist.gov", "type": "Primary", "description": [{"lang": "en", "value": "NVD-CWE-noinfo"}]},
            {"source": "nvd@nist.gov", "type": "Primary", "description": [{"lang": "en", "value": "CWE-787"}]},
        ],
        "metrics": {
            "cvssMetricV31": [
                {
                    "source": "nvd@nist.gov",
                    "type": "Primary",
                    "cvssData": {
                        "version": "3.1",
                        "vectorString": vector("N"),
                        "baseScore": 8.8,
                        "baseSeverity": "H",
                    },
                },
                {
                    "source": "other@example.invalid",
                    "type": "Secondary",
                    "cvssData": {
                        "version": "3.1",
                        "vectorString": vector("P"),
                        "baseScore": 4.0,
                        "baseSeverity": "M",
                    },
                },
            ],
            "cvssMetricV2": [
                {
                    "source": "nvd@nist.gov",
                    "type": "Primary",
                    "baseSeverity": "MEDIUM",
                    "cvssData": {"version": "2.0", "vectorString": "AV:N/AC:L/Au:N/C:P/I:P/A:P", "baseScore": 5.0},
                }
            ],
        },
        "configurations": [
            {
                "nodes": [
                    {
                        "operator": "OR",
                        "negate": False,
                        "cpeMatch": [
                            {
                                "vulnerable": True,
                                "criteria": "cpe:2.3:a:acme:widget:*:*:*:*:*:*:*:*",
                                "versionStartIncluding": "1.0",
                                "versionEndExcluding": "2.0",
                                "matchCriteriaId": "00000000-0000-0000-0000-000000000001",
                            },
                            {
                                "vulnerable": True,
                                "criteria": "cpe:2.3:a:acme:widget\\:pro:3.1:*:*:*:*:*:*:*",
                                "matchCriteriaId": "00000000-0000-0000-0000-000000000002",
                            },
                        ],
                    }
                ]
            },
            {
                "operator": "AND",
                "nodes": [
                    {
                        "operator": "OR",
                        "cpeMatch": [
                            {"vulnerable": True, "criteria": "cpe:2.3:o:linux:linux_kernel:*:*:*:*:*:*:*:*"}
                        ],
                    },
                    {
                        "operator": "OR",
                        "cpeMatch": [{"vulnerable": False, "criteria": "cpe:2.3:h:acme:board:-:*:*:*:*:*:*:*"}],
                    },
                ],
            },
        ],
    }


def nvd_feed(path: Path, *cves: Any, stamp: str = "2026-01-06T00:00:00.000") -> Path:
    body = json.dumps(
        {
            "resultsPerPage": len(cves),
            "startIndex": 0,
            "totalResults": len(cves),
            "format": "NVD_CVE",
            "version": "2.0",
            "timestamp": stamp,
            "vulnerabilities": [{"cve": cve} for cve in cves],
        }
    ).encode()
    path.write_bytes(gzip.compress(body) if path.suffix == ".gz" else body)
    return path


def osv(ghsa: str, cves: list[str], **extra: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "schema_version": "1.4.0",
        "id": ghsa,
        "aliases": cves,
        "modified": "2026-01-07T00:00:00Z",
        "published": "2026-01-03T00:00:00Z",
        "summary": "Invented frobnicator advisory",
        "details": "GitHub wording about the invented frobnicator.",
        "severity": [{"type": "CVSS_V3", "score": vector("L")}],
        "database_specific": {"cwe_ids": ["CWE-20"]},
        "references": [{"type": "ADVISORY", "url": f"https://example.invalid/ghsa/{ghsa}"}],
        "affected": [
            {
                "package": {"ecosystem": "PyPI", "name": "frobnicator"},
                "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "1.4.2"}]}],
            },
            {
                "package": {"ecosystem": "npm", "name": "frob-js"},
                "ranges": [{"type": "SEMVER", "events": [{"introduced": "2.0.0"}, {"last_affected": "2.3.0"}]}],
            },
        ],
    }
    document.update(extra)
    return document


def advisory_tree(root: Path, *documents: dict[str, Any]) -> Path:
    for document in documents:
        folder = root / "advisories" / "github-reviewed" / "2026" / "01" / str(document["id"])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{document['id']}.json").write_text(json.dumps(document), encoding="utf-8")
    root.mkdir(parents=True, exist_ok=True)
    return root


def load(tmp_path: Path, *cves: Any, documents: tuple[dict[str, Any], ...] = ()) -> dict[str, str]:
    feeds = [nvd_feed(tmp_path / "nvdcve-2.0-test.json.gz", *cves)] if cves else []
    tree = advisory_tree(tmp_path / "ghsa", *documents) if documents else None
    sources = (["nvd"] if feeds else []) + (["github"] if tree else [])
    results = sync.sync(sources, nvd_feeds=feeds, github_advisories=tree)
    assert all(value.startswith("ok:") for value in results.values()), results
    return results


def test_a_plain_sync_has_no_optional_source_and_reports_no_gap_for_one(synced: Path) -> None:
    assert set(config.OPTIONAL_SOURCES).isdisjoint(config.SOURCES)
    assert "partial" not in service.read(WEB_ID)
    assert "nvd_records" not in service.info()["counts"]


def test_nvd_scores_are_labelled_and_come_after_the_cna_and_cisa_adp(synced: Path, tmp_path: Path) -> None:
    load(tmp_path, nvd_cve(WEB_ID), nvd_cve(KERNEL_ID))
    scores = service.read(f"{WEB_ID}§cvss")
    labels = {item["label"] for item in scores["items"]}
    assert {"CNA:acme", "ADP:CISA-ADP", "NVD", "NVD:other@example.invalid"} <= labels
    assert scores["preferred"]["label"] == "CNA:acme"
    assert any(item["version"] == "2.0" and item["severity"] == "MEDIUM" for item in scores["items"])
    assert service.read(f"{KERNEL_ID}§cvss")["preferred"]["label"] == "ADP:CISA-ADP"


def test_the_record_keeps_the_cve_lists_text_and_marks_every_nvd_entry(synced: Path, tmp_path: Path) -> None:
    load(tmp_path, nvd_cve(WEB_ID))
    answer = service.read(WEB_ID)
    assert answer["title"] == "Widget login bypass"
    assert answer["description"].startswith("Widget server authentication bypass")
    assert "NVD feed 2026-01-06" in answer["cite"]
    assert answer["cwe"] == ["CWE-787"], "the CNA gave none, and NVD-CWE-noinfo is not a CWE"
    assert answer["references_total"] == 31
    text = views.read(service.read(f"{WEB_ID}§affected"))
    assert "Acme Widget: affected 1.0 lessThan 2.0" in text
    assert "[NVD] acme widget: affected 1.0 lessThan 2.0" in text
    assert "[NVD] acme widget:pro: affected 3.1" in text
    assert "[NVD] linux linux_kernel: affected * (only in combination with other conditions" in text
    assert "board" not in text, "a platform that is not itself vulnerable is not listed"


def test_a_cve_only_nvd_has_is_read_searched_and_never_a_kernel_verdict(synced: Path, tmp_path: Path) -> None:
    load(tmp_path, nvd_cve(NVD_ONLY))
    answer = service.read(NVD_ONLY)
    assert answer["description"].startswith("NVD wording")
    assert answer["cvss"]["preferred"]["label"] == "NVD"
    assert [hit["ref"] for hit in service.search("zorptool")["hits"]] == [NVD_ONLY]
    verdict = service.kernel_check(NVD_ONLY, "6.6.1")
    assert (verdict["verdict"], verdict["reason"], verdict["confidence"]) == ("unknown", "no_registry_record", "none")


def test_an_nvd_cpe_range_does_not_answer_a_kernel_question(synced: Path, tmp_path: Path) -> None:
    before = service.kernel_check(OLD_KERNEL_ID, "6.6.1")
    load(tmp_path, nvd_cve(OLD_KERNEL_ID))
    assert service.kernel_check(OLD_KERNEL_ID, "6.6.1")["verdict"] == before["verdict"] == "unknown"


def test_an_optional_source_does_not_bring_back_a_rejected_cve(synced: Path, tmp_path: Path) -> None:
    load(tmp_path, nvd_cve(REJECTED_ID))
    assert service.read(REJECTED_ID)["state"] == "REJECTED"
    assert REJECTED_ID not in [hit["ref"] for hit in service.search("zorptool")["hits"]]


def test_an_older_feed_does_not_roll_a_newer_record_back(synced: Path, tmp_path: Path) -> None:
    load(tmp_path, nvd_cve(NVD_ONLY, modified="2026-02-01T00:00:00.000", text="The newer wording."))
    older = nvd_feed(tmp_path / "old.json", nvd_cve(NVD_ONLY, text="The older wording."), stamp="2025-01-01")
    results = sync.sync(["nvd"], nvd_feeds=[older])
    assert "1 records read, 0 written" in results["nvd"]
    assert service.read(NVD_ONLY)["description"] == "The newer wording."
    assert service.info()["sources"]["nvd"]["upstream_date"] == "2026-01-06T00:00:00.000"


def test_github_advisories_add_packages_and_an_unscored_vector(synced: Path, tmp_path: Path) -> None:
    load(tmp_path, documents=(osv(GHSA, [WEB_ID]),))
    text = views.read(service.read(f"{WEB_ID}§affected"))
    assert f"[{GHSA}] PyPI frobnicator: affected 0 lessThan 1.4.2" in text
    assert f"[{GHSA}] npm frob-js: affected 2.0.0 lessThanOrEqual 2.3.0" in text
    scores = service.read(f"{WEB_ID}§cvss")
    ours = next(item for item in scores["items"] if item["label"] == f"GHSA:{GHSA}")
    assert (ours["score"], ours["version"]) == (None, "3.1"), "no number is computed from a vector"
    assert scores["preferred"]["label"] == "CNA:acme"
    assert "no numeric score" in views.read(scores)
    cite = service.read(WEB_ID)["cite"]
    assert "GitHub Advisory Database, CC BY 4.0" in cite and GHSA in cite


def test_two_advisories_for_one_cve_merge_and_withdrawn_or_unusable_ones_add_nothing(
    synced: Path, tmp_path: Path
) -> None:
    documents = (
        osv(GHSA, [OSV_ONLY]),
        osv(GHSA_2, [OSV_ONLY]),
        osv("GHSA-gone-gone-gone", [WEB_ID], withdrawn="2026-01-08T00:00:00Z"),
        osv("GHSA-none-none-none", []),
        osv("GHSA-bare-bare-bare", [WEB_ID], affected=[]),
    )
    results = load(tmp_path, documents=documents)
    assert "2 of 5 advisories, 1 CVEs" in results["github"]
    ids = {entry["source"] for entry in service.read(f"{OSV_ONLY}§affected")["items"]}
    assert ids == {GHSA, GHSA_2}
    assert service.read(OSV_ONLY)["title"] == "Invented frobnicator advisory"
    assert "GHSA" not in service.read(WEB_ID)["cite"]


def test_the_advisory_tree_is_the_whole_source(synced: Path, tmp_path: Path) -> None:
    load(tmp_path, documents=(osv(GHSA, [OSV_ONLY]),))
    second = advisory_tree(tmp_path / "later", osv(GHSA, [OSV_ONLY], withdrawn="2026-02-01T00:00:00Z"))
    results = sync.sync(["github"], github_advisories=second)
    assert "1 removed" in results["github"]
    with pytest.raises(CvelibError):
        service.read(OSV_ONLY)
    assert service.search("frobnicator")["hits"] == []


def test_a_wrong_file_or_directory_fails_that_source_and_keeps_what_was_loaded(synced: Path, tmp_path: Path) -> None:
    load(tmp_path, nvd_cve(NVD_ONLY), documents=(osv(GHSA, [OSV_ONLY]),))
    wrong = tmp_path / "wrong.json"
    wrong.write_text('{"vulnerabilities": []}', encoding="utf-8")
    broken = tmp_path / "broken.json.gz"
    broken.write_bytes(b"\x1f\x8b\x08\x00 cut short")
    for feed in (wrong, broken, tmp_path / "absent.json"):
        assert sync.sync(["nvd"], nvd_feeds=[feed])["nvd"].startswith("FAILED")
    empty = advisory_tree(tmp_path / "empty")
    assert sync.sync(["github"], github_advisories=empty)["github"].startswith("FAILED")
    answer = service.read(NVD_ONLY)
    assert answer["description"].startswith("NVD wording")
    assert any(gap.startswith("nvd: failed") and "--source nvd" in gap for gap in answer["partial"])
    assert service.read(OSV_ONLY)["title"] == "Invented frobnicator advisory"


def test_a_file_option_alone_loads_only_that_source_with_no_network(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CVELIB_NETWORK", "offline")
    feed = nvd_feed(tmp_path / "feed.json", nvd_cve(NVD_ONLY))
    tree = advisory_tree(tmp_path / "ghsa", osv(GHSA, [OSV_ONLY]))
    assert cli.main(["sync", "--nvd-feed", str(feed), "--github-advisories", str(tree)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("nvd: ok") and "github: ok" in out and "kev" not in out
    conn = store.open_read()
    try:
        assert {row[0] for row in conn.execute("SELECT name FROM source")} == {"nvd", "github"}
    finally:
        conn.close()
    assert [hit["ref"] for hit in service.search("zorptool")["hits"]] == [NVD_ONLY]
