"""The `cfr` collection on the pkgdocs store, index and read paths, with its own import and citations.

Refs: `[cfr:]<doc>[@<edition>]§<section>[¶n]`, where `<doc>` is `47-<part>` (or the part alone). `<section>` is a
section or paragraph (`15.247`, `15.247(b)(1)`), a subpart (`subpart-C`), an appendix (`appendix-A`) or a subject
group's own text (`group-12`). The way a person writes a rule works too: `15.247(b)(1)`, `47 CFR 15.247`.

An edition is one import: the sha256 of the XML and the chosen parts. eCFR changes daily and keeps no file for a
past day at the bulk address, so nothing is pinned in advance; the citation carries the file's own date.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence

from primarysource import cursor
from primarysource.budget import page
from primarysource.cfr import xmlread
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.pkgdocs import store
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.runtime import Build, Library, Licence, Pin, Report, Spec, TreeSpec
from primarysource.refs import Ref
from primarysource.render import next_start, render

HOST = "www.govinfo.gov"
URL = f"https://{HOST}/bulkdata/ECFR/title-47/ECFR-title47.xml"
TREE = "title-47"
RADIO_PARTS = ("2", "15", "18", "22", "24", "25", "27", "73", "74", "80", "87", "90", "95", "96", "97", "101")
"""The parts a plain `import` keeps: the radio services and device rules. `--all-parts` keeps the whole title."""

_PART = re.compile(r"\d{1,3}")
_NATURAL = re.compile(
    r"(?:cfr:)?\s*(?:47\s*C\.?F\.?R\.?\s*)?(?:§\s*)?(?P<part>\d{1,3})\.(?P<section>\d+[a-z]?)"
    r"(?P<paragraphs>(?:\([A-Za-z0-9]{1,5}\))*)(?P<unit>¶\d+)?",
    re.IGNORECASE,
)
_NATURAL_PART = re.compile(r"(?:cfr:)?\s*47\s*C\.?F\.?R\.?\s*(?:part\s*)?(?P<part>\d{1,3})", re.IGNORECASE)


def _no_build(_files: object, _pin: Pin) -> Build:
    raise LibError("cfr is imported from XML, not a source tree", "", "primarysource cfr import")


SPEC = Spec(
    name="cfr",
    title="47 CFR (the US FCC's telecommunication rules, from the eCFR), fetched by the user",
    licence=Licence(
        spdx="LicenseRef-US-Government-Work",
        redistribute="volume",
        attribution="eCFR bulk data from govinfo (US GPO). The eCFR is not an official legal edition of the CFR",
        evidence="https://www.govinfo.gov/about/policies#copyright",
    ),
    trees=(TreeSpec("title-47", "47 CFR, Telecommunication", (), lambda _: False, _no_build),),
    instructions=(
        "47 CFR, the US Federal Communications Commission's rules (Part 15 unlicensed devices, Part 97 amateur "
        "radio and the other radio services), from the eCFR XML the user imported. Tools are named cfr_<tool>. "
        "search('<words>') -> read('15.247(b)') -> cite('15.247(b)(1)'). A ref is a section or a paragraph of "
        "one; 'outline' of a part lists its sections and of a section its paragraphs. Paragraph ids are derived "
        "from the text's own (a)(1)(i) designations. The eCFR is not an official legal edition: each cite: line "
        "gives the file's date, so say it when quoting a rule. These are US rules only."
    ),
    example_refs=("15.247(b)(1)", "47-97§97.301", "47 CFR 15.209", "47-15§subpart-C"),
)


class CfrLibrary(Library):
    """The installed editions of title 47."""

    def import_title(
        self,
        archive: str | None = None,
        parts: Sequence[str] | None = RADIO_PARTS,
        *,
        transport: Transport | None = None,
    ) -> tuple[Report, list[str]]:
        """Fetch the title's bulk XML (or read `archive`, a saved copy), keep `parts` (None: all), index them.
        Returns the report and the wanted parts the file does not hold."""
        for part in parts or ():
            if not _PART.fullmatch(part):
                raise LibError(f"{part!r} is not a part number", "give numbers, as in --parts 15,97")
        if archive is None:
            data = Fetcher([HOST], transport, collection=self.spec.name).get(URL, xmlread.MAX_BYTES)
            if len(data) > xmlread.MAX_BYTES:
                raise LibError(f"{URL} is larger than {xmlread.MAX_BYTES} bytes", "nothing was written")
        else:
            try:
                with open(archive, "rb") as handle:
                    data = handle.read(xmlread.MAX_BYTES + 1)
            except OSError as exc:
                raise LibError(f"cannot read {archive}: {exc}", "") from exc
        root = xmlread.parse(data)
        docs, missing = xmlread.documents(root, parts)
        if not docs:
            raise LibError("the XML holds none of the wanted parts", "nothing was written; is it a title 47 file?")
        dated = xmlread.amended(root)
        digest = hashlib.sha256(data).hexdigest()
        kept = ",".join(d.meta["part"] for d in docs)
        edition = hashlib.sha256(f"{digest}:{kept}".encode()).hexdigest()
        label = f"dated {dated}" if dated else "undated file"
        source = URL if archive is None else str(archive)
        docs = [d.with_meta(dated=dated, path=source) for d in docs]
        record = {
            "collection": self.spec.name,
            "tree": TREE,
            "label": label,
            "date": dated,
            "url": source,
            "files_sha256": digest,
            "parts": kept,
            "imported": _now(),
        }
        aliases = {d.meta["part"]: d.id for d in docs}
        path = store.write_edition(self.base(TREE), edition, record, docs, aliases)
        sections = sum(len(d.sections) for d in docs)
        report = Report(
            TREE,
            edition,
            label,
            path,
            len(docs),
            sections,
            sum(len(s.units) for d in docs for s in d.sections),
            digest,
            False,
            {},
            sum(len(d.warnings) for d in docs),
        )
        return report, missing

    def _parse(self, text: str) -> tuple[Ref, str | None]:
        cleaned = text.strip()
        natural = _NATURAL.fullmatch(cleaned)
        if natural:
            part, section = natural["part"], natural["section"]
            paragraphs = natural["paragraphs"]
            cleaned = f"47-{part}§{part}.{section}{paragraphs}{natural['unit'] or ''}"
        else:
            whole = _NATURAL_PART.fullmatch(cleaned)
            if whole:
                cleaned = f"47-{whole['part']}"
        return super()._parse(cleaned)

    def _citation(self, edition: store.Edition, doc: Doc, sec: Sec, para: int | None) -> str:
        unit = f" ¶{para}" if para else ""
        dated = doc.meta.get("dated", "")
        when = f"eCFR file dated {dated}" if dated else f"eCFR, imported {edition.record.get('imported', '')}"
        base = sec.id.split("(")[0]
        section = doc.section(base)
        heading = section.title if section else sec.title
        if base.startswith(("subpart-", "appendix-", "group-")):
            name = f'47 CFR Part {doc.meta["part"]}, "{heading}"'
            address = f"https://www.ecfr.gov/current/title-47/part-{doc.meta['part']}"
        else:
            name = f'47 CFR {sec.id}, "{heading}"'
            address = f"https://www.ecfr.gov/current/title-47/section-{base}"
        return (
            f"{self._ref(edition, doc, sec, para)} -- {name}{unit} ({when}; not an official legal edition); "
            f"{address}; US Government work"
        )

    def outline(self, ref: str, start: int = 0, max_tokens: int = 4000) -> str:
        """A part's subparts, sections and appendices, or, given a section, its paragraphs."""
        parsed, commit = self._parse(ref)
        token = parsed.doc or (parsed.section or "").split(".")[0]
        if not token:
            raise LibError(f"not a part or a section: {ref!r}", "cfr_docs lists the parts")
        _, edition, doc_id = self._find_doc(token, commit)
        doc = edition.load(doc_id)
        if parsed.section is None:
            chosen = [s for s in doc.sections if "(" not in s.id]
        else:
            found, _ = self._section(doc, parsed.section, None)
            whole = self._ordered(doc, found)
            first = doc.sections.index(found)
            headings = sum(1 for line in whole if line.startswith("#"))
            chosen = list(doc.sections[first : first + headings])
        lines = []
        for s in chosen:
            label = s.title or (s.units[0][:80] if s.units else "")
            lines.append(f"{'  ' * (s.depth - 1)}{s.id}  {label}  [{len(s.units)}]  {self._ref(edition, doc, s)}")
        if start < 0:
            raise LibError(f"start is a 0-based offset, not {start}", "pass the start= value of the last next: line")
        taken = page(lines, start + 1, max_tokens)
        footer = {"cite": self._citation(edition, doc, chosen[0], None)}
        footer["unit"] = "block (the [n] after a title counts them)"
        footer["next"] = next_start(None if taken.next_start is None else taken.next_start - 1)
        if doc.warnings:
            footer["warning"] = "; ".join(doc.warnings)
        return render(f"{doc.title}\n" + "\n".join(taken.units), footer)

    def search(self, query: str, limit: int = 10, start: int = 0, doc_prefix: str = "") -> str:
        # a paragraph has no title of its own, so its hit reads `<ref>: <part> -- <snippet>`
        return super().search(query, limit=limit, start=start, doc_prefix=doc_prefix).replace(" /  -- ", " -- ")

    def docs(self, prefix: str = "", limit: int = 200, start: int = 0) -> str:
        rows: list[tuple[int, str]] = []
        for _, edition in self._editions():
            rows.extend(
                (int(e.meta.get("part", 0)), f"{e.id}  {e.title}")
                for e in edition.entries.values()
                if e.id.startswith(prefix)
            )
        if not rows:
            return f"no parts with an id starting {prefix!r}\n" if prefix else "no parts\n"
        chosen, nxt = cursor.window([line for _, line in sorted(rows)], start, limit)
        return render("\n".join(chosen), {"unit": f"{len(rows)} parts", "next": nxt})

    def status(self) -> str:
        lic = self.spec.licence
        lines = [self.spec.title, f"licence: {lic.spdx} ({lic.redistribute}); {lic.attribution}", f"source: {URL}"]
        editions = store.installed(self.base(TREE))
        if not editions:
            lines.append("not imported: run `primarysource cfr import`")
        for number, edition in enumerate(editions):
            record = edition.record
            use = " (in use)" if number == 0 else ""
            lines.append(
                f"{edition.commit[:12]} {record.get('label', '')}, imported {record.get('imported', '')}, "
                f"parts {record.get('parts', '?')}{use}"
            )
        return "\n".join(lines) + "\n"


def _now() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat(timespec="seconds")
