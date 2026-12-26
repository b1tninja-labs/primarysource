"""The `openssh` import and citation: the `supplychain` library (verified install, per-tree citation) behind the
owner's terms variable.

`import_edition` refuses before any request unless `PRIMARYSOURCE_OPENSSH_ACCEPT_TERMS` says yes; a read makes no
request. Every tree is gated, so there is no partial import.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from primarysource import terms
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.openssh import fetcher as fetching
from primarysource.openssh.catalogue import TREES
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Report, Spec
from primarysource.supplychain.catalogue import TreeInfo
from primarysource.supplychain.library import SupplyLibrary, _names


class OpensshLibrary(SupplyLibrary):
    def __init__(self, spec: Spec, home: Path | None = None, infos: Mapping[str, TreeInfo] | None = None) -> None:
        super().__init__(spec, home, TREES if infos is None else infos)

    def import_edition(
        self,
        tree: str | None = None,
        commit: str | None = None,
        archive: str | None = None,
        *,
        opener: fetch.Opener | None = None,
        throttle: fetch.Throttle | None = None,
        limits: fetch.Limits | None = None,
        allow_unpinned: bool = False,
        fetcher: Fetcher | None = None,
    ) -> list[Report]:
        chosen = [t for t in self.spec.trees if tree in (None, t.name)]
        names = ", ".join(t.name for t in self.spec.trees)
        if not chosen:
            raise LibError(f"no tree named {tree!r} in {self.spec.name} (trees: {names})", "")
        if archive is not None:
            raise LibError("this collection has no archive route", "omit --archive; each file is fetched by itself")
        terms.require_accepted(self.spec.terms, self.base(chosen[0].name), f"importing {self.spec.name}")
        reports: list[Report] = []
        client = fetcher
        for spec in chosen:
            info = self.infos[spec.name]
            if commit is not None and not _names(info, commit):
                raise LibError(
                    f"{commit!r} is not the pinned edition of {info.name} ({info.label}, {info.commit[:12]})", ""
                )
            client = client or fetching.make_fetcher()
            files = fetching.fetch_files(info, client)
            reports.append(self._install(spec.name, info, files, limits))
        return reports

    def status(self) -> str:
        gate = "accepted" if terms.accepted(self.spec.terms) else "not accepted"
        return super().status() + f"terms: {self.spec.terms.variable} is {gate}; every tree is gated\n"
