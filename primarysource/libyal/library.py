"""The `libyal` import and citation: `pkgdocs.Library` with a verified fetch and a licence per tree.

Two things differ from the shared `Library`:

- `import_edition` fetches through `fetcher.fetch_files` (or reads a downloaded repository tarball), which checks
  every file's size and git blob sha1 against `catalogue.py`; the manifest digest of the verified files is then
  what the shared importer pins, so the import is pinned without a second digest being kept. Nothing is requested
  until the owner runs `primarysource libyal import`.
- A citation carries the licence and the credit of the file the text came from (its own copyright line and its
  tree), not one collection-wide line.
"""

from __future__ import annotations

import io
import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.libyal import fetcher as fetching
from primarysource.libyal.catalogue import TREES, TreeInfo
from primarysource.pkgdocs import fetch, store
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.runtime import Library, Report, Spec

NO_WAIT = fetch.Throttle(interval=0, sleep=lambda _: None)
"""The shared importer's own throttle is not needed: the `Fetcher` already paced every request."""


MIN_COMMIT_DIGITS = 7


def _names(info: TreeInfo, token: str) -> bool:
    """Whether `token` is the tree's label exactly or at least seven hex digits of its commit: an empty or
    one-character prefix would match any pin."""
    wanted = token.lower()
    if token == info.label:
        return True
    return len(wanted) >= MIN_COMMIT_DIGITS and info.commit.startswith(wanted)


class LibyalLibrary(Library):
    """The installed `libyal` editions. `infos` is the catalogue (tests pass an invented one)."""

    def __init__(self, spec: Spec, home: Path | None = None, infos: Mapping[str, TreeInfo] | None = None) -> None:
        super().__init__(spec, home)
        self.infos = dict(TREES if infos is None else infos)

    def _first_use(self, token: str | None = None) -> None:
        """Nothing is fetched on first use here: each tree is verified against this catalogue's per-file digests by
        `import_edition`, which the owner runs on purpose, and a read makes no request."""

    # -- import ----------------------------------------------------------------------------------------------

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
        """Fetch (or read `archive`, a downloaded repository tarball of the pinned commit) each selected tree,
        verify it against the catalogue and install it. `opener`, `throttle` and `allow_unpinned` are accepted
        for the shared command line and unused: the catalogue pins every file."""
        chosen = [t for t in self.spec.trees if tree in (None, t.name)]
        names = ", ".join(t.name for t in self.spec.trees)
        if not chosen:
            raise LibError(f"no tree named {tree!r} in {self.spec.name} (trees: {names})", "")
        if archive is not None and len(chosen) != 1:
            raise LibError("--archive needs --tree, because each tree has its own archive", f"trees: {names}")
        reports: list[Report] = []
        client = fetcher
        for spec in chosen:
            info = self.infos[spec.name]
            if commit is not None and not _names(info, commit):
                raise LibError(
                    f"{commit!r} is not the pinned edition of {info.name} ({info.label}, {info.commit[:12]})", ""
                )
            if archive is not None:
                files = self._local(archive, info, limits)
            else:
                client = client or fetching.make_fetcher()
                files = fetching.fetch_files(info, client)
            reports.append(self._install(spec.name, info, files, limits))
        return reports

    @staticmethod
    def _local(path: str, info: TreeInfo, limits: fetch.Limits | None) -> dict[str, bytes]:
        try:
            with open(path, "rb") as stream:  # noqa: PTH123
                return fetching.from_archive(io.BufferedReader(stream), info, path, limits)
        except FileNotFoundError as exc:
            raise LibError(
                f"no file at {path}",
                "download the repository tarball first, or omit --archive to fetch the pinned one",
            ) from exc

    def _install(self, name: str, info: TreeInfo, files: dict[str, bytes], limits: fetch.Limits | None) -> Report:
        """Install verified files: the shared importer reads them from a packed tar under their manifest digest."""
        tree = next(t for t in self.spec.trees if t.name == name)
        source = fetch.Source(info.base_url(), strip=1)
        pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(files), sources=(source,))
        packed = fetch.pack(files, "tree")
        report = self._import_tree(
            replace(tree, pins=(pin,)), None, None, lambda _request: io.BytesIO(packed), NO_WAIT, limits, False
        )
        record_path = report.path / store.RECORD
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record["verified"] = "size and git blob sha1 of every file against the catalogue pin"
        record["pinned_files"] = len(info.files)
        record["licence"] = {
            "spdx": info.licence.spdx,
            "redistribute": self.spec.licence.redistribute,
            "evidence": info.licence.evidence,
            "credit": info.credit(),
            "notices": {f.path: f.notice for f in info.files},
        }
        record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        return report

    # -- citation and status ---------------------------------------------------------------------------------

    def _citation(self, edition: store.Edition, doc: Doc, sec: Sec, para: int | None) -> str:
        info = self.infos.get(str(edition.record.get("tree", "")))
        source = doc.meta.get("path", "")
        parts = [
            f'{doc.title}, "{sec.title}" §{sec.id}' + (f" ¶{para}" if para else ""),
            f"{self.spec.title} ({edition.record.get('tree', '')} {edition.label}, commit {edition.commit[:12]})",
        ]
        if source:
            parts.append(source)
        if info is not None:
            lic = info.licence
            parts.append(f"licence {lic.spdx}")
            lead = "attribution required: " if lic.credit_required else "credit: "
            parts.append(lead + (doc.meta.get("credit") or info.credit()))
        return self._ref(edition, doc, sec, para) + " -- " + "; ".join(parts)

    def status(self) -> str:
        lines = [super().status().rstrip("\n"), "licences and credits, by tree:"]
        for name, info in self.infos.items():
            lic = info.licence
            need = "attribution required" if lic.credit_required else "notice only"
            how = "as one archive" if info.route == "archive" else "file by file"
            lines.append(
                f"  {name}: {lic.spdx} ({need}); {len(info.files)} files, {info.total_bytes:,} bytes; fetched {how}"
            )
            lines.append(f"    evidence: {lic.evidence}")
            lines.append(f"    credit: {info.credit()}")
            lines.extend(f"    notice: {f.path}: {f.notice}" for f in info.files)
            if lic.note:
                lines.append(f"    note: {lic.note}")
        return "\n".join(lines) + "\n"
