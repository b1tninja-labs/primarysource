"""The `qemuspecs` collection: `docs/specs/` of the QEMU repository (reStructuredText) at a ref the reader names.

Source, placement and pin (read on 2026-12-19, see `docs/qemuspecs.md`):

- the repository is `qemu-project/qemu` (https://gitlab.com/qemu-project/qemu). gitlab.com's robots.txt disallows
  `/*/archive/`, `/*/raw`, `/*/*.git/*` and `/*/-/commits/` for every agent, so the project is not fetched from
  there. The official mirror `github.com/qemu/qemu` is read with `git` over HTTPS (its robots.txt disallows web
  paths such as `/*/archive/` and `/*/tree/`, not the git protocol), one commit with no blobs and then the blobs of
  `docs/specs/` only (`pkgdocs.gitfetch`), a few hundred kilobytes in two requests;
- a ref names a tag (`v9.2.0`), a branch (`master`) or a full commit; `gitrefs` is the grammar. A tag or a commit is
  imported the first time a ref names it, its manifest digest recorded then; a branch is resolved to a commit when
  it is imported and every result names that commit. The default is the pinned release `PIN`;
- the licence is read from the repository's own statements, recorded in `LICENCE.evidence` and in each edition's
  record (`evidence`: the sha256 and the text of `COPYING`, `LICENSE` and `docs/about/license.rst`);
- placement is **layer**, as for `gitdocs`.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Mapping

from primarysource import gitrefs
from primarysource.errors import LibError
from primarysource.linuxdoc.catalogue import ID_PATTERN, escape_id
from primarysource.pkgdocs import fetch, gitfetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

REPO = gitrefs.Repo(
    name="qemu-project/qemu",
    canonical="https://gitlab.com/qemu-project/qemu",
    mirrors=("https://github.com/qemu/qemu.git",),
    aliases=("qemu/qemu",),
)
SUBDIR = "docs/specs"
EXTRA = (
    "docs/system/devices/virtio/virtio-gpu.rst",
    "docs/interop/vhost-user-gpu.rst",
    "docs/system/devices/usb.rst",
    "docs/system/keys.rst.inc",
    "docs/interop/qcow2.rst",
)
"""Five pages outside `docs/specs/`, named one by one (the owner approved exactly these paths). A document's id is its
file name without `.rst`; `keys.rst.inc` is not an `.rst` file, so its id is the whole name."""
EVIDENCE = ("COPYING", "LICENSE", "docs/about/license.rst")
_TAG = re.compile(r"v\d+\.\d+\.\d+(?:-rc\d+)?")
SOURCES = tuple(Source(m, strip=0, subdir=SUBDIR) for m in REPO.mirrors)

COMMIT = "88504569ca0b866453260fbc01f7990bbbf40b47"
PIN = Pin(
    commit=COMMIT,
    label="v11.2.0",
    date="2026-12-16",
    files_sha256="7eff4f51873df173c8b7c01a286ad8e597f5f28b396e746d5153dfd6f63d2e29",
    sources=SOURCES,
    refspec="v11.2.0",
    ref_kind=gitrefs.TAG,
    repository=REPO.name,
)

LICENCE = Licence(
    spdx="GPL-2.0-or-later",
    redistribute="layer",
    attribution="QEMU developers",
    evidence=(
        "LICENSE of qemu-project/qemu at v11.2.0: the emulator as a whole is GPL version 2, and source files with no "
        "licensing information are GPL version 2 or (at your option) any later version; docs/about/license.rst says "
        "QEMU is released under GPL version 2 and defers to LICENSE; COPYING is the GPL-2.0 text"
    ),
)

_SPDX = re.compile(r"SPDX-License-Identifier:\s*([^\n]+)")
_HEADER = re.compile(r"licensed under the terms of the GNU GPL,\s+version 2 or later")
HEADER_LICENCE = "GPL-2.0-or-later (file header: GNU GPL, version 2 or later)"
_TAIL = re.compile(r"\s*(\*/|-->)\s*$")
UNTAGGED = "GPL-2.0-or-later (QEMU LICENSE: a file with no licensing information)"
NOT_TEXT = "not UTF-8 text"
BAD_ID = "id not a valid document name"
DUPLICATE_ID = "id already used by another file"
_ID = re.compile(ID_PATTERN)


def include(path: str) -> bool:
    return path.endswith(".rst")


def _version_key(label: str) -> tuple[int, ...]:
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-rc(\d+))?", label)
    assert match is not None  # noqa: S101 - only labels of this shape are listed
    major, minor, patch, candidate = match.groups()
    return (int(major), int(minor), int(patch), 0 if candidate else 1, int(candidate or 0))


def _refs() -> dict[str, str]:
    return gitfetch.ls_remote(REPO.mirrors[0], "qemuspecs")


def list_versions() -> list[tuple[str, str]]:
    """The release tags (a release candidate before its release), newest first, then the branches."""
    refs = _refs()
    tags = gitrefs.tags_matching(refs, _TAG)
    found = sorted(tags.items(), key=lambda item: _version_key(item[0]), reverse=True)
    return found + sorted(gitrefs.branches(refs).items())


def latest_release(refs: Mapping[str, str]) -> str:
    """The highest tag that is not a release candidate."""
    tags = [t for t in gitrefs.tags_matching(refs, _TAG) if "-rc" not in t]
    if not tags:
        raise LibError("the repository lists no release tag", "")
    return max(tags, key=_version_key)


def resolve_pin(label: str) -> Pin:
    """A pin for a ref not in the catalogue: its commit from the remote (or the commit itself), no digest ahead of the
    first import. A commit that is only a prefix cannot be asked of the remote."""
    text = label.strip()
    if re.fullmatch(r"[0-9a-f]{4,39}", text):
        raise LibError(
            f"{label!r} is not a version of the QEMU specs: a commit is named in full (40 digits) unless it is "
            "already imported",
            "primarysource qemuspecs versions lists the tags and branches",
        )
    if gitrefs.SHA.fullmatch(text):
        resolved = gitrefs.Resolved(text, gitrefs.COMMIT, text)
    else:
        try:
            resolved = gitrefs.resolve(text, _refs(), REPO.name)
        except LibError as exc:
            if "has no" in exc.message:
                raise LibError(f"{label!r} is not a version of the QEMU specs: {exc.message}", exc.hint) from exc
            raise
    return Pin(
        commit=resolved.commit,
        label=text if resolved.kind != gitrefs.COMMIT else resolved.commit[:12],
        date="",
        files_sha256=None,
        sources=SOURCES,
        refspec=text,
        ref_kind=resolved.kind,
        repository=REPO.name,
    )


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    paths: dict[str, list[str]] = {}
    taken: set[str] = set()

    def skip(path: str, why: str) -> None:
        skipped[why] += 1
        paths.setdefault(why, []).append(path if path in EXTRA else f"{SUBDIR}/{path}")

    for path in sorted(files):
        extra = path in EXTRA
        where = path if extra else f"{SUBDIR}/{path}"
        name = path.rsplit("/", 1)[-1]
        try:
            ident = escape_id(name.removesuffix(".rst") if extra else path[: -len(".rst")])
        except UnicodeEncodeError:
            ident = ""
        if _ID.fullmatch(ident) is None:
            skip(path, BAD_ID)
            continue
        if ident in taken:
            skip(path, DUPLICATE_ID)
            continue
        taken.add(ident)
        try:
            doc = read_rst(files[path], ident)
            text = decode(files[path], path)
            tag = _SPDX.search(text)
        except LibError:
            skip(path, NOT_TEXT)
            continue
        fallback = HEADER_LICENCE if _HEADER.search(text) else UNTAGGED
        licence = _TAIL.sub("", tag.group(1)).strip() if tag else fallback
        meta = {"path": where, "sha256": hashlib.sha256(files[path]).hexdigest()}
        meta["licence"] = licence
        docs.append(doc.with_meta(**meta))
    return Build(tuple(docs), {}, skipped, paths)


SPEC = Spec(
    name="qemuspecs",
    title="QEMU developer specifications (docs/specs)",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="specs",
            title="docs/specs/ of qemu-project/qemu (reStructuredText)",
            pins=(PIN,),
            include=include,
            build=build,
            limits=fetch.Limits(member_bytes=2_000_000, total_bytes=20_000_000, members=2_000),
        ),
    ),
    auto_import=True,
    doc_pattern=ID_PATTERN,
    resolve_pin=resolve_pin,
    list_versions=list_versions,
    fetch_pin=gitfetch.GitSubtree(SUBDIR, "qemuspecs", EVIDENCE, extra=EXTRA),
    instructions=(
        "QEMU's developer specifications (docs/specs/ of the QEMU repository, plus virtio-gpu, vhost-user-gpu, usb "
        "and keys.rst.inc: standard-vga, pci-ids, fw_cfg, the ACPI and PCI device notes, the index, ...) from the "
        "user's "
        "imported copy. Loop: qemuspecs_search('<words>') -> qemuspecs_outline('standard-vga') -> "
        "qemuspecs_read('<ref>'). A document id is its file name without .rst. Name the edition after @: a tag "
        "(standard-vga@v9.2.0, imported the first time a ref names it), a branch (@master, resolved to a commit when "
        "imported) or a full commit; with no @ the default release is read. Every result's status: line names "
        "the repository, the ref and the full commit, and cite repeats it, so a citation can be reproduced. A "
        "section is an id (2.1), an anchor, a heading or a unique part of one. These describe QEMU's devices, not a "
        "standard: the VIRTIO specification is in the virtio collection."
    ),
    example_refs=(
        "qemuspecs:standard-vga§Standard VGA",
        "qemuspecs:standard-vga@v9.2.0§Standard VGA",
        "qemuspecs:virtio-gpu@master",
    ),
)
