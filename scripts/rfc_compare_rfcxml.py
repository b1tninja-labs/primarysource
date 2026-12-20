"""The plain-text section splitter against RFCXML, over every mirrored RFC that has both (docs/validation.md).
Read-only. Prints ids and counts, no document text.
"""

from __future__ import annotations

from primarysource.rfc.config import Paths
from primarysource.rfc.index import rfcxml, txtseg


def numbered(parsed: rfcxml.ParsedXml) -> set[str]:
    return {section.sec_num for section in parsed.sections if section.sec_num}


def main() -> int:
    mirror = Paths.default().mirror / "rfc"
    found = listed = exact = compared = 0
    for xml in sorted(mirror.glob("rfc*.xml")):
        text = xml.with_suffix(".txt")
        if not text.is_file():
            continue
        name = xml.stem.upper()
        try:
            wanted = numbered(rfcxml.parse(xml.read_text(encoding="utf-8"), name))
        except ValueError:
            continue  # not RFCXML v3
        have = numbered(txtseg.segment(text.read_text(encoding="utf-8", errors="replace"), name)[0])
        compared += 1
        found += len(wanted & have)
        listed += len(wanted)
        if wanted == have:
            exact += 1
        else:
            print(f"{xml.stem}: {len(wanted & have)}/{len(wanted)} sections, {len(have - wanted)} extra")
    if not compared:
        print(f"an RFC with both .txt and RFCXML is not fetched in {mirror}: run `rfclib sync`")
        return 1
    print(f"sections found {found}/{listed}, RFCs agreeing exactly {exact}/{compared}")
    return 0


raise SystemExit(main())
