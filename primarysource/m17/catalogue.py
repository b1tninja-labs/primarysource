"""The `m17` collection: the M17 digital radio protocol specification, read from its LaTeX source.

Source, placement and pin (read from the repository on 2026-12-16, see `docs/m17.md`):

- the tree is the root of M17-Project/M17_spec at commit 02ea095dfb87 (the default-branch head on 2026-12-16,
  committed 2026-12-09). The repository has no tagged release, so the pin is a commit and its label a date.
  The text is one file, `M17_spec.tex`; the build reads it from the archive's own files, never from disk, as the
  single document `m17-spec`, numbered as the typeset specification is;
- the licence of the text is **GFDL-1.3-or-later**, from section 1 "Licenses" of `M17_spec.tex` itself: the
  document may be copied, distributed and modified under the GNU Free Documentation License 1.3 or any later
  version, with no Invariant Sections and no Front- or Back-Cover Texts. The same section licenses "software
  included in the specification" (the code samples) under GPL-2.0-or-later. The repository's `LICENSE` file is the
  GPL version 2 text and its `README.md` states no licence, so the survey's "GPL-2.0" is the licence of the code,
  not of the prose. Placement is **layer, with attribution**: every citation carries the credit and the licence
  line travels with the layer.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.latex import read_latex
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

COMMIT = "02ea095dfb87112cf12aa0a24d6f20b8b8430719"

PIN = Pin(
    commit=COMMIT,
    label="master-2026-12-09",
    date="2026-12-09",
    files_sha256="b0754cb70530deee9be65a25e600c24771d35470d75b110cefa1c0dd6482e562",
    sources=(
        Source(f"https://codeload.github.com/M17-Project/M17_spec/tar.gz/{COMMIT}", strip=1),
        Source(
            f"https://github.com/M17-Project/M17_spec/archive/{COMMIT}.tar.gz",
            strip=1,
            hosts=("codeload.github.com",),
        ),
    ),
)

LICENCE = Licence(
    spdx="GFDL-1.3-or-later",
    redistribute="layer",
    attribution=(
        "Copyright 2023-2026 M17 Project; text under the GNU Free Documentation License 1.3 or later, code samples "
        "under GPL-2.0-or-later"
    ),
    evidence='section 1 "Licenses" of M17_spec.tex in M17-Project/M17_spec ' + COMMIT[:12],
    credit="GFDL 1.3 or later, M17 Project",
)

TITLE = "M17 Protocol Specification"
ROOT = "M17_spec.tex"
DOC = "m17-spec"


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    skipped: Counter[str] = Counter()
    if ROOT not in files:
        raise LibError(f"{ROOT} is not in the archive", "the repository layout changed; report the collection")
    doc = read_latex(files, ROOT, DOC, f"{TITLE} ({pin.label})")
    # a dotted number (`m17:5.2`) finds its document by its first component, so each chapter number is an
    # alias; the bare `m17:5` therefore names the document and reads its first section: use `m17:m17-spec§5`
    aliases = {s.id.split(".")[0]: DOC for s in doc.sections if s.id != "0"}
    aliases["m17-" + pin.label] = DOC
    return Build((doc.with_meta(path=ROOT, licence="GFDL-1.3-or-later"),), aliases, skipped)


SPEC = Spec(
    name="m17",
    title="M17 Protocol Specification",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="m17",
            title="M17-Project/M17_spec (LaTeX)",
            pins=(PIN,),
            include=matching(r"[A-Za-z0-9._-]+\.tex"),
            build=build,
        ),
    ),
    instructions=(
        "The M17 digital radio protocol specification at a pinned commit, one document, 'm17-spec', numbered as "
        "the typeset text is. Loop: m17_search('<words>') -> m17_outline('m17-spec') -> m17_read('<ref>'). "
        "Dotted section numbers work as refs without a document: 'm17:5.2'; a chapter or appendix is "
        "'m17:m17-spec§5' or 'm17:m17-spec§D'. A section is an id, an anchor (the LaTeX "
        "label), a heading or a unique part of one. Text is reduced from LaTeX: \\ref numbers are resolved, "
        "markup is dropped, and the warning: line lists the commands that were dropped; equations and the "
        "layout of tables are not typeset. The edition is a commit, not a release: cite it with the commit. "
        "Every citation carries the GFDL credit."
    ),
    example_refs=("m17:5.2", "m17:m17-spec§5", "m17:m17-spec§Packet Mode"),
)
