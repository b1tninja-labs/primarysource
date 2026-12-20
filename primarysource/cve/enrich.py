"""The two optional sources, NVD and the GitHub Advisory Database, turned into `parse.Record`s. No SQL.

Both are read from files the user downloaded; nothing here fetches.

- NVD: a JSON 2.0 feed, the shape of the published `cve_api_json_2.0.schema`: `vulnerabilities[].cve`, scores under
  `metrics.cvssMetric*`, applicability under `configurations[].nodes[].cpeMatch[]`.
- GitHub: one OSV file per advisory (https://ossf.github.io/osv-schema/), keyed here by the CVE ids in `aliases`.

Each entry either source adds to `affected` carries `source`, so it is never read as the assigning CNA's data.
"""

from __future__ import annotations

import gzip
import io
import json
import re
import zipfile
import zlib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import CvelibError
from .parse import CVE_ID, METRIC_KEYS, Metric, Record

NVD_OWN_SOURCE = "nvd@nist.gov"
NVD_FORMAT = "NVD_CVE"
VERSION_LIST_LIMIT = 50  # an advisory with no ranges can enumerate thousands of versions
_CPE_FIELD = re.compile(r"(?<!\\):")
_CWE = re.compile(r"^CWE-\d+$")
_NVD_METRIC_KEYS = (
    ("cvssMetricV40", "4.0"),
    ("cvssMetricV31", "3.1"),
    ("cvssMetricV30", "3.0"),
    ("cvssMetricV2", "2.0"),
)


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def _mappings(value: object) -> list[Mapping[str, Any]]:
    return [item for item in _list(value) if isinstance(item, Mapping)]


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


# --- NVD -----------------------------------------------------------------------------------------------------


def read_nvd_feed(path: Path) -> tuple[str, list[Mapping[str, Any]]]:
    """`(timestamp, cve objects)` of one feed file, plain or gzipped or zipped."""
    hint = "Pass a CVE JSON 2.0 feed file from https://nvd.nist.gov/vuln/data-feeds, as downloaded."
    try:
        raw = path.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        elif raw[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                names = [name for name in archive.namelist() if name.endswith(".json")]
                if len(names) != 1:
                    raise CvelibError(f"{path.name} holds {len(names)} JSON files, not one feed", hint)
                raw = archive.read(names[0])
        data = json.loads(raw)
    except (OSError, EOFError, ValueError, zlib.error, zipfile.BadZipFile) as error:
        raise CvelibError(f"cannot read the NVD feed {path}: {error}", hint) from error
    return parse_nvd_document(data, path.name, hint)


def parse_nvd_document(data: object, name: str, hint: str) -> tuple[str, list[Mapping[str, Any]]]:
    """`(timestamp, cve objects)` of one NVD JSON 2.0 document: a feed file or one page of the CVE API."""
    feed = _mapping(data)
    if feed.get("format") != NVD_FORMAT or not isinstance(feed.get("vulnerabilities"), list):
        raise CvelibError(f"{name} is not an {NVD_FORMAT} JSON 2.0 document", hint)
    cves = [_mapping(item.get("cve")) for item in _mappings(feed["vulnerabilities"])]
    return _text(feed.get("timestamp")), [cve for cve in cves if cve]


def _nvd_metrics(block: Mapping[str, Any]) -> list[Metric]:
    found: list[Metric] = []
    for key, version in _NVD_METRIC_KEYS:
        for item in _mappings(block.get(key)):
            data = _mapping(item.get("cvssData"))
            vector = _text(data.get("vectorString"))
            if not vector:
                continue
            source = _text(item.get("source"))
            score = data.get("baseScore")
            found.append(
                Metric(
                    # NIST's own analysis is "NVD"; a score NVD only repeats keeps the name of who gave it.
                    "NVD" if source == NVD_OWN_SOURCE else f"NVD:{source or 'unknown'}",
                    version,
                    vector,
                    float(score) if isinstance(score, int | float) and not isinstance(score, bool) else None,
                    # CVSS 2 carries baseSeverity beside cvssData, the later versions inside it.
                    _text(data.get("baseSeverity")) or _text(item.get("baseSeverity")) or None,
                )
            )
    return found


def _cpe_parts(criteria: str) -> tuple[str, str, str]:
    """`(vendor, product, version)` of a CPE 2.3 name; `\\:` is a literal colon inside a field."""
    fields = [field.replace("\\", "") for field in _CPE_FIELD.split(criteria)]
    if len(fields) < 6 or fields[0] != "cpe":
        return "", criteria, "*"
    return fields[3], fields[4], fields[5]


def _cpe_range(match: Mapping[str, Any], version: str) -> dict[str, Any]:
    entry: dict[str, Any] = {"status": "affected"}
    if version not in ("*", "-", ""):
        entry["version"] = version
        return entry
    if match.get("versionStartIncluding"):
        entry["version"] = match["versionStartIncluding"]
    if match.get("versionStartExcluding"):
        entry["greaterThan"] = match["versionStartExcluding"]
    if match.get("versionEndExcluding"):
        entry["lessThan"] = match["versionEndExcluding"]
    if match.get("versionEndIncluding"):
        entry["lessThanOrEqual"] = match["versionEndIncluding"]
    if len(entry) == 1:
        entry["version"] = "*"
    return entry


def _nvd_affected(configurations: object) -> list[dict[str, Any]]:
    """The vulnerable CPE matches grouped by vendor and product. Matches that are only a platform (`vulnerable`
    false) and negated nodes are not listed; an entry from a configuration with an AND or a negation says it is
    conditional, because the flat list cannot express the combination."""
    grouped: dict[tuple[str, str, bool], list[dict[str, Any]]] = {}
    for config in _mappings(configurations):
        nodes = _mappings(config.get("nodes"))
        conditional = bool(config.get("negate")) or _text(config.get("operator")).upper() == "AND"
        for node in nodes:
            if node.get("negate"):
                continue
            both = conditional or _text(node.get("operator")).upper() == "AND"
            for match in _mappings(node.get("cpeMatch")):
                criteria = _text(match.get("criteria"))
                if match.get("vulnerable") is not True or not criteria:
                    continue
                vendor, product, version = _cpe_parts(criteria)
                ranges = grouped.setdefault((vendor, product, both), [])
                entry = _cpe_range(match, version)
                if entry not in ranges:
                    ranges.append(entry)
    return [
        {
            "source": "NVD",
            "vendor": vendor,
            "product": product,
            "versions": versions,
            **({"conditional": True} if conditional else {}),
        }
        for (vendor, product, conditional), versions in grouped.items()
    ]


def parse_nvd_cve(cve: Mapping[str, Any]) -> Record | None:
    identity = _text(cve.get("id")).upper()
    if not CVE_ID.match(identity):
        return None
    description = ""
    for item in _mappings(cve.get("descriptions")):
        value = _text(item.get("value"))
        if value and _text(item.get("lang")).lower().startswith("en"):
            description = value
            break
        description = description or value
    cwes: list[str] = []
    for weakness in _mappings(cve.get("weaknesses")):
        for item in _mappings(weakness.get("description")):
            value = _text(item.get("value"))
            if _CWE.match(value) and value not in cwes:
                cwes.append(value)  # NVD-CWE-noinfo and NVD-CWE-Other are not CWE ids
    references = [_text(item.get("url")) for item in _mappings(cve.get("references")) if _text(item.get("url"))]
    return Record(
        cve=identity,
        state="REJECTED" if _text(cve.get("vulnStatus")).lower() == "rejected" else "PUBLISHED",
        assigner=_text(cve.get("sourceIdentifier")),
        assigner_org="",
        published=_text(cve.get("published")),
        updated=_text(cve.get("lastModified")),
        title="",
        description=description,
        cwes=cwes,
        references=list(dict.fromkeys(references)),
        affected=_nvd_affected(cve.get("configurations")),
        metrics=_nvd_metrics(_mapping(cve.get("metrics"))),
    )


# --- GitHub Advisory Database (OSV) --------------------------------------------------------------------------


@dataclass
class Advisory:
    id: str
    cves: list[str]
    summary: str
    details: str
    published: str
    modified: str
    cwes: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    affected: list[dict[str, Any]] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)


def _osv_ranges(events: Sequence[Mapping[str, Any]], kind: str) -> list[dict[str, Any]]:
    """The intervals a range's events describe, read in the order given."""
    found: list[dict[str, Any]] = []
    start: str | None = None
    for event in events:
        if "introduced" in event:
            start = _text(event.get("introduced"))
            continue
        for key, bound in (("fixed", "lessThan"), ("last_affected", "lessThanOrEqual"), ("limit", "lessThan")):
            value = _text(event.get(key))
            if value and value != "*" and start is not None:
                found.append({"status": "affected", "version": start, bound: value})
                start = None
    if start is not None:
        found.append({"status": "affected", "version": start})
    if kind == "GIT":
        for entry in found:
            entry["versionType"] = "git"
    return found


def _osv_affected(advisory: str, items: object) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in _mappings(items):
        package = _mapping(item.get("package"))
        name = _text(package.get("name"))
        if not name:
            continue
        versions: list[dict[str, Any]] = []
        for block in _mappings(item.get("ranges")):
            versions += _osv_ranges(_mappings(block.get("events")), _text(block.get("type")))
        if not versions:
            listed = [value for value in _list(item.get("versions")) if isinstance(value, str)]
            versions = [{"status": "affected", "version": value} for value in listed[:VERSION_LIST_LIMIT]]
            if len(listed) > VERSION_LIST_LIMIT:
                versions.append({"status": f"and {len(listed) - VERSION_LIST_LIMIT} more listed versions"})
        result.append(
            {"source": advisory, "vendor": _text(package.get("ecosystem")), "product": name, "versions": versions}
        )
    return result


def _osv_metrics(advisory: str, document: Mapping[str, Any]) -> list[Metric]:
    """OSV gives a CVSS vector and no number, so the score is None; it is never computed here."""
    blocks = _mappings(document.get("severity"))
    for item in _mappings(document.get("affected")):
        blocks += _mappings(item.get("severity"))
    found: list[Metric] = []
    for block in blocks:
        kind, vector = _text(block.get("type")), _text(block.get("score"))
        if not kind.startswith("CVSS_") or not vector:
            continue
        prefix = re.match(r"CVSS:(\d\.\d)/", vector)
        version = prefix.group(1) if prefix else {"CVSS_V2": "2.0"}.get(kind, "")
        if version not in {known for _, known in METRIC_KEYS}:
            continue
        metric = Metric(f"GHSA:{advisory}", version, vector, None, None)
        if metric not in found:
            found.append(metric)
    return found


def parse_advisory(document: Mapping[str, Any]) -> Advisory | None:
    """One OSV file, or None for anything this collection has no use for: not a GHSA advisory, withdrawn, without a
    CVE alias, or without an affected package (what this source adds)."""
    identity = _text(document.get("id"))
    if not identity.startswith("GHSA-") or document.get("withdrawn"):
        return None
    cves = [alias.upper() for alias in _list(document.get("aliases")) if isinstance(alias, str)]
    cves = [alias for alias in cves if CVE_ID.match(alias)]
    affected = _osv_affected(identity, document.get("affected"))
    if not cves or not affected:
        return None
    cwes = _list(_mapping(document.get("database_specific")).get("cwe_ids"))
    return Advisory(
        id=identity,
        cves=cves,
        summary=_text(document.get("summary")),
        details=_text(document.get("details")),
        published=_text(document.get("published")),
        modified=_text(document.get("modified")),
        cwes=[cwe for cwe in cwes if isinstance(cwe, str) and _CWE.match(cwe)],
        references=[
            _text(item.get("url")) for item in _mappings(document.get("references")) if _text(item.get("url"))
        ],
        affected=affected,
        metrics=_osv_metrics(identity, document),
    )


def iter_advisory_files(tree: Path) -> Iterator[Mapping[str, Any]]:
    """Every OSV document under `tree`, whatever its directory layout. Unreadable files are skipped."""
    for path in sorted(tree.rglob("*.json")):
        try:
            data = json.loads(path.read_bytes())
        except (OSError, ValueError):
            continue
        if isinstance(data, Mapping) and data.get("schema_version") is not None:
            yield data


def merge_advisories(cve: str, advisories: Sequence[Advisory]) -> Record:
    """The one `github` record of a CVE: every advisory that names it, in id order."""
    ordered = sorted(advisories, key=lambda item: item.id)
    published = sorted(item.published for item in ordered if item.published)
    return Record(
        cve=cve,
        state="PUBLISHED",
        assigner="",
        assigner_org="",
        published=published[0] if published else "",
        updated=max(item.modified for item in ordered),
        title=next((item.summary for item in ordered if item.summary), ""),
        description="\n\n".join(dict.fromkeys(item.details for item in ordered if item.details)),
        cwes=list(dict.fromkeys(cwe for item in ordered for cwe in item.cwes)),
        references=list(dict.fromkeys(url for item in ordered for url in item.references)),
        affected=[entry for item in ordered for entry in item.affected],
        metrics=[metric for item in ordered for metric in item.metrics],
    )
