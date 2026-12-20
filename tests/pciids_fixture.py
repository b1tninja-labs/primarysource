"""An invented `pci.ids`, in the real file's shape, and a transport that serves it. No real entries.

Names are made up (`Gizmo Works`, `Frobnicator`) and the ids are from ranges nobody is claimed to own; the
structure (tab depth, two-word subsystem ids, class tags, comments between entries) is what the real file has.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path

from primarysource.pciids import importer
from primarysource.pciids.importer import Pin, Response

SAMPLE = (
    b"#\n"
    b"#\tList of PCI IDs\n"
    b"#\n"
    b"#\tVersion: 2099.01.02\n"
    b"#\tDate:    2099-01-02 03:04:05\n"
    b"#\n"
    b"\n"
    b"# Vendors, devices and subsystems.\n"
    b"0001  Gizmo Works\n"
    b"# a comment between entries\n"
    b"\t0002  Frobnicator 2000\n"
    b"\t\t0a0a 0003  Frobnicator 2000 on a Sprocket card\n"
    b"\t\t0001 0004  Frobnicator 2000 OEM\n"
    b"\t0003  Frobnicator Mini\n"
    b"0A0A  Sprocket Ltd.\n"
    b"\t0001  Sprocket bridge\n"
    b"\n"
    b"# List of known device classes, subclasses and programming interfaces\n"
    b"C 00  Unclassified device\n"
    b"C 06  Bridge\n"
    b"\t00  Host bridge\n"
    b"\t04  PCI bridge\n"
    b"\t\t00  Normal decode\n"
    b"\t\t01  Subtractive decode\n"
    b"C ff  Unassigned class\n"
)

DIGEST = hashlib.sha256(SAMPLE).hexdigest()
PIN = Pin(version="2099.01.02", date="2099-01-02 03:04:05", size=len(SAMPLE), sha256=DIGEST)


class FakeTransport:
    """Serves `body` for every source and records each call. `plan` may map a url to a canned `Response`."""

    def __init__(self, body: bytes = SAMPLE, plan: Mapping[str, Response] | None = None) -> None:
        self.body = body
        self.plan = dict(plan or {})
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, headers: Mapping[str, str]) -> Response:
        self.calls.append((url, dict(headers)))
        if url in self.plan:
            return self.plan[url]
        if headers.get("If-None-Match") == '"v1"':
            return Response(304, {}, b"")
        return Response(200, {"etag": '"v1"', "last-modified": "Fri, 02 Jan 2099 03:04:05 GMT"}, self.body)


def install(tmp: Path) -> Path:
    """Import SAMPLE into `tmp / 'pciids'` and return that directory."""
    base = tmp / "pciids"
    importer.import_pciids(base=base, transport=FakeTransport(), pin=PIN, sleep=lambda _s: None)
    return base
