"""Invented EtherType files in the real files' layout, and a transport that serves them. No real entries.

The names (`Gizmo`, `Frobnicator`, `Sprocket`) are made up and so are the values' meanings; the layout is what the
real files have: IEEE's fixed columns at 30 and 135 with CRLF line ends, a stray quotation mark before one value and
a value listed for two holders; IANA's text table with wrapped cells centred on the row's value line.
"""

from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Mapping

from primarysource.ethertypes.fetcher import Response
from primarysource.ethertypes.sources import SOURCES, Source


def _ieee_block(value: str, org: str, protocol: list[str], address: list[str]) -> list[str]:
    rows = max(1, len(protocol), len(address) + 1)
    lines = []
    for i in range(rows):
        left = org if i == 0 else (address[i - 1] if i - 1 < len(address) else "")
        right = protocol[i] if i < len(protocol) else ""
        head = value if i == 0 else ""
        lines.append(f"{head:<30}{left:<105}{right}".rstrip() if (left or right or head) else "")
    return [*lines, "", ""]


def ieee_text() -> bytes:
    lines = [f"{'EtherType':<30}{'ORGANIZATION / ADDRESS':<105}PROTOCOL", ""]
    lines += _ieee_block("0200", "Private", ["Invalid as an EtherType value since 1983"], [])
    lines += _ieee_block(
        "0A0A",
        "Gizmo Works",
        ["Frobnicator Protocol, first line", "continued on a second line"],
        ["1 Main Street", "Gizmoville  ZZ", "US"],
    )
    lines += _ieee_block("0A0B", "Sprocket Ltd.", ["Protocol unavailable."], ["US"])
    lines += _ieee_block("0A0C", "Gizmo Works", ["Frobnicator Bulk"], [])
    lines += _ieee_block("0A0C", "Sprocket Ltd.", ["Frobnicator Bulk, second holder"], ["US"])
    lines += _ieee_block('"0A0D', "Quoted Org", ["Protocol with a stray quote before its value"], [])
    return "\r\n".join(lines).encode("utf-8")


def _iana_row(dec: str, hexv: str, exd: str, exo: str, desc: list[str], ref: list[str]) -> list[str]:
    k = max(len(desc), len(ref))
    out = []
    for i in range(k):
        d = desc[i - (k - len(desc)) // 2] if 0 <= i - (k - len(desc)) // 2 < len(desc) else ""
        r = ref[i - (k - len(ref)) // 2] if 0 <= i - (k - len(ref)) // 2 < len(ref) else ""
        if i == (k - 1) // 2:
            out.append(f"{dec:<20}{hexv:<16}{exd:<14}{exo:<14}{d:<34}{r}".rstrip())
        else:
            out.append(f"{'':<64}{d:<34}{r}".rstrip())
    return out


def iana_text() -> bytes:
    rows: list[str] = [
        "Internet Assigned Numbers Authority",
        "",
        "                                   IEEE 802 Numbers",
        "",
        "Ethertypes",
        "",
        "Ethertype (decimal) Ethertype (hex) Exp. Ethernet Exp. Ethernet "
        "           Description                                 Reference",
        "                                      (decimal)      (octal)",
    ]
    rows += _iana_row(
        "0000-1500", "0000-05DC", "-", "-", ["Frobnicator Length Field", "Old Gizmo values."], ["[Gizmo Std 1]"]
    )
    rows += _iana_row(
        "512",
        "0200",
        "512",
        "1000",
        ["Formerly Gizmo PUP. Invalid as an", "Ethertype since 1983. Use 0x0A00."],
        ["[Boggs, D.,", "Gizmo Notes, 1979.]; [Sprocket]"],
    )
    rows += _iana_row(
        "513",
        "0201",
        "-",
        "-",
        ["Formerly Gizmo Addr", "Trans. Invalid as an Ethertype", "since 1983. Use 0x0A01."],
        ["[Sprocket]"],
    )
    rows += _iana_row("2570", "0A0A", "-", "-", ["Frobnicator Protocol (FP)"], ["[RFC 9999]"])
    rows += _iana_row("2571-2573", "0A0B-0A0D", "-", "-", ["Sprocket Block"], ["[Sprocket]"])
    rows += _iana_row("41197", "A0ED", "-", "-", ["Gizmo encapsulation"], ["[RFC 9998]"])
    rows += _iana_row(
        "47082",
        "B7EA",
        "-",
        "-",
        [
            "The Ethertype will be used to",
            "identify a Channel in which",
            "messages are carried as",
            "payload of Gizmo packets. When a",
            "packet tagged with it is seen,",
            "it is handed to the",
            "Sprocket unit for processing.",
        ],
        ["[RFC 9997]"],
    )
    rows += _iana_row("65280", "FF00", "-", "-", ["Gizmo private protocol.", "Not for general use."], ["[Sprocket]"])
    rows += ["", "Organizationally Unique Identifiers", "", "Registration Procedure(s)", "  not parsed here"]
    return "\n".join(rows).encode("utf-8")


IEEE = ieee_text()
IANA = iana_text()
ROBOTS_IANA = b"User-agent: *\nDisallow: /search/\n"


def sources() -> dict[str, Source]:
    """The real sources with the pins of the invented files."""
    bodies = {"ieee": IEEE, "iana": IANA}
    return {
        key: dataclasses.replace(spec, size=len(bodies[key]), sha256=hashlib.sha256(bodies[key]).hexdigest())
        for key, spec in SOURCES.items()
    }


class FakeTransport:
    """Serves the invented files and robots.txt, and records each call. `plan` maps a url to a canned `Response`."""

    def __init__(self, plan: Mapping[str, Response] | None = None, bodies: Mapping[str, bytes] | None = None) -> None:
        self.plan = dict(plan or {})
        self.bodies = {SOURCES["ieee"].url: IEEE, SOURCES["iana"].url: IANA, **(bodies or {})}
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, headers: Mapping[str, str]) -> Response:
        self.calls.append((url, dict(headers)))
        if url in self.plan:
            return self.plan[url]
        if url.endswith("/robots.txt"):
            return Response(404, {}, b"") if "ieee" in url else Response(200, {}, ROBOTS_IANA)
        if headers.get("If-None-Match") == '"v1"':
            return Response(304, {}, b"")
        return Response(200, {"etag": '"v1"', "last-modified": "Sat, 19 Dec 2099 21:00:59 GMT"}, self.bodies[url])
