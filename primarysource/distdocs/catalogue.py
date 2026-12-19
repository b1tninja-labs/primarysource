"""The `distdocs` collection: the documents of two distributions' package managers, apk and pacman.

Source, placement and pins (read 2026-12-05, see `docs/distdocs.md`):

- tree `apk`: `doc/*.scd` of apk-tools at the commit of the tag `v3.0.8` (apk-v2(5) and apk-v3(5) package and index
  formats, apk-repositories(5), apk-keys(5), apk-package(5), the command pages), a GitHub tarball read with
  `subdir="doc"`;
- tree `pacman`: `doc/*.asciidoc` of pacman at the commit of the tag `v7.1.0` (pacman.conf(5), repo-add(8),
  pacman-key(8), PKGBUILD(5), makepkg.conf(5), alpm-hooks(5), BUILDINFO(5), vercmp(8)), a GitLab archive of
  archlinux.org's repository;
- licences: apk-tools is GPL-2.0-only (its `LICENSE` and the SPDX line in its sources); pacman is
  GPL-2.0-or-later (its `meson.build` and the file headers). The build records the licence of the tree on each
  document;
- placement is **layer** (GPL asks that the licence and the source stay available; the pin names the source).

Ids are the page name and section as in rpmdocs: `apk-v3.5`, `pacman.conf.5` (a bare `pacman.conf` or
`apk-repositories` also resolves). The scdoc reader reads apk; the AsciiDoc reader reads pacman.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.asciidoc import read_asciidoc
from primarysource.pkgdocs.readers.scdoc import read_scdoc
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

APK_COMMIT = "44dcdfc255c26a4e19a4a27f66a54169cce5ca72"
PACMAN_COMMIT = "5683f8477a0afcc6b331766175a83445b2dcfe89"

APK_PIN = Pin(
    commit=APK_COMMIT,
    label="v3.0.8",
    date="2026-08-31",
    files_sha256="da92c51f11a940883950da2d5ca132fbca02d5c71204c166d4b754c8dca6255d",
    sources=(
        Source(f"https://codeload.github.com/alpinelinux/apk-tools/tar.gz/{APK_COMMIT}", strip=1, subdir="doc"),
    ),
)

PACMAN_PIN = Pin(
    commit=PACMAN_COMMIT,
    label="v7.1.0",
    date="2025-11-01",
    files_sha256="16958bc09ad02a520e0a5010d89a746dacb8400c7d25895bd467ad5ff9222466",
    sources=(
        Source(
            f"https://gitlab.archlinux.org/pacman/pacman/-/archive/{PACMAN_COMMIT}/pacman-{PACMAN_COMMIT}.tar.gz",
            strip=1,
            subdir="doc",
        ),
    ),
)

LICENCE = Licence(
    spdx="GPL-2.0-only AND GPL-2.0-or-later",
    redistribute="layer",
    attribution="apk-tools and pacman contributors; GPL-2.0",
    evidence="LICENSE and the SPDX line GPL-2.0-only in src/apk.c of apk-tools "
    + APK_COMMIT[:12]
    + "; COPYING, meson.build (license: GPLv2+) and the file headers of pacman "
    + PACMAN_COMMIT[:12],
)

_MAN = re.compile(r"([A-Za-z0-9_.+-]+)\.(\d)\.(?:scd|asciidoc)")


def _page_title(doc: Doc, name: str, section: str) -> Doc:
    description = ""
    for sec in doc.sections:
        if sec.anchor == "name" and sec.units:
            _, sep, description = sec.units[0].partition(" - ")
            description = " ".join(description.split()) if sep else ""
            break
    title = f"{name}({section})" + (f" - {description}" if description else "")
    return Doc(doc.id, title, doc.unit, doc.sections, doc.meta, doc.warnings)


def _build(reader: str, licence: str, base: str) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        docs: list[Doc] = []
        aliases: dict[str, str] = {}
        skipped: Counter[str] = Counter()
        for path in sorted(files):
            page = _MAN.fullmatch(path)
            if page is None:
                skipped["not a manual page source"] += 1
                continue
            name, section = page.group(1), page.group(2)
            doc_id = f"{name}.{section}"
            try:
                doc = read_scdoc(files[path], doc_id) if reader == "scdoc" else read_asciidoc(files[path], doc_id)
            except LibError:
                skipped["not UTF-8 text"] += 1
                continue
            aliases.setdefault(name, doc_id)
            docs.append(_page_title(doc, name, section).with_meta(path=f"{base}/{path}", licence=licence))
        return Build(tuple(docs), aliases, skipped)

    return build


SPEC = Spec(
    name="distdocs",
    title="Alpine apk and Arch pacman documentation",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="apk",
            title="doc/ of apk-tools (scdoc)",
            pins=(APK_PIN,),
            include=matching(r"[A-Za-z0-9_.+-]+\.\d\.scd"),
            build=_build("scdoc", "GPL-2.0-only (COPYING, no file tag)", "doc"),
        ),
        TreeSpec(
            name="pacman",
            title="doc/ of pacman (AsciiDoc)",
            pins=(PACMAN_PIN,),
            include=matching(r"[A-Za-z0-9_.+-]+\.\d\.asciidoc"),
            build=_build("asciidoc", "GPL-2.0-or-later (COPYING, no file tag)", "doc"),
        ),
    ),
    instructions=(
        "Alpine's apk-tools pages (apk-v2.5 and apk-v3.5 package and index formats, apk-repositories.5, apk-keys.5, "
        "apk-package.5, the apk commands) and Arch's pacman pages (pacman.conf.5 with SigLevel, repo-add.8, "
        "pacman-key.8, PKGBUILD.5, makepkg.conf.5, alpm-hooks.5, BUILDINFO.5) from the user's imported copy at "
        "pinned releases. Loop: distdocs_search('<words>') -> distdocs_outline('pacman.conf.5') -> "
        "distdocs_read('<ref>'). A page id is name.section ('pacman.conf.5', or just 'pacman.conf'). A section is "
        "an id, an anchor, a heading or a unique part of one."
    ),
    example_refs=(
        "distdocs:pacman.conf.5§PACKAGE AND DATABASE SIGNATURE CHECKING",
        "distdocs:apk-v3.5§DESCRIPTION",
        "distdocs:apk-repositories.5§DESCRIPTION",
    ),
)
