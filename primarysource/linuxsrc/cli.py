"""`primarysource linuxsrc ...`: the collection's own commands.

fetch [PATH[@REFSPEC] ...] [--force]                     fetch the named files (default: the catalogue, at its tag)
index                                                    rebuild the search index of every imported edition
list [PREFIX] [--toml]                                   the catalogue and what is imported; --toml: digests to pin
versions                                                 the imported editions and the commits they resolved to
status                                                   what is pinned, what is imported, the network setting
read REF | outline PATH | search WORDS | cite REF        the same as the tools
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence

from primarysource.errors import LibError
from primarysource.linuxsrc.library import Library
from primarysource.linuxsrc.refs import parse_target


def _parser(name: str = "linuxsrc", description: str = "Linux kernel source files") -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"primarysource {name}", description=description)
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser(
        "fetch", help="fetch the named files with git (a blobless single-commit fetch, then their blobs)"
    )
    fetch.add_argument(
        "targets", nargs="*", help="[<repo>//]<path>[@<refspec>]; none means the catalogue at the default tag"
    )
    fetch.add_argument("--force", action="store_true", help="fetch again a file that is already imported")
    commands.add_parser("index", help="cut what is imported into sections again and rebuild the search index")
    listing = commands.add_parser("list", help="the catalogue and what is imported")
    listing.add_argument("prefix", nargs="?", default="")
    listing.add_argument("--limit", type=int, default=200)
    listing.add_argument("--start", type=int, default=0)
    listing.add_argument(
        "--toml", action="store_true", help="print the digests recorded so far as sources.toml lines"
    )
    commands.add_parser("versions", help="the imported editions")
    commands.add_parser("status", help="what is pinned and imported")
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    outline = commands.add_parser("outline", help="a file's sections")
    outline.add_argument("path")
    outline.add_argument("--start", type=int, default=0)
    outline.add_argument("--max-tokens", type=int, default=4000)
    search = commands.add_parser("search", help="find sections of imported files by words")
    search.add_argument("query")
    search.add_argument("--doc-prefix", default="")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--start", type=int, default=0)
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _write(text: str) -> None:
    """UTF-8 to stdout whatever the console's code page is: refs contain `§` and `¶`."""
    stream = getattr(sys.stdout, "buffer", None)
    if stream is not None:
        sys.stdout.flush()
        stream.write(text.encode("utf-8"))
        stream.flush()
    else:
        sys.stdout.write(text)


def main(
    argv: Sequence[str],
    library: Library | None = None,
    *,
    name: str = "linuxsrc",
    description: str = "Linux kernel source files",
    make: Callable[[], Library] = Library,
) -> int:
    """The commands of a source collection. `qemusrc` and `edk2src` pass their `name`, `description` and `make`."""
    args = _parser(name, description).parse_args(list(argv))
    lib = library or make()
    try:
        if args.command == "fetch":
            lines = []
            for done in lib.fetch([parse_target(t, name) for t in args.targets], force=args.force):
                lines.append(
                    f"{done.state}: {done.path}@{done.refspec} ({done.kind}) -> commit {done.commit}\n"
                    f"  {done.size} bytes, git blob {done.blob}, sha256 {done.sha256}, {done.sections} sections"
                    + (f", {done.pin}" if done.pin else "")
                    + "".join(f"\n  warning: {w}" for w in done.warnings)
                )
            _write("\n".join(lines) + "\n")
            return 0
        if args.command == "index":
            done_index = lib.reindex()
            _write(
                "".join(f"indexed {commit}: {count} sections\n" for commit, count in done_index)
                or "nothing imported\n"
            )
            return 0
        if args.command == "list":
            text = lib.toml_pins() if args.toml else lib.files(args.prefix, limit=args.limit, start=args.start)
        elif args.command == "versions":
            text = lib.versions()
        elif args.command == "status":
            text = lib.status()
        elif args.command == "read":
            text = lib.read(args.ref, max_tokens=args.max_tokens)
        elif args.command == "outline":
            text = lib.outline(args.path, start=args.start, max_tokens=args.max_tokens)
        elif args.command == "search":
            text = lib.search(args.query, limit=args.limit, start=args.start, doc_prefix=args.doc_prefix)
        else:
            text = lib.cite(args.ref)
        _write(text if text.endswith("\n") else text + "\n")
        return 0
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
