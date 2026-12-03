"""`zim_docs_plan(purl)`: what documentation could be had for exactly this package version, by trust tier.

Read-only and OFFLINE by construction (docs/zim/on-demand-docs.md sections 2 and 4). A plan is built from three
things and nothing else:

- local state: installed ZIMs whose `purl:` tag names the package (`library.scan`), and installed package-docs
  editions (an injected `pkgdocs` callable; the default knows none);
- static rules per ecosystem that need no lookup (the Maven Central javadoc-jar address is computed, never fetched,
  and is labelled unverified);
- an injected `Resolver`, which supplies registry evidence (official hosted docs, a verified artefact). The tool
  surfaces pass NO resolver, so they never touch the network. A resolver that does lookups belongs behind
  `ZIMLORE_ALLOW_NETWORK=1`; none is built yet, and the plan says so.

Nothing here downloads, builds or runs a package's code. The commands in a plan name the planned
`primarysource zim docs build` step (`zl.docs_build_t0`, not built): they are what a human would run, never run
by this module. Docs for a different version are listed as T3 and refused.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from typing import Any

from . import library, purl

NETWORK_ENV = "ZIMLORE_ALLOW_NETWORK"
TIERS = ("T0", "T1", "T2", "T3")
_T2_TYPES = ("pypi", "npm", "cargo", "maven", "golang")  # ecosystems with a sandbox prototype (on-demand-docs.md)


@dataclass(frozen=True)
class Option:
    """One way to obtain documentation. `status` is `available` (can be offered now), `skipped` (needs something
    this machine lacks, see `reason`) or `refused` (policy)."""

    tier: str
    kind: str
    summary: str
    cost: str = ""
    needs: str = "network"
    executes_code: bool = False
    command: str = ""
    evidence: str = "static rule, not checked"
    status: str = "available"
    reason: str = ""


Resolver = Callable[[purl.Purl], Sequence[Option]]
PkgdocsLookup = Callable[[purl.Purl], Sequence[str]]
RuntimeCheck = Callable[[], bool]


def network_allowed(env: Mapping[str, str] | None = None) -> bool:
    return (os.environ if env is None else env).get(NETWORK_ENV) == "1"


def _container_runtime() -> bool:
    return shutil.which("docker") is not None or shutil.which("podman") is not None


def installed_zims(package: purl.Purl, scanned: library.Scan) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """(exact-version ZIMs, ZIMs of the same package at other versions), by the ZIMs' `purl:` tag."""
    exact: list[dict[str, str]] = []
    other: list[dict[str, str]] = []
    for book in scanned.books:
        tagged = book.package
        if tagged is None or tagged.key != package.key:
            continue
        row = {"name": book.name, "date": book.date, "version": tagged.version or ""}
        if package.version and tagged.version and library.same_version(package.version, tagged.version):
            exact.append(row)
        else:
            other.append(row)
    return exact, other


def _static_options(package: purl.Purl, runtime: bool) -> list[Option]:
    options: list[Option] = []
    version = package.version or ""
    command = f"primarysource zim docs build {package} --option %s"
    if package.type == "maven" and version:
        path = package.namespace.replace(".", "/")
        url = f"https://repo1.maven.org/maven2/{path}/{package.name}/{version}/{package.name}-{version}-javadoc.jar"
        options.append(
            Option(
                "T0",
                "maven javadoc jar",
                f"the -javadoc.jar for exactly this version: {url}",
                cost="one HTTPS download, typically a few MB, seconds",
                command=command % "T0",
                evidence="address computed from the coordinates; existence and stub-ness not checked offline",
            )
        )
    if package.type in _T2_TYPES and version:
        t2 = Option(
            "T2",
            "sandboxed build from source",
            "build the docs from the package's own source at this version in a network-less container",
            cost="a download plus a container build, about half a minute to minutes",
            needs="network for the fetch step and a container runtime for the build",
            executes_code=True,
            command=command % "T2",
            evidence="recipe coverage varies; whether this package ships docs source is unknown offline",
        )
        if not runtime:
            t2 = replace(
                t2,
                status="skipped",
                reason="T2 needs a container runtime (docker or podman) and none was found",
            )
        options.append(t2)
    return options


def plan(
    text: str,
    *,
    resolver: Resolver | None = None,
    scanned: library.Scan | None = None,
    pkgdocs: PkgdocsLookup | None = None,
    env: Mapping[str, str] | None = None,
    runtime: RuntimeCheck | None = None,
) -> dict[str, Any]:
    """The plan for one purl. Raises `ZimloreError` for text that is not a usable purl."""
    package = purl.parse(text)
    scanned = library.scan() if scanned is None else scanned
    exact, other = installed_zims(package, scanned)
    local_docs = list(pkgdocs(package)) if pkgdocs is not None else []
    notes: list[str] = []
    if package.version is None:
        notes.append(
            "the purl has no version: a plan is for one exact version, so no option is offered; "
            f"give {package.text}@<version>"
        )
    options: list[Option] = []
    if package.version is not None:
        options.extend(_static_options(package, (runtime or _container_runtime)()))
        if resolver is not None:
            options.extend(resolver(package))
        elif network_allowed(env):
            notes.append(f"{NETWORK_ENV}=1 is set but no registry resolver is built yet: T1 evidence is not gathered")
        else:
            notes.append(f"registry evidence (T1, verified T0) not consulted: offline; set {NETWORK_ENV}=1 to allow")
    if other:
        versions = ", ".join(sorted({row["version"] for row in other if row["version"]})) or "unknown"
        options.append(
            Option(
                "T3",
                "docs for a different version",
                f"installed ZIMs document this package at {versions}, not {package.version}",
                needs="nothing",
                evidence="installed ZIM purl tags",
                status="refused",
                reason="docs for another version are refused by default and would be labelled in every citation",
            )
        )
    options.sort(key=lambda o: (TIERS.index(o.tier) if o.tier in TIERS else len(TIERS), o.kind))
    return {
        "purl": str(package),
        "package": package.text,
        "version": package.version,
        "installed": exact,
        "installed_pkgdocs": local_docs,
        "other_versions_installed": other,
        "options": [asdict(o) for o in options],
        "offline": resolver is None,
        "network_allowed": network_allowed(env),
        "notes": notes,
    }


def coverage(payload: Mapping[str, Any]) -> tuple[str, str]:
    """(`installed` | `buildable` | `none`, why) for a plan payload."""
    if payload["installed"]:
        return "installed", f"ZIM {payload['installed'][0]['name']}"
    if payload["installed_pkgdocs"]:
        return "installed", f"package docs {payload['installed_pkgdocs'][0]}"
    usable = [o for o in payload["options"] if o["status"] == "available" and o["tier"] in ("T0", "T1", "T2")]
    if usable:
        best = usable[0]
        return "buildable", f"{best['tier']} {best['kind']}"
    reasons = [o["reason"] for o in payload["options"] if o["reason"]] or payload["notes"]
    return "none", "; ".join(reasons[:2]) or "no option for this version"
