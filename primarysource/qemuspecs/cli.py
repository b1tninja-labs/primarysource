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
from primarysource.pkgdocs import serving
from primarysource.qemuspecs.catalogue import REPO, SPEC

_OWN = {  # run by `main`, not by `serving`
    "fetch": "import the default release, or each tag, branch or full commit named, with git",
}


def main(argv: Sequence[str]) -> int:
    args = list(argv)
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
