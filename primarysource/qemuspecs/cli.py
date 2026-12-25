"""`primarysource qemuspecs fetch|index|list|versions|status|docs|outline|read|search|cite|skipped`.

`fetch [REFSPEC ...]` imports the default release, or each tag, branch or full commit named, with the `git` program
(`import` is the same command under its `pkgdocs` name). `list` is `docs`. `index` rebuilds the search index of every
imported edition from the stored documents, with no network.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from primarysource import gitrefs
from primarysource.errors import LibError
from primarysource.pkgdocs import index, serving, store
from primarysource.pkgdocs.runtime import Library
from primarysource.qemuspecs.catalogue import REPO, SPEC

_OWN = {  # run by `main`, not by `serving`
    "fetch": "import the default release, or each tag, branch or full commit named, with git",
    "index": "rebuild the search index of every imported edition, with no network",
}


def reindex(library: Library) -> list[str]:
    """Rebuild each installed edition's index from its stored documents; one line per edition."""
    lines: list[str] = []
    for tree in SPEC.trees:
        for edition in store.installed(library.base(tree.name)):
            docs = [edition.load(doc_id) for doc_id in edition.entries]
            sections = index.build(edition.index_path, docs)
            name = edition.label or edition.commit[:12]
            lines.append(f"{name} {edition.commit[:12]}: {len(docs)} documents, {sections} sections")
    if not lines:
        raise LibError("nothing is imported", "", "primarysource qemuspecs fetch")
    return lines


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if args and args[0] == "index":
        argparse.ArgumentParser(prog="primarysource qemuspecs index", description=_OWN["index"]).parse_args(args[1:])
        try:
            print("\n".join(reindex(Library(SPEC))))
        except LibError as exc:
            print(exc.as_text(), file=sys.stderr)
            return 1
        return 0
    if args and args[0] == "list":
        return serving.run(SPEC, ["docs", *args[1:]])
    if args and args[0] == "fetch":
        parser = argparse.ArgumentParser(prog="primarysource qemuspecs fetch")
        parser.add_argument(
            "refspec", nargs="*", help="a tag, a branch or a full commit; none means the default release"
        )
        parser.add_argument("--repo", help=f"the repository (only {REPO.name} is read)")
        parser.add_argument("--archive", help="read this downloaded archive instead of fetching (one refspec)")
        parser.add_argument("--allow-unpinned", action="store_true")
        found = parser.parse_args(args[1:])
        try:
            gitrefs.choose_repo(found.repo, (REPO,))
        except LibError as exc:
            print(exc.as_text(), file=sys.stderr)
            return 1
        extra = ["--allow-unpinned"] if found.allow_unpinned else []
        if found.archive:
            extra += ["--archive", found.archive, "--tree", "specs"]
        for refspec in found.refspec or [""]:
            code = serving.run(SPEC, ["import", *(["--commit", refspec] if refspec else []), *extra])
            if code:
                return code
        return 0
    return serving.run(SPEC, args, own=_OWN)
