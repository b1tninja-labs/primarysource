"""The `cdrom` library: a pkgdocs library whose one tree is a folder of the user's own files.

The base `Library.import_edition` fetches a pinned archive. Here the "archive" is made on the spot from the
folder of source files (`sources/` in the collection's home, or `$PRIMARYSOURCE_CDROM_SOURCES`), so the base
class's checks run unchanged: the selected files must hash to the pinned manifest digest, a file that is not the
pinned one is refused, and nothing is installed from a partial read.
"""

from __future__ import annotations

import io
import os
import tarfile
import tempfile
from pathlib import Path

from primarysource.cdrom.catalogue import SPEC
from primarysource.errors import LibError
from primarysource.home import collection_home
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library, Report, Spec, TreeSpec

SOURCES_ENV = "PRIMARYSOURCE_CDROM_SOURCES"


def sources_dir() -> Path:
    env = os.environ.get(SOURCES_ENV)
    return Path(env) if env else collection_home(SPEC.name) / "sources"


class CdromLibrary(Library):
    def __init__(self, home: Path | None = None, sources: Path | None = None, spec: Spec = SPEC) -> None:
        super().__init__(spec, home)
        self._sources = sources

    def _import_tree(
        self,
        tree: TreeSpec,
        commit: str | None,
        archive: str | None,
        opener: fetch.Opener | None,
        throttle: fetch.Throttle | None,
        limits: fetch.Limits | None,
        allow_unpinned: bool,
    ) -> Report:
        if archive is not None:
            return super()._import_tree(tree, commit, archive, opener, throttle, limits, allow_unpinned)
        folder = self._sources or sources_dir()
        if not folder.is_dir():
            raise LibError(
                f"no source folder at {folder}",
                "put the El Torito, P1281 and P1282 PDFs and their pdftotext -layout .txt there, "
                f"or set {SOURCES_ENV}",
            )
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "cdrom-sources.tar"
            with tarfile.open(bundle, "w") as tar:
                for path in sorted(folder.iterdir()):
                    if path.is_file() and tree.include(path.name):
                        data = path.read_bytes()
                        info = tarfile.TarInfo(path.name)
                        info.size = len(data)
                        tar.addfile(info, io.BytesIO(data))
            return super()._import_tree(tree, commit, str(bundle), opener, throttle, limits, allow_unpinned)
