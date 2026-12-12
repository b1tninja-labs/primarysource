"""The `plan9` collection: Plan 9 from Bell Labs, 4th Edition (final release): manual pages and papers.

Source, placement and pin (read from the repository on 2026-12-04, see `docs/plan9.md`):

- the tree is `plan9foundation/plan9` at the commit below, the Plan 9 Foundation's re-release of the final Bell Labs
  4th Edition, fetched as a GitHub tarball (68 MB; the Foundation publishes no smaller archive). `sys/man/1`..`8`
  are the manual pages (roff `-man`), `sys/doc/*.ms` the papers and manuals (roff `-ms`);
- the licence is **MIT**, from `LICENSE` at the repository root ("Copyright 2021 Plan 9 Foundation"), with `NOTICE`
  recording that the code was written at Bell Labs and was released under the Lucent Public License 1.02 before.
  `README` says the fonts keep their own owners' terms; no font is read here. Placement is **layer**;
- 9front, the live fork, is not in this collection: its git server did not answer (2026-12-04) and it has no
  GitHub mirror that could be read. See `docs/plan9.md`.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec
from primarysource.plan9.roff import read_roff

COMMIT = "ed1a9c21e3297d7497a48053d33683375c75fbb4"

PIN = Pin(
    commit=COMMIT,
    label="4e-final-2025-10-28",
    date="2025-10-28",
    files_sha256="54ec46a78f523e8d8f375964ebf47cbdc9b1cbccbdf2904d3e7d7ba95892c5da",
    sources=(Source(f"https://codeload.github.com/plan9foundation/plan9/tar.gz/{COMMIT}", strip=1),),
)

LICENCE = Licence(
    spdx="MIT",
    redistribute="layer",
    attribution="Copyright 2021 Plan 9 Foundation; written at Bell Laboratories (Lucent Technologies)",
    evidence="LICENSE and NOTICE at plan9foundation/plan9 " + COMMIT[:12],
)

_MAN = re.compile(r"sys/man/(?P<section>[1-8])/(?P<name>[A-Za-z0-9][A-Za-z0-9._+-]*)")
_PAPER = re.compile(r"sys/doc/(?:[a-z0-9]+/)?(?P<name>[a-z0-9]+)\.ms")


def _include(path: str) -> bool:
    return _MAN.fullmatch(path) is not None or _PAPER.fullmatch(path) is not None


def _page(path: str, data: bytes, taken: set[str]) -> tuple[Doc, list[str]] | None:
    """One manual page as `<name>.<section>` (`intro.1`), and the other names its NAME line gives it."""
    match = _MAN.fullmatch(path)
    if match is None:
        return None
    section = match["section"]
    file_name = match["name"]
    doc = read_roff(data, "page", kind="man")
    th = doc.meta.get("th_name", "")
    if not th:
        return None
    name = th.casefold().replace("/", "-")
    doc_id = f"{name}.{section}"
    if doc_id in taken:
        doc_id = f"{file_name.casefold()}.{section}"
    names: list[str] = []
    title = f"{name}({section})"
    for sec in doc.sections:
        if sec.anchor == "name" and sec.units:
            heads, sep, description = sec.units[0].partition(" - ")
            names = [n.strip().casefold() for n in heads.split(",") if re.fullmatch(r"[\w.+-]+", n.strip())]
            if sep:
                title = f"{title} - {' '.join(description.split())}"
            break
    return (
        Doc(doc_id, title, doc.unit, doc.sections, {**doc.meta, "path": path}, doc.warnings),
        [f"{n}.{section}" for n in names],
    )


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    aliases: dict[str, str] = {}
    skipped: Counter[str] = Counter()
    taken: set[str] = set()
    wanted: list[tuple[str, list[str]]] = []
    for path in sorted(files):
        stem = _PAPER.fullmatch(path)
        if stem is not None:
            doc = read_roff(files[path], f"doc/{stem['name']}", kind="ms")
            title = doc.title if doc.title != doc.id else stem["name"]
            docs.append(Doc(doc.id, title, doc.unit, doc.sections, {"path": path}, doc.warnings))
            taken.add(doc.id)
            continue
        if not _MAN.fullmatch(path):
            continue
        page = _page(path, files[path], taken)
        if page is None:
            skipped["not a manual page (no .TH)"] += 1
            continue
        doc, names = page
        if not doc.sections:
            skipped["manual page with no text"] += 1
            continue
        taken.add(doc.id)
        docs.append(doc)
        wanted.append((doc.id, names))
    ids = {d.id for d in docs}
    for doc_id, names in wanted:
        for alias in names:
            if alias not in ids and alias not in aliases:
                aliases[alias] = doc_id
    for doc in docs:  # `1/intro` and `intro(1)` spellings of `intro.1`
        if doc.id.startswith("doc/"):
            continue
        base, _, section = doc.id.rpartition(".")
        aliases.setdefault(f"{section}/{base}", doc.id)
    if not docs:
        raise LibError("no manual page or paper was read", "the repository layout changed; report the collection")
    return Build(tuple(docs), aliases, skipped)


SPEC = Spec(
    name="plan9",
    title="Plan 9 from Bell Labs",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="fourth-edition",
            title="Plan 9 4th Edition, final release (manual sections 1-8, papers)",
            pins=(PIN,),
            include=_include,
            build=build,
        ),
    ),
    instructions=(
        "The Plan 9 from Bell Labs manual (sections 1-8: commands, libraries, devices, file protocols, file "
        "formats, games, databases, administration) and papers (sys/doc), 4th Edition final release, from the "
        "user's imported copy. Loop: plan9_search('<words>') or plan9_docs('attach') -> plan9_outline('<doc>') -> "
        "plan9_read('<ref>'). A page id is <name>.<section> (intro.1, attach.5, bind.2); a page that documents "
        "several names answers to each (auth.5 reads attach.5), and 1/intro spells intro.1. Papers are doc/<name> "
        "(doc/9, doc/net, doc/rc). The protocol 9P is intro.5 and the message pages of section 5; the C library for "
        "it is 9p.2. A section is an id (1, 2.1), an anchor (name, synopsis), a heading or a unique part of one. "
        "tbl tables are rows with ' | ' between cells; pic figures are replaced by a note. If nothing is imported "
        "the error says how."
    ),
    example_refs=("plan9:intro.1§NAME", "plan9:attach.5§DESCRIPTION¶2", "plan9:doc/9§1"),
)
