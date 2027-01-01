"""Admission of a whole ITU-T series by policy, instead of one hand-pinned edition at a time.

`sources.IN_FORCE` and `SUPERSEDED` are the hand-registered editions: each carries a digest measured when it was
registered, and they always win. This module answers for everything else. A recommendation in an admitted series
(`ADMITTED_SERIES`) is registered when ITU's own catalogue (`catalog.py`, read by `catalog sync <letter>
--details`) lists it, and the rule is:

- **in force and freely available**: the edition's component is listed "in force" (not "prepublished", which can
  change before final publication, so a digest of it would be a digest of a draft), and it has a PDF in English
  that ITU's component page marks freely available. `resolve("T.125")` finds it by number alone, and a number with
  two such editions is an ambiguity error, not a guess;
- **superseded, on request**: only by naming the edition, `T.125#1996-07`. ITU lists no assets for a superseded
  component, so the download id is the component's own id and whether the file is free is learnt by fetching it
  (a login page is not a PDF, and `corpus.fetch` refuses it);
- **never**: a recommendation in `sources.NOT_REGISTERED`, a series not admitted, and any edition whose only PDF is
  restricted to TIES users. `explain` says which, because "not found" and "not free" call for different remedies.

Pins stay. An admitted edition has no digest in the source, so the first `corpus.fetch` records one in the
manifest (its size has to match what ITU's page listed), and from then on `resolve` hands the edition back with
that digest: `corpus.has` verifies the file against it and `corpus.fetch --refresh` refuses bytes that differ.
That is trust on first use, the posture nistlib and usblib take: it detects tampering and a silent
re-publication after the first fetch, not before it. The catalogue is metadata (numbers, ids, sizes), never text.
"""

from __future__ import annotations

from functools import lru_cache

from . import catalog, corpus
from .sources import IN_FORCE, NOT_REGISTERED, SUPERSEDED, Edition

# The series admitted whole. Adding a letter here is the whole act of widening the collection: the rule below does
# the rest. T and X carry the connection stack RDP rests on (T.123-T.128, X.224) and the ASN.1 family. H is the
# audiovisual series: H.264 and the recommendations a reader of it needs beside it (H.273, H.274, H.264.1, H.264.2).
ADMITTED_SERIES: frozenset[str] = frozenset({"H", "T", "X"})

# Series whose letter also opens an annex clause (A-I) stay query words unless the series is admitted. J-Z never
# open an annex (`text._BARE_REC`), so they are always recommendation letters. H is admitted, so `H.264` is a
# recommendation, not the default edition's search text and not recommendation `H.26` clause `4`. A one-digit
# `H.1` stays annex H clause 1: H.264 itself has that annex.
REC_LETTERS: str = "".join(sorted(set("JKLMNOPQRSTUVWXYZ") | ADMITTED_SERIES))


def recommendation_pattern() -> str:
    """Regex fragment for a recommendation number, without anchors.

    J-Z numbers are always recommendations. An admitted A-I series uses two-or-more digits, or a part number
    (`H.264.1`), so `H.1` remains an annex clause.
    """
    admitted_ai = "".join(sorted(letter for letter in ADMITTED_SERIES if letter <= "I"))
    parts = [r"[J-Z]\.\d+(?:\.\d+)?"]
    if admitted_ai:
        parts.append(rf"[{admitted_ai}]\.(?:\d{{2,}}(?:\.\d+)?|\d+\.\d+)")
    return "(?:" + "|".join(parts) + ")"


NOTE = "Admitted by series policy from the ITU catalogue; the digest is pinned by the first fetch."


def admitted(rec: str) -> bool:
    return rec[:1] in ADMITTED_SERIES and rec not in NOT_REGISTERED


@lru_cache(maxsize=8)
def _load(letter: str, path: str, stamp: int) -> dict[str, dict[str, object]]:
    return catalog.load(letter)


def _recs(letter: str) -> dict[str, dict[str, object]]:
    """The series manifest, or {} when it was never synced. Re-read when the file changes."""
    path = catalog.catalog_dir() / f"series-{letter}.json"
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return {}
    try:
        return _load(letter, str(path), stamp)
    except corpus.CorpusMissing:  # removed between the stat and the read; a corrupt file is an error, not {}
        return {}


@lru_cache(maxsize=2)
def _pins_at(path: str, stamp: tuple[int, int]) -> dict[str, dict[str, object]]:
    return corpus.recorded()


def _pins() -> dict[str, dict[str, object]]:
    """The manifest's records, read once and re-read only when the file changes (mtime and size)."""
    path = corpus.manifest_path()
    try:
        info = path.stat()
    except OSError:
        return {}
    return _pins_at(str(path), (info.st_mtime_ns, info.st_size))


def _pin(key: str) -> str:
    record = _pins().get(key)
    digest = record.get("sha256") if isinstance(record, dict) else None
    return digest if isinstance(digest, str) else ""


def _editions_of(rec: str) -> list[tuple[dict[str, object], str]]:
    """Every edition component of `rec`, as (component, yyyymm)."""
    entry = _recs(rec[:1]).get(rec)
    components = entry.get("components") if entry else None
    found: dict[str, tuple[dict[str, object], str]] = {}
    for component in components if isinstance(components, list) else []:
        if not isinstance(component, dict) or component.get("kind") != "edition":
            continue
        parsed = catalog.parse_component_id(str(component.get("id", "")))
        if not (parsed and parsed[0] == rec and not parsed[3]):
            continue
        # The state letter (-I, -S, ...) is not part of an edition's key, so two components of one month are
        # one edition; the in-force section's component is the one that counts.
        held = found.get(parsed[1])
        if held is None or (component.get("section") == "in force" and held[0].get("section") != "in force"):
            found[parsed[1]] = (component, parsed[1])
    return list(found.values())


def _size(asset: object) -> int:
    value = asset.get("size") if isinstance(asset, dict) else None
    return value if isinstance(value, int) else 0


def _build(rec: str, component: dict[str, object], yyyymm: str, status: str, size: int) -> Edition:
    year, month = yyyymm[:4], yyyymm[4:]
    key = f"{rec}#{year}-{month}"
    entry = _recs(rec[:1])[rec]
    return Edition(
        key=key,
        rec=rec,
        edition=f"{month}/{year}",
        title=str(entry.get("title", "")),
        status=status,
        artifact=f"{component['id']}!!PDF-E",
        sha256=_pin(key),
        octets=size,
        note=NOTE,
    )


def in_force(rec: str) -> list[Edition]:
    """The admitted in-force editions of one recommendation (normally one)."""
    if not admitted(rec):
        return []
    found: list[Edition] = []
    for component, yyyymm in _editions_of(rec):
        pdf = catalog.best_source(component)["pdf"]
        if component.get("section") == "in force" and component.get("status") == "in force" and pdf:
            found.append(_build(rec, component, yyyymm, "in force", _size(pdf)))
    return found


def superseded(rec: str) -> list[Edition]:
    """The superseded editions the catalogue lists, resolvable only by an explicit edition key."""
    if not admitted(rec):
        return []
    return [
        _build(rec, component, yyyymm, "superseded", _size(catalog.best_source(component)["pdf"]))
        for component, yyyymm in _editions_of(rec)
        if component.get("section") == "superseded"
    ]


def shadowed(letter: str) -> list[str]:
    """Catalogue in-force editions of a series that a hand-registered edition of the same number does not cover.

    The hand-registered edition keeps winning (that is the contract); this says where the catalogue has moved on,
    so a stale hand pin is noticed rather than silently serving the old edition."""
    if letter not in ADMITTED_SERIES:
        return []
    hand = {item.key for item in (*IN_FORCE, *SUPERSEDED)}
    registered = {item.rec for item in (*IN_FORCE, *SUPERSEDED) if item.rec.startswith(letter + ".")}
    return sorted(item.key for rec in registered for item in in_force(rec) if item.key not in hand)


def resolve(key: str) -> Edition | None:
    """`rec` or `rec#yyyy-mm` by policy, or None when this module does not admit it. KeyError on ambiguity."""
    rec, _, edition = key.partition("#")
    if edition:
        return next((item for item in (*in_force(rec), *superseded(rec)) if item.key == key), None)
    current = in_force(rec)
    if len(current) > 1:
        raise KeyError(f"{rec} has several in-force editions: {', '.join(item.key for item in current)}")
    return current[0] if current else None


def editions(letter: str) -> list[Edition]:
    """Every in-force edition of a series: the hand-registered ones, then those admitted by policy for numbers
    they do not cover. For listing and for `sync --series`."""
    if letter not in ADMITTED_SERIES:
        return []
    hand = [item for item in IN_FORCE if item.rec.startswith(letter + ".")]
    covered = {item.rec for item in (*IN_FORCE, *SUPERSEDED)}
    return [*hand, *(item for rec in _recs(letter) if rec not in covered for item in in_force(rec))]


def explain(key: str) -> str:
    """Why `resolve` found nothing for `key`, with the remedy appended, for a message that is read as one line."""
    reason, action = explain_action(key)
    return f"{reason}; run: {action}" if action else reason


def explain_action(key: str) -> tuple[str, str]:
    """(why `resolve` found nothing for `key`, the command a person runs to fix it or "")."""
    rec = key.partition("#")[0]
    if rec in NOT_REGISTERED:
        return NOT_REGISTERED[rec], ""
    letter = rec[:1]
    if letter.isalpha() and letter != letter.upper():
        return f"{rec!r} is not a recommendation number: refs are case-sensitive, write {letter.upper()}{rec[1:]}", ""
    if letter not in ADMITTED_SERIES:
        return f"series {letter!r} is not admitted; admitted: {', '.join(sorted(ADMITTED_SERIES))}", ""
    sync = f"primarysource itu catalog sync {letter} --details"
    recs = _recs(letter)
    if not recs:
        return f"series {letter} has no catalogue", sync
    entry = recs.get(rec)
    if entry is None:
        return f"{rec} is not listed in the series {letter} catalogue", ""
    if entry.get("components") is None:
        return f"{rec} is listed but its details were not synced", f"{sync} --rec {rec}"
    held = _editions_of(rec)
    if not any(component.get("section") == "in force" for component, _ in held):
        return f"{rec} has no in-force edition; name a superseded one as {rec}#yyyy-mm", ""
    return f"{rec} has an in-force edition but no freely available English PDF (restricted, or prepublished)", ""
