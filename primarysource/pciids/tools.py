"""The pciids readers: lookup, search, classify and a summary. Plain text with the core's fixed footer.

Each takes the imported database from `store.load()` and never writes or fetches. A missing database is an
error whose `action` is the import command; a ref that names nothing is a `LibError` too, with a hint, so an empty
result always means a search matched nothing.
"""

from __future__ import annotations

import re
from pathlib import Path

from primarysource import budget, cursor
from primarysource.errors import LibError
from primarysource.pciids import store
from primarysource.pciids.parse import SECTIONS, Entry, PciIds, format_ref, parse_ref
from primarysource.render import next_start, render

MAX_QUERY = 200
MAX_TERMS = 8
MAX_LIMIT = 200
_WORD = re.compile(r"[a-z0-9]+")
_HEX2 = re.compile(r"[0-9a-fA-F]{1,2}")


def _cite(loaded: store.Loaded, entry: Entry | None = None) -> str:
    ids = loaded.ids
    head = f"PCI ID Database pci.ids {ids.version or 'unversioned'}" + (f" ({ids.date})" if ids.date else "")
    return f"{head}, {entry.ref}" if entry else head


def _line(entry: Entry) -> str:
    return f"{entry.ref}  {entry.name}"


def _ancestors(ids: PciIds, entry: Entry) -> list[Entry]:
    found: list[Entry] = []
    for depth in range(1, 3 if len(entry.key) == 4 else len(entry.key)):
        parent = ids.get(entry.section, entry.key[:depth])
        if parent is not None:
            found.append(parent)
    return found


def lookup(ref: str, max_tokens: int = 2000, base: Path | None = None) -> str:
    """One entry by ref, its ancestors and its children, paged by token budget. `<ref>¶n` starts at line n of that
    listing; the `next:` footer is the ref that reads the next page."""
    text, line = cursor.split_para(ref)
    section, key = parse_ref(text)
    loaded = store.load(base)
    ids = loaded.ids
    entry = ids.get(section, key)
    if entry is None:
        parent = ids.get(section, key[:-1]) if len(key) > 1 else None
        if parent is not None:
            raise LibError(
                f"{format_ref(section, key)} is not listed; its {parent.level_name} is {parent.name!r}",
                f"pciids_lookup('{parent.ref}') lists what is under it",
            )
        raise LibError(
            f"{format_ref(section, key)} is not in pci.ids {ids.version}",
            "pciids_search finds an entry by name or id (1af4, 0x1041); pciids_decode names an id string",
        )
    units = [f"{_line(entry)}  [{entry.level_name}]"]
    units += [f"within: {_line(a)}  [{a.level_name}]" for a in _ancestors(ids, entry)]
    units += [f"  {_line(kid)}" for kid in ids.kids(entry)]
    if max_tokens < 1:
        raise LibError("max_tokens must be positive", "")
    page = budget.page(units, cursor.first_unit(line, len(units), "lines", ref), max_tokens)
    footer = {
        "cite": _cite(loaded, entry),
        "unit": "line",
        "span": f"{page.first}-{page.last} of {page.total}",
        "next": cursor.read_next(entry.ref, page),
    }
    return render("\n".join(page.units), footer)


def _terms(text: str) -> list[tuple[str, bool]]:
    """The search words of `text`: (word, may be an id). A word is an id candidate when it is four hex digits with a
    digit among them (`1af4`, `1041`) or any four hex digits written with `0x` (`0xbeef`); `dead` is a word."""
    terms: list[tuple[str, bool]] = []
    for raw in _WORD.findall(text.lower())[:MAX_TERMS]:
        prefixed = re.fullmatch(r"0x([0-9a-f]{4})", raw)
        word = prefixed[1] if prefixed else raw
        is_id = bool(re.fullmatch(r"[0-9a-f]{4}", word)) and (prefixed is not None or any(c.isdigit() for c in word))
        terms.append((word, is_id))
    return terms


def _id_score(entry: Entry, word: str) -> int:
    """How well `word` matches the ids of a vendor-section entry: its own id counts most, then the ids above it."""
    key = entry.key
    if entry.level == 0:
        return 10 if key[0] == word else 0
    if entry.level == 1:
        return 6 if key[1] == word else 5 if key[0] == word else 0
    if word in key[2:]:
        return 4
    return 2 if word in key[:2] else 0


def search(
    text: str,
    section: str | None = None,
    limit: int = 20,
    start: int = 0,
    base: Path | None = None,
) -> str:
    """Entries whose name contains every word of `text` (a vendor's name counts for its devices), best first.

    A word of four hex digits (`1af4`, `1041`, `0x1041`) also matches the ids of an entry: `1af4` finds the vendor,
    then its devices; `1af4 1041` finds device 1af4:1041 first. A word in an entry's own name outranks one found
    only in the vendor or device above it, and a vendor ranks before its devices before their subsystems."""
    if section is not None and section not in SECTIONS:
        raise LibError(f"unknown section {section!r}", "one of " + ", ".join(SECTIONS))
    if len(text) > MAX_QUERY:
        raise LibError(f"query is over {MAX_QUERY} characters", "")
    terms = _terms(text)
    if not terms:
        raise LibError("query has no letters or digits", "give a name or part of one, e.g. 'hub' or 'logitech'")
    if not 1 <= limit <= MAX_LIMIT or start < 0:
        raise LibError(f"limit must be 1 to {MAX_LIMIT} and start (0-based) 0 or more", "")
    loaded = store.load(base)
    ids = loaded.ids
    hits: list[tuple[int, int, int, Entry, str]] = []
    for order, entry in enumerate(ids.entries.values()):
        if section is not None and entry.section != section:
            continue
        shown = entry.name
        own = entry.name.lower()
        above = ""
        if entry.section == "vendor" and len(entry.key) > 1:
            names = [
                ids.get("vendor", entry.key[:depth])
                for depth in range(1, 3 if len(entry.key) == 4 else len(entry.key))
            ]
            if len(entry.key) == 4:
                names.append(ids.get("vendor", entry.key[2:3]))  # the subsystem vendor's own name
            chain = [n.name for n in names if n is not None]
            above = " ".join(c.lower() for c in chain)
            shown = " / ".join([*chain, entry.name])
        own_words = _WORD.findall(own)
        score = 0
        for word, is_id in terms:
            best = 0
            if word in own:
                best = 3 if word in own_words else 2 if any(w.startswith(word) for w in own_words) else 1
            elif word in above:
                best = 1
            if is_id and entry.section == "vendor":
                best = max(best, _id_score(entry, word))
            if not best:
                score = 0
                break
            score += best
        if score:
            hits.append((-score, entry.level, order, entry, shown))
    hits.sort(key=lambda h: h[:3])
    window = hits[start : start + limit]
    if window:
        body = "\n".join(f"{e.ref}  {shown}" for *_, e, shown in window)
    else:
        body = f"no entry matches {text!r}"
        absent = [w for w, is_id in terms if is_id]
        if absent and section != "class":
            body += f" (no vendor, device or subsystem id {', '.join(absent)} in pci.ids {ids.version})"
    footer = {"cite": _cite(loaded), "unit": "line"}
    if window:
        footer["span"] = f"{start + 1}-{start + len(window)} of {len(hits)}"
    footer["next"] = next_start(start + limit if start + limit < len(hits) else None)
    return render(body, footer)


def _two_hex(value: str, what: str) -> str:
    if not _HEX2.fullmatch(value.strip()):
        raise LibError(f"{what} {value!r} is not one or two hex digits", "e.g. 09 or 0xe0")
    return value.strip().lower().zfill(2)


def classify(
    base_class: str, subclass: str | None = None, protocol: str | None = None, base: Path | None = None
) -> str:
    """Name a PCI class code as configuration space holds it: class, subclass, programming interface (bytes 0Bh,
    0Ah, 09h). Digits may be written with or without `0x`; one six-digit argument (`060400`, `0x060401`) is the
    three bytes together."""
    clean = [v.lower().removeprefix("0x") if v is not None else None for v in (base_class, subclass, protocol)]
    if clean[1] is None and clean[2] is None and clean[0] is not None and len(clean[0]) in (4, 6):
        word = clean[0]
        clean = [word[0:2], word[2:4], word[4:6] if len(word) == 6 else None]
    if clean[1] is None and clean[2] is not None:
        raise LibError("a programming interface needs a subclass", "")
    key: list[str] = []
    for value, what in zip(clean, ("class", "subclass", "programming interface"), strict=True):
        if value is not None:
            key.append(_two_hex(value, what))
    loaded = store.load(base)
    ids = loaded.ids
    lines: list[str] = []
    for depth in range(1, len(key) + 1):
        entry = ids.get("class", tuple(key[:depth]))
        if entry is None:
            if depth == 1:
                raise LibError(
                    f"class {key[0]} is not in pci.ids {ids.version}", "pciids_search with section='class'"
                )
            lines.append(f"{format_ref('class', tuple(key[:depth]))}  (not listed in pci.ids)")
            break
        lines.append(f"{_line(entry)}  [{entry.level_name}]")
    return render("\n".join(lines), {"cite": _cite(loaded), "unit": "line"})


_PAIR = re.compile(r"(?P<a>[0-9a-f]{4}):(?P<b>[0-9a-f]{4})(?::(?P<c>[0-9a-f]{4}):(?P<d>[0-9a-f]{4}))?")


def _decode_request(text: str) -> tuple[list[str], str | None]:
    """The ids named by `text`: up to four vendor-section ids (vendor, device, subvendor, subdevice) and a class
    code (the hex digits, 4 or 6 long) if one is written. Case, `0x`, brackets, parentheses and commas are ignored,
    so `[1AF4:1041]` and `0x1af4:0x1041 0x1af4:0x1100` read. A token that is none of these is refused."""
    if len(text) > MAX_QUERY:
        raise LibError(f"query is over {MAX_QUERY} characters", "")
    flat = re.sub(r"[\[\](),;]", " ", re.sub(r"0x(?=[0-9a-f])", "", text.lower()))
    found: list[str] = []
    code: str | None = None
    previous = ""
    for word in flat.split():
        pair = _PAIR.fullmatch(word)
        if pair and not found:
            found += [g for g in pair.groups() if g]
        elif pair and len(found) == 2 and not pair["c"]:
            found += [pair["a"], pair["b"]]  # the subsystem pair after the device pair
        elif re.fullmatch(r"[0-9a-f]{6}", word) or (previous == "class" and re.fullmatch(r"[0-9a-f]{4}", word)):
            code = word
        elif re.fullmatch(r"[0-9a-f]{4}", word) and not found:
            found.append(word)
        elif word != "class":
            raise LibError(
                f"cannot read {word!r} in {text!r}",
                "write vvvv:dddd, vvvv:dddd ssss:ssss, a vendor id vvvv, or a six-digit class code such as 0c0330",
            )
        previous = word
    return found, code


def decode(text: str, base: Path | None = None) -> str:
    """Name the ids in one answer: vendor, device and subsystem for `vvvv:dddd` or `vvvv:dddd ssss:ssss` (a bare
    `vvvv` is a vendor), and class, subclass and programming interface for a six-digit class code (`0c0330`,
    `0x010802`; four digits after the word `class` is a class and subclass). Case and `0x` are ignored. A line says
    `not listed` for what pci.ids lacks under an id it knows; a vendor or class pci.ids does not list at all is an
    error."""
    ids_, code = _decode_request(text)
    if not ids_ and code is None:
        raise LibError(
            f"no id found in {text!r}",
            "write vvvv:dddd, vvvv:dddd ssss:ssss (subsystem vendor and device) or a class code such as 0c0330",
        )
    loaded = store.load(base)
    pci = loaded.ids
    lines: list[str] = []
    if ids_:
        vendor = pci.get("vendor", (ids_[0],))
        if vendor is None:
            raise LibError(
                f"vendor {ids_[0]} is not in pci.ids {pci.version}",
                "check the digits (vendor ids are four hex digits); pciids_search finds a vendor by name",
            )
        lines.append(f"vendor {vendor.key[0]}  {vendor.name}  [{vendor.ref}]")
        device = pci.get("vendor", tuple(ids_[:2])) if len(ids_) > 1 else None
        if len(ids_) > 1:
            if device is None:
                lines.append(
                    f"device {ids_[0]}:{ids_[1]}  not listed in pci.ids (vendor {vendor.name!r} lists "
                    f"{len(pci.kids(vendor))}; pciids_lookup('{vendor.ref}') shows them)"
                )
            else:
                lines.append(f"device {ids_[0]}:{ids_[1]}  {device.name}  [{device.ref}]")
        if len(ids_) == 4:
            subvendor = pci.get("vendor", (ids_[2],))
            who = f"{subvendor.name}" if subvendor else "a vendor pci.ids does not list"
            sub = pci.get("vendor", tuple(ids_)) if device is not None else None
            if sub is not None:
                lines.append(
                    f"subsystem {ids_[2]}:{ids_[3]}  {sub.name}  (subsystem vendor {ids_[2]}: {who})  [{sub.ref}]"
                )
            else:
                why = "under that device" if device is not None else "its device is not listed"
                lines.append(f"subsystem {ids_[2]}:{ids_[3]}  not listed {why} (subsystem vendor {ids_[2]}: {who})")
    if code is not None:
        digits = [code[at : at + 2] for at in range(0, len(code), 2)]
        lines.append(_class_lines(pci, digits))
    return render("\n".join(lines), {"cite": _cite(loaded), "unit": "line"})


def _class_lines(pci: PciIds, digits: list[str]) -> str:
    """The class, subclass and programming-interface lines of a class code, as `classify` prints them."""
    lines: list[str] = []
    for depth in range(1, len(digits) + 1):
        entry = pci.get("class", tuple(digits[:depth]))
        if entry is None:
            if depth == 1:
                raise LibError(
                    f"class {digits[0]} is not in pci.ids {pci.version}", "pciids_search with section='class'"
                )
            lines.append(f"{format_ref('class', tuple(digits[:depth]))}  (not listed in pci.ids)")
            break
        lines.append(f"{_line(entry)}  [{entry.level_name}]")
    return "\n".join(lines)


def sections(base: Path | None = None) -> str:
    """The imported snapshot: version, date, digest, source, licence and entry counts per section."""
    loaded = store.load(base)
    ids = loaded.ids
    per: dict[str, int] = {}
    for entry in ids.entries.values():
        per[entry.section] = per.get(entry.section, 0) + 1
    man = loaded.manifest
    lines = [
        f"pci.ids {ids.version or 'unversioned'}  date {ids.date or 'unknown'}",
        f"sha256 {loaded.sha256}  ({'pinned snapshot' if man.get('pinned') else 'not the pinned snapshot'})",
        f"source {man.get('url', 'unknown')}  fetched {man.get('fetched', 'unknown')}",
        f"licence {man.get('licence', store.LICENCE)}",
        "entries per section (ref prefix):",
    ]
    lines += [f"  {name}: {count:,}" for name, count in per.items()]
    lines += [f"unparsed lines at import: {ids.problem_count}"]
    return render("\n".join(lines), {"cite": _cite(loaded), "unit": "line"})
