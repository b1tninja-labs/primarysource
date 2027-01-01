"""The `sigmf` collection: the Signal Metadata Format specification sources.

Pin: sigmf/SigMF tag v1.2.6, commit 418d9170c287 (2025-12-21). The published HTML is generated from
`additional_content.md` (LaTeX headings) and the JSON schemas. Placement is volume: CC-BY-SA-4.0.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "418d9170c287ebd378122d65426b38b62a43ecf5"
PIN = Pin(
    commit=COMMIT,
    label="v1.2.6",
    date="2025-12-21",
    files_sha256="305e963d679c76ae70b6036fc5a91674f3bad390e00c5bebe243b1c2adb6ecd6",
    sources=(
        Source(f"https://codeload.github.com/sigmf/SigMF/tar.gz/{COMMIT}", strip=1),
        Source(
            f"https://github.com/sigmf/SigMF/archive/{COMMIT}.tar.gz",
            strip=1,
            hosts=("codeload.github.com",),
        ),
    ),
)
LICENCE = Licence(
    spdx="CC-BY-SA-4.0",
    redistribute="volume",
    attribution="SigMF contributors; CC-BY-SA-4.0",
    evidence="LICENSE.md of sigmf/SigMF " + COMMIT[:12],
    credit="SigMF, CC-BY-SA-4.0",
)
_KEEP = re.compile(
    r"(README\.md|CHANGELOG\.md|additional_content\.md|sigmf-schema\.json|"
    r"collection-schema\.json|extensions/[A-Za-z0-9_.-]+\.(?:md|json))"
)
_LATEX = re.compile(r"^\\(section|subsection|subsubsection|paragraph)\{([^}]*)\}\s*$", re.M)
_LEVEL = {"section": "#", "subsection": "##", "subsubsection": "###", "paragraph": "####"}


def include(path: str) -> bool:
    return _KEEP.fullmatch(path) is not None


def _md_from_latexish(text: str) -> str:
    return _LATEX.sub(lambda m: f"{_LEVEL[m.group(1)]} {m.group(2)}", text)


def _json_doc(data: bytes, doc_id: str) -> Doc:
    text = data.decode("utf-8")
    return Doc(doc_id, doc_id, Unit.BLOCK, (Sec("0", doc_id, 1, doc_id, (f"```\n{text}\n```",)),))


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        doc_id = path[: -len(Path(path).suffix)].replace("/", "-")
        try:
            if path.endswith(".json"):
                doc = _json_doc(files[path], doc_id)
            elif path == "additional_content.md":
                text = _md_from_latexish(files[path].decode("utf-8"))
                doc = read_markdown(text.encode("utf-8"), doc_id, "SigMF specification")
            else:
                doc = read_markdown(files[path], doc_id)
        except (LibError, UnicodeDecodeError):
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(doc.with_meta(path=path, licence="CC-BY-SA-4.0"))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="sigmf",
    title="SigMF specification",
    licence=LICENCE,
    trees=(TreeSpec(name="sigmf", title="sigmf/SigMF sources", pins=(PIN,), include=include, build=build),),
    instructions=(
        "The SigMF specification sources at tag v1.2.6. Loop: sigmf_search('<words>') -> "
        "sigmf_outline('sigmf-schema') -> sigmf_read('<ref>'). additional_content is cut on its LaTeX headings. "
        "Every citation carries the CC-BY-SA-4.0 credit."
    ),
    example_refs=("sigmf:sigmf-schema", "sigmf:additional_content§Introduction", "sigmf:README"),
)
