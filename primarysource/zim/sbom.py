"""Read a CycloneDX or SPDX JSON file and say, per component, whether documentation is available.

Standard library only, offline, and the file is treated as untrusted data: it is parsed, never executed, and
nothing in it is fetched. A component is `installed` (an installed ZIM or package-docs edition documents exactly
that version), `buildable` (`docsplan` has an available T0-T2 option) or `none`. Which formats: CycloneDX JSON
(`bomFormat: CycloneDX`, `components`, nested ones included) and SPDX 2.x JSON (`spdxVersion: SPDX-...`, `packages`
with a `purl` external reference). XML, tag-value and YAML forms are refused with the reason.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from . import docsplan, library, purl
from .errors import ZimloreError

MAX_BYTES = 32_000_000
MAX_COMPONENTS = 20_000


def _bad(path: Path, why: str) -> ZimloreError:
    return ZimloreError(
        f"{path.name} is not a usable SBOM: {why}",
        "give a CycloneDX JSON (bomFormat CycloneDX) or SPDX JSON (spdxVersion SPDX-2.x) file",
    )


def _cyclonedx(items: object) -> Iterator[dict[str, str]]:
    if not isinstance(items, list):
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        yield {
            "name": str(item.get("name") or ""),
            "version": str(item.get("version") or ""),
            "purl": str(item.get("purl") or ""),
        }
        yield from _cyclonedx(item.get("components"))


def _spdx(items: object) -> Iterator[dict[str, str]]:
    if not isinstance(items, list):
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        found = ""
        refs = item.get("externalRefs")
        for ref in refs if isinstance(refs, list) else []:
            if isinstance(ref, dict) and str(ref.get("referenceType", "")).lower() == "purl":
                found = str(ref.get("referenceLocator") or "")
                break
        yield {
            "name": str(item.get("name") or ""),
            "version": str(item.get("versionInfo") or ""),
            "purl": found,
        }


def components(path: Path) -> tuple[str, list[dict[str, str]]]:
    """(format label, components as {name, version, purl}) from an SBOM file."""
    try:
        size = path.stat().st_size
    except OSError as error:
        raise ZimloreError(f"cannot read {path}: {error.strerror}", "check the path") from error
    if size > MAX_BYTES:
        raise _bad(path, f"{size} bytes is over the {MAX_BYTES} byte limit")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise _bad(path, "it is not JSON (XML, YAML and SPDX tag-value are not read)") from error
    if not isinstance(document, dict):
        raise _bad(path, "the top level is not a JSON object")
    if document.get("bomFormat") == "CycloneDX":
        label = f"CycloneDX {document.get('specVersion', '?')}"
        found = list(_cyclonedx(document.get("components")))
    elif str(document.get("spdxVersion", "")).startswith("SPDX-"):
        label = str(document["spdxVersion"])
        found = list(_spdx(document.get("packages")))
    else:
        raise _bad(path, "neither bomFormat CycloneDX nor spdxVersion SPDX-... was found")
    return label, found


def _pinned(text: str, version: str) -> str:
    """A purl with no version takes the component's own `version` field, so an exact plan is possible."""
    try:
        parsed = purl.parse(text)
    except ZimloreError:
        return text
    if parsed.version is None and version:
        return str(purl.Purl(parsed.type, parsed.name, parsed.namespace, version, parsed.qualifiers, parsed.subpath))
    return text


def report(
    path: Path,
    *,
    resolver: docsplan.Resolver | None = None,
    scanned: library.Scan | None = None,
    pkgdocs: docsplan.PkgdocsLookup | None = None,
    env: Mapping[str, str] | None = None,
    runtime: docsplan.RuntimeCheck | None = None,
) -> dict[str, Any]:
    """Coverage for every component of the SBOM at `path`. Read-only; the keyword arguments are `docsplan.plan`'s."""
    label, found = components(path)
    scanned = library.scan() if scanned is None else scanned
    truncated = len(found) > MAX_COMPONENTS
    rows: list[dict[str, Any]] = []
    for item in found[:MAX_COMPONENTS]:
        row: dict[str, Any] = {"name": item["name"], "version": item["version"], "purl": item["purl"]}
        if not item["purl"]:
            row.update(docs="none", why="the component has no purl", cost="")
        else:
            try:
                plan = docsplan.plan(
                    _pinned(item["purl"], item["version"]),
                    resolver=resolver,
                    scanned=scanned,
                    pkgdocs=pkgdocs,
                    env=env,
                    runtime=runtime,
                )
            except ZimloreError as error:
                row.update(docs="none", why=error.message, cost="")
            else:
                docs, why = docsplan.coverage(plan)
                options = [o for o in plan["options"] if o["status"] == "available"]
                row.update(docs=docs, why=why, cost=options[0]["cost"] if docs == "buildable" and options else "")
        rows.append(row)
    counts = {key: sum(1 for r in rows if r["docs"] == key) for key in ("installed", "buildable", "none")}
    return {"file": path.name, "format": label, "components": rows, "counts": counts, "truncated": truncated}
