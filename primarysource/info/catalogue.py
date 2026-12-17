"""The `info` collection: the GNU manuals, read as Texinfo source from each project's release tarball.

Six trees, one per release, each pinned by the sha256 of the tarball as published on ftp.gnu.org (`Pin.kind ==
"sha256"`) and by the manifest digest of the Texinfo files selected from it. Read on 2026-12-04; `docs/info.md`
has the URLs, versions and digests.

| tree | release | manuals |
|---|---|---|
| binutils | 2.47 | binutils (readelf, objdump, ...), ld, as, bfd, gprof, ctf-spec, sframe-spec, libiberty |
| gdb | 18.1 | gdb, annotate |
| glibc | 2.44 | libc |
| gcc | 16.2.0 | gcc, cpp, gccint, cppinternals, gccinstall, gfortran, gfc-internals, libgomp, libitm, libquadmath |
| make | 4.4.1 | make |
| coreutils | 9.12 | coreutils |

A release tarball carries some files a build would generate (`gdb-cfg.texi`, `gcc-vers.texi`, glibc's
`chapters.texi`). Those are rebuilt here from the same sources, by the rule in the project's own Makefile, and the
document's meta says so.

Licence: GNU Free Documentation License 1.3 or later, with invariant sections and cover texts that differ per manual
(each manual's own `@copying`). Reading and indexing it locally is permitted; redistribution has conditions, so the
placement is **volume**.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from primarysource.pkgdocs.fetch import Limits, Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.texinfo import read_texinfo
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

DOC_PATTERN = r"[A-Za-z0-9][A-Za-z0-9._+-]*"
_TEXI = r"(?!.*/(?:testsuite|tests?|contrib)/).*\.(?:texi|texinfo)"
_HOST = "https://ftp.gnu.org/gnu"


@dataclass(frozen=True, slots=True)
class Manual:
    """One manual of a tree: its id, its root file (a path inside the tarball without the top directory) and the
    `@set` variables its build defines outside the source."""

    id: str
    root: str
    values: Mapping[str, str] = field(default_factory=dict)


Extras = Callable[[Mapping[str, bytes], str], Mapping[str, bytes]]


def _no_extras(files: Mapping[str, bytes], version: str) -> Mapping[str, bytes]:
    return {}


def _gdb_extras(files: Mapping[str, bytes], version: str) -> Mapping[str, bytes]:
    config = files.get("gdb/doc/all-cfg.texi")
    return {"gdb/doc/gdb-cfg.texi": config} if config is not None else {}


def _gcc_extras(files: Mapping[str, bytes], version: str) -> Mapping[str, bytes]:
    text = (
        f"@set version-GCC {version}\n@set DEVELOPMENT\n@clear DEVELOPMENT\n"
        "@set VERSION_PACKAGE (GCC)\n@set BUGURL @uref{https://gcc.gnu.org/bugs/}\n"
    )
    return {
        "gcc/doc/gcc-vers.texi": text.encode(),
        "libquadmath/libquadmath-vers.texi": b"@set BUGURL @uref{https://gcc.gnu.org/bugs/}\n",
    }


def _c_example(data: bytes) -> bytes:
    """`manual/examples/X.c` as `X.c.texi`, by the sed pipeline of the `%.c.texi` rule in `manual/Makefile`: the
    leading comment dropped, braces escaped, `/*@...*/` kept as Texinfo, comments set in roman, tabs expanded."""
    lines = data.decode("utf-8", errors="replace").split("\n")
    for number, line in enumerate(lines):
        if line == "*/":
            lines = lines[number + 1 :]
            break
    else:
        lines = []
    out: list[str] = []
    for line in lines:
        line = re.sub(r"[{}]", lambda m: "@" + m.group(0), line)
        line = re.sub(r"/\*(@.*)\*/", r"\1", line)
        line = re.sub(r"/\*  *", "/* @r{", line)
        line = re.sub(r"  *\*/", "} */", line, count=1)
        line = re.sub(r"(@[a-z][a-z]*)@\{([^}]*)@\}", r"\1{\2}", line)
        out.append(line.expandtabs(8))
    return "\n".join(out).encode()


def _glibc_extras(files: Mapping[str, bytes], version: str) -> Mapping[str, bytes]:
    """`chapters.texi` is `@include` lines for the chapter, appendix and licence files in the order of the lists in
    `manual/Makefile`; the other generated files are a version and empty menus."""
    makefile = files.get("manual/Makefile", b"").decode("utf-8", errors="replace").replace("\\\n", " ")
    names: list[str] = []
    for key in ("chapters", "appendices", "licenses"):
        match = re.search(rf"^{key}\s*=\s*(.*)$", makefile, re.MULTILINE)
        if match:
            body = re.sub(
                r"\$\(addsuffix \.texi,\s*([^)]*)\)", lambda m: " ".join(f"{w}.texi" for w in m[1].split()), match[1]
            )
            names.extend(body.split())
    lines = "".join(f"@include {n}\n" for n in names if f"manual/{n}" in files)
    examples = {
        f"manual/examples/{path.rsplit('/', 1)[1][:-2]}.c.texi": _c_example(data)
        for path, data in files.items()
        if path.startswith("manual/examples/") and path.endswith(".c")
    }
    return {
        **examples,
        "manual/chapters.texi": lines.encode(),
        "manual/top-menu.texi": b"",
        "manual/dir-add.texi": b"",
        "manual/pkgvers.texi": b"@set REPORT_BUGS_TO @uref{https://www.gnu.org/software/libc/bugs.html}\n",
        "manual/version.texi": f"@set VERSION {version}\n".encode(),
    }


@dataclass(frozen=True, slots=True)
class TreeConfig:
    name: str
    title: str
    version: str
    date: str
    url: str
    sha256: str
    files_sha256: str
    include: str
    manuals: tuple[Manual, ...]
    extras: Extras = _no_extras
    big: bool = False


def _build(config: TreeConfig) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        merged = {**files, **config.extras(files, config.version)}
        docs: list[Doc] = []
        skipped: Counter[str] = Counter()
        for manual in config.manuals:
            if manual.root not in merged:
                skipped["manual whose root file is not in the release"] += 1
                continue
            doc = read_texinfo(merged, manual.root, manual.id, {"VERSION": config.version, **manual.values})
            generated = sorted(p for p in config.extras(files, config.version) if p != manual.root)
            note = f"rebuilt from the project's own rule: {', '.join(generated)}" if generated else ""
            docs.append(
                doc.with_meta(
                    path=manual.root,
                    release=f"{config.name}-{config.version}",
                    **({"generated": note} if note else {}),
                )
            )
        return Build(tuple(docs), {}, skipped)

    return build


_TREES: tuple[TreeConfig, ...] = (
    TreeConfig(
        "binutils",
        "GNU Binutils",
        "2.47",
        "2026-07-26",
        f"{_HOST}/binutils/binutils-2.47.tar.gz",
        "15f5abd0db9cf8ea116f516a9ce12bc1cefef491ef9e50942868093d8f92a6f3",
        "2cda15495beb6e7454c4236f3ee7493be33abdbe61cc4040da42e1944a62b4f7",
        r"(?:binutils|gas|ld|bfd|gprof|libctf|libsframe|libiberty|include)/" + _TEXI,
        (
            Manual("binutils", "binutils/doc/binutils.texi"),
            Manual("ld", "ld/ld.texi"),
            Manual("as", "gas/doc/as.texi"),
            Manual("bfd", "bfd/doc/bfd.texi"),
            Manual("bfdint", "bfd/doc/bfdint.texi"),
            Manual("gprof", "gprof/gprof.texi"),
            Manual("ctf-spec", "libctf/doc/ctf-spec.texi"),
            Manual("sframe-spec", "libsframe/doc/sframe-spec.texi"),
            Manual("libiberty", "libiberty/libiberty.texi"),
        ),
    ),
    TreeConfig(
        "gdb",
        "GNU Debugger",
        "18.1",
        "2026-09-25",
        f"{_HOST}/gdb/gdb-18.1.tar.gz",
        "fb83623deb238cab91ad17f8a906e2da26d0b4620fb1da43c20a274252e51082",
        "f2a6bc6a1589136c259a11166c3414c27a43d0f2e7a2385085899c505bfd1734",
        r"(?:gdb/doc|readline/readline/doc)/" + _TEXI,
        (Manual("gdb", "gdb/doc/gdb.texinfo"), Manual("annotate", "gdb/doc/annotate.texinfo")),
        _gdb_extras,
    ),
    TreeConfig(
        "glibc",
        "GNU C Library",
        "2.44",
        "2026-07-25",
        f"{_HOST}/glibc/glibc-2.44.tar.gz",
        "1217fc41ac7fb1f310c8c32b9c6c009cc769398d4b367b6aa57be0bb3ea8c1ef",
        "5f545c8e48c4164d014f6766d5df4fb5087210f011f4b93379e97dd0ccd2c034",
        r"manual/(?:[^/]+\.(?:texi|texinfo)|Makefile|examples/[^/]+\.c)",
        (Manual("libc", "manual/libc.texinfo"),),
        _glibc_extras,
    ),
    TreeConfig(
        "gcc",
        "GNU Compiler Collection",
        "16.2.0",
        "2026-08-07",
        f"{_HOST}/gcc/gcc-16.2.0/gcc-16.2.0.tar.gz",
        "071d00a097579e5ef7ce97fc4a9e58e73fd3503c0a013c765c970370a5a53b9b",
        "910639379ae9c337b44573dc56c3cfa78d35bbb3d75e1b4901823c13e78113ef",
        r"(?:gcc/doc|gcc/fortran|libgomp|libitm|libquadmath|libiberty|include)/" + _TEXI,
        (
            Manual("gcc", "gcc/doc/gcc.texi"),
            Manual("cpp", "gcc/doc/cpp.texi"),
            Manual("gccint", "gcc/doc/gccint.texi"),
            Manual("cppinternals", "gcc/doc/cppinternals.texi"),
            Manual("gccinstall", "gcc/doc/install.texi"),
            Manual("gfortran", "gcc/fortran/gfortran.texi"),
            Manual("gfc-internals", "gcc/fortran/gfc-internals.texi"),
            Manual("libgomp", "libgomp/libgomp.texi"),
            Manual("libitm", "libitm/libitm.texi"),
            Manual("libquadmath", "libquadmath/libquadmath.texi"),
        ),
        _gcc_extras,
        big=True,
    ),
    TreeConfig(
        "make",
        "GNU Make",
        "4.4.1",
        "2023-02-26",
        f"{_HOST}/make/make-4.4.1.tar.gz",
        "dd16fb1d67bfab79a72f5e8390735c49e3e8e70b4945a15ab1f81ddb78658fb3",
        "17bd042eced959927e084ef2cceeed160998b70cb9b8a78502c5f1f88b24e061",
        r"doc/" + _TEXI,
        (Manual("make", "doc/make.texi"),),
    ),
    TreeConfig(
        "coreutils",
        "GNU Coreutils",
        "9.12",
        "2026-09-14",
        f"{_HOST}/coreutils/coreutils-9.12.tar.gz",
        "14cbf5a4de0c7b7fa3b9fa7fada4c58b2defe33336aa8fd83d7622c5c4ebdc13",
        "840282ce0f3b81674712e5a346b03e5182d4caa21e5593d96483e6ddd32ceead",
        r"doc/" + _TEXI,
        (Manual("coreutils", "doc/coreutils.texi"),),
    ),
)

BIG = Limits(compressed_bytes=400_000_000, tar_bytes=3_000_000_000, members=400_000, total_bytes=400_000_000)


def _tree(config: TreeConfig) -> TreeSpec:
    pin = Pin(
        commit=config.sha256,
        label=config.version,
        date=config.date,
        files_sha256=config.files_sha256,
        sources=(Source(config.url, strip=1),),
        kind="sha256",
    )
    return TreeSpec(
        name=config.name,
        title=f"{config.title} {config.version}: {', '.join(m.id for m in config.manuals)}",
        pins=(pin,),
        include=matching(config.include),
        build=_build(config),
        limits=BIG if config.big else None,
    )


LICENCE = Licence(
    spdx="GFDL-1.3-or-later",
    redistribute="volume",
    attribution="Copyright Free Software Foundation, Inc.",
    evidence="the @copying block of each manual",
    credit="invariant sections and cover texts as in each manual's @copying",
)

SPEC = Spec(
    name="info",
    title="GNU manuals (Texinfo)",
    licence=LICENCE,
    trees=tuple(_tree(c) for c in _TREES),
    doc_pattern=DOC_PATTERN,
    instructions=(
        "The GNU manuals as Info nodes, read from Texinfo source in each project's release tarball: binutils "
        "(readelf, objdump, ld, as, bfd, gprof, CTF and SFrame formats), gdb, glibc (libc), gcc (gcc, cpp, gccint, "
        "gfortran, libgomp), make, coreutils. "
        "Loop: info_search('<words>') -> info_read('<ref>') -> info_cite('<ref>'). "
        "A document is a manual (`binutils`, `ld`, `libc`); a section is an Info node name (`readelf`, `Opening and "
        "Closing Files`), a heading, or an id (`3.2`; ids are ordinals, an appendix is the next number, not its "
        "letter). info_docs lists the manuals. A node's body drops menus and index entries; `@include`d files are "
        "inlined, and `@example` blocks come back verbatim in fences. If nothing is imported the error says how."
    ),
    example_refs=(
        "info:binutils§readelf",
        "info:ld§Options",
        "info:libc§Opening and Closing Files",
        "info:gdb§Set Breaks",
    ),
)
