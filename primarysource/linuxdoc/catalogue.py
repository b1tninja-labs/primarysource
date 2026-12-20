"""The `linuxdoc` collection: the kernel's `Documentation/` tree (reStructuredText and plain text) and the headers
that define the layouts it describes, at one tag.

Source, placement and pin (see `docs/linuxdoc.md`):

- the tree is torvalds/linux at the tag `v6.6` (commit `ffc253263a1375a65fa6c9f62a893e9767fbebfa`, the series of the
  6.6.x kernels), fetched as the repository snapshot of git.kernel.org, the one source approved for it. The snapshot
  is the whole repository (about 225 MB compressed); it is read as a stream, never extracted to disk, and only the
  files `include` accepts are kept: `Documentation/**/*.rst` and `*.txt`, `arch/x86/include/uapi/asm/*.h` and
  `arch/x86/include/asm/e820/types.h`;
- the licence is GPL-2.0-only: `COPYING` says "GPL-2.0 WITH Linux-syscall-note" and
  `Documentation/process/license-rules.rst` gives the kernel as "GPL version 2 only". A file's own SPDX tag is
  recorded as its licence, else `GPL-2.0-only (COPYING, no file tag)`; the uapi headers carry the syscall note;
- a document's id is its path without `Documentation/` and without `.rst` (`arch/x86/boot`); a `.txt` document keeps
  its extension (`arch/x86/mtrr.txt`) so it cannot collide with an `.rst`; a header keeps its full path
  (`arch/x86/include/uapi/asm/bootparam.h`). A path character the ref grammar does not allow in an id (anything but
  `A-Za-z0-9 . _ / + -`, and a first character that is not a letter or digit) is written `%XX` per UTF-8 byte, and
  `%` itself `%25` (`escape_id`, reversed by `unescape_id`), so every selected path has an id and an id that needed
  no escape is the plain path. Each document records its path and the sha256 of its source bytes;
- placement is **layer**, as for `kconfig`.

Left out: devicetree bindings (`.yaml`), images, scripts, sample code and other non-text files.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import Builder, decode
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "ffc253263a1375a65fa6c9f62a893e9767fbebfa"

PIN = Pin(
    commit=COMMIT,
    label="v6.6",
    date="2023-10-30",
    files_sha256="7207d9a85bed1a6836f3326b1d185ffc77807c2bbe33f81df0c3e6b850cceab2",
    sources=(
        Source(
            f"https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/snapshot/linux-{COMMIT}.tar.gz",
            strip=1,
        ),
    ),
)

REPOSITORY = "https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git"
_TAG = re.compile(r"v\d+\.\d+(?:\.\d+)?(?:-rc\d+)?")


def tags() -> dict[str, str]:
    """`{tag: commit}` of the release tags (`v6.6`, `v6.6.87`, `v7.3-rc1`) git.kernel.org lists, an annotated tag
    taken at the commit it points to (the `^{}` line). It needs `aiogit` (the `[linuxdoc]` extra) and the network;
    nothing is fetched but the ref list."""
    import asyncio

    from primarysource import settings

    settings.settings("linuxdoc").require_network("the kernel.org tag list")
    try:
        from aiogit import ls_remote_or_raise  # type: ignore[import-untyped]
    except ImportError:
        raise LibError(
            "listing kernel tags needs the aiogit package",
            'install it with: pip install "primarysource[linuxdoc]"',
        ) from None
    try:
        refs = asyncio.run(ls_remote_or_raise(REPOSITORY))
    except Exception as exc:  # aiogit's errors derive from AiogitError, which carries a readable message
        raise LibError(
            f"could not list the tags of {REPOSITORY}: {exc}", "check the connection and try again"
        ) from exc
    plain = {r.removeprefix("refs/tags/"): o for r, o in refs.items() if r.startswith("refs/tags/")}
    found: dict[str, str] = {}
    for name, oid in plain.items():
        if name.endswith("^{}") or not _TAG.fullmatch(name):
            continue
        found[name] = plain.get(name + "^{}", oid)
    return found


def _version_key(label: str) -> tuple[int, ...]:
    """Sort key: the numbers, then 1 for a release or 0 and the number for a release candidate before it."""
    match = re.fullmatch(r"v(\d+)\.(\d+)(?:\.(\d+))?(?:-rc(\d+))?", label)
    assert match is not None  # noqa: S101 - `tags` keeps only labels of this shape
    major, minor, patch, candidate = match.groups()
    return (int(major), int(minor), int(patch or 0), 0 if candidate else 1, int(candidate or 0))


def list_versions() -> list[tuple[str, str]]:
    """The release tags git.kernel.org offers, newest first (a release candidate before its release)."""
    return sorted(tags().items(), key=lambda item: _version_key(item[0]), reverse=True)


def resolve_pin(label: str) -> Pin:
    """A pin for a tag not in the catalogue: its commit from the remote, no digest ahead of the first import."""
    if _TAG.fullmatch(label) is None:
        raise LibError(
            f"{label!r} is not a version of the Linux kernel documents (a tag such as v6.6 or v7.3-rc1)",
            "primarysource linuxdoc versions lists the tags",
        )
    commit = tags().get(label)
    if commit is None:
        raise LibError(
            f"{label!r} is not a version of the Linux kernel documents: git.kernel.org lists no such tag",
            "primarysource linuxdoc versions lists the tags",
        )
    return Pin(
        commit=commit,
        label=label,
        date="",
        files_sha256=None,
        sources=(Source(f"{REPOSITORY}/snapshot/linux-{commit}.tar.gz", strip=1),),
    )


LIMITS = fetch.Limits(
    compressed_bytes=300_000_000,
    tar_bytes=2_000_000_000,
    members=200_000,
    member_bytes=8_000_000,
    total_bytes=400_000_000,
)
"""The snapshot is the whole repository (225 MB compressed, over the default 150 MB), so the ceilings are raised for
this tree only; the kept files are about 60 MB."""

LICENCE = Licence(
    spdx="GPL-2.0-only",
    redistribute="layer",
    attribution="Linux kernel developers; GPL-2.0-only",
    evidence="COPYING and Documentation/process/license-rules.rst at torvalds/linux " + COMMIT[:12],
)

_DOC = re.compile(r"Documentation/.+\.(?:rst|txt)")
_HEADER = re.compile(r"arch/x86/include/uapi/asm/[a-z0-9_]+\.h|arch/x86/include/asm/e820/types\.h")
_PLAIN = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._/+-")
_ALNUM = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
ID_PATTERN = r"(?:[A-Za-z0-9]|%[0-9A-Fa-f]{2})(?:[A-Za-z0-9._/+-]|%[0-9A-Fa-f]{2})*"
"""The spelling of a document id in a ref: `DOC_PATTERN`'s characters plus `%XX` (before the optional `@commit`).
Without the escape, `Documentation/foo@bar.rst` gave the id `foo@bar`, which a ref reads as document `foo` at
edition `bar`."""
_ID = re.compile(ID_PATTERN)
_ESCAPE = re.compile(rb"%([0-9A-Fa-f]{2})")
_SPDX = re.compile(r"SPDX-License-Identifier:\s*([^\n]+)")
_TAIL = re.compile(r"\s*(\*/|-->)\s*$")


BAD_ID = "id not a valid document name"
"""Left only for a path that is not Unicode (a lone surrogate from a member name that was not UTF-8): every other path
has an escaped id."""
NOT_TEXT = "not UTF-8 text"


def include(path: str) -> bool:
    return _DOC.fullmatch(path) is not None or _HEADER.fullmatch(path) is not None


def doc_id(path: str) -> str:
    """`Documentation/arch/x86/boot.rst` -> `arch/x86/boot`; `.txt` and headers keep their extension."""
    if path.startswith("Documentation/"):
        rest = path[len("Documentation/") :]
        return rest[: -len(".rst")] if rest.endswith(".rst") else rest
    return path


def escape_id(ident: str) -> str:
    """`ident` with every byte the id grammar cannot hold as `%XX` (upper-case hex, UTF-8 bytes, `%` as `%25`), and
    a first character that is not a letter or digit escaped too. An id made only of allowed characters is returned
    unchanged, so escaping never moves a document that already had a servable id. Raises `UnicodeEncodeError` for
    text that is not Unicode (a lone surrogate)."""
    out: list[str] = []
    for position, char in enumerate(ident):
        if char in (_ALNUM if position == 0 else _PLAIN):
            out.append(char)
        else:
            out.extend(f"%{byte:02X}" for byte in char.encode("utf-8"))
    return "".join(out)


def unescape_id(ident: str) -> str:
    """The inverse of `escape_id`: `%XX` back to the byte, the bytes read as UTF-8."""
    return _ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), ident.encode("ascii")).decode("utf-8")


def _header(data: bytes, ident: str) -> Doc:
    """A header as one section of fenced blocks, split at blank lines (a comment, a struct, a group of defines)."""
    text = decode(data, f"header {ident!r}")
    builder = Builder()
    builder.set_preamble_title(ident)
    builder.heading(1, "Declarations", "declarations")
    for chunk in re.split(r"\n\s*\n", text.strip("\n")):
        if chunk.strip():
            builder.unit(f"```\n{chunk.strip(chr(10))}\n```")
    return builder.doc(ident, ident)


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    paths: dict[str, list[str]] = {}
    for path in sorted(files):
        data = files[path]
        try:
            ident = escape_id(doc_id(path))
        except UnicodeEncodeError:
            ident = ""
        if _ID.fullmatch(ident) is None:
            skipped[BAD_ID] += 1
            paths.setdefault(BAD_ID, []).append(path)
            continue
        try:
            doc = _header(data, ident) if path.endswith(".h") else read_rst(data, ident)
            tag = _SPDX.search(decode(data, path))
        except LibError:
            skipped[NOT_TEXT] += 1
            paths.setdefault(NOT_TEXT, []).append(path)
            continue
        licence = _TAIL.sub("", tag.group(1)).strip() if tag else "GPL-2.0-only (COPYING, no file tag)"
        digest = hashlib.sha256(data).hexdigest()
        docs.append(doc.with_meta(path=path, licence=licence, sha256=digest))
    return Build(tuple(docs), {}, skipped, paths)


SPEC = Spec(
    name="linuxdoc",
    title="Linux kernel Documentation/ (v6.6) and the x86 layout headers",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="linux",
            title="Documentation/ and the x86 uapi/e820 headers of torvalds/linux at v6.6",
            pins=(PIN,),
            include=include,
            build=build,
            limits=LIMITS,
        ),
    ),
    auto_import=True,
    doc_pattern=ID_PATTERN,
    resolve_pin=resolve_pin,
    list_versions=list_versions,
    instructions=(
        "The Linux kernel's own documentation at tag v6.6 (the series of the 6.6.x kernels): every .rst and .txt "
        "under Documentation/ (the x86 boot protocol arch/x86/boot, the zero page arch/x86/zero-page, virt/hyperv, "
        "admin-guide, driver-api, ...) and the headers that define a layout (arch/x86/include/uapi/asm/bootparam.h, "
        "e820/types.h), from the user's imported copy. Loop: linuxdoc_search('<words>') -> "
        "linuxdoc_outline('arch/x86/boot') -> linuxdoc_read('<ref>'). A document id is its path without "
        "Documentation/ and without .rst; a .txt or .h document keeps its extension; a character outside "
        "A-Za-z0-9._/+- is written %XX (a space is %20). A section is an id (2.1), an "
        "anchor, a heading or a unique part of one. Each document records its source path and sha256."
    ),
    example_refs=("linuxdoc:arch/x86/boot§The Real-Mode Kernel Header", "linuxdoc:virt/hyperv/vmbus"),
)
