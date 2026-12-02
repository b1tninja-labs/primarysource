"""Invented W3C-shaped pages and a fake W3C for the `w3c` collection's tests. Nothing here is W3C text: the
specifications, their sentences and their IDL are made up; only the markup follows what Bikeshed and ReSpec write
(heading numbers in a `secno` element, `id`s on headings or their sections, no `</head>` from Bikeshed, the Index
and References after `</main>`)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from primarysource.errors import LibError

BIKESHED = """<!doctype html><html lang="en">
 <head>
  <meta content="text/html; charset=utf-8" http-equiv="Content-Type">
  <title>Widget Messaging API - Level 2</title>
<style>
body { counter-reset: table; }
</style>
  <link href="https://example.invalid/widgets-2/" rel="canonical">
 <body class="h-entry">
  <div class="head">
   <p data-fill-with="logo"><a class="logo" href="https://www.w3.org/"><img alt="W3C" src="logo.png" width="72"></a></p>
   <h1>Widget Messaging API<br>Level 2</h1>
   <p id="w3c-state">W3C Recommendation, 25 August 2026</p>
  </div>
  <div data-fill-with="abstract">
   <h2 class="heading no-num" id="abstract"><span class="content">Abstract</span></h2>
   <p>This invented specification defines how gadgets hum.</p>
  </div>
  <nav data-fill-with="table-of-contents" id="toc">
   <h2 class="no-num" id="contents">Table of Contents</h2>
   <ol class="toc"><li><a href="#intro"><span class="secno">1</span> Introduction</a></ol>
  </nav>
  <main>
   <h2 class="heading settled" data-level="1" id="intro"><span class="secno">1. </span><span class="content">Introduction</span><a class="self-link" href="#intro"></a></h2>
   <p>The gadget attestation flow is described below. Gadgets hum quietly.</p>
   <h3 class="heading settled" data-level="1.1" id="terms"><span class="secno">1.1. </span><span class="content">Terms</span><a class="self-link" href="#terms"></a></h3>
   <p>A <dfn id="dfn-gadget">gadget</dfn> is a thing that hums.</p>
   <p>A sprocket is a part of a gadget.</p>
   <h2 class="heading settled" data-level="2" id="api"><span class="secno">2. </span><span class="content">The Widget interface</span><a class="self-link" href="#api"></a></h2>
   <pre class="def highlight idl">[Exposed=Window]
interface Widget {
    readonly attribute DOMString   name;
    Promise&lt;undefined&gt;           hum(optional HumOptions options = {});
};</pre>
   <h3 class="heading settled" data-level="2.1" id="sctn-hum"><span class="secno">2.1. </span><span class="content">The <code>hum()</code> method</span><a class="self-link" href="#sctn-hum"></a></h3>
   <p>The method makes the gadget hum for a number of seconds.</p>
   <pre class="cddl">hum-options = {
  ? seconds : uint,   ; how long
  ? pitch   : tstr,
}</pre>
   <h2 class="heading settled" data-level="A" id="examples"><span class="secno">A. </span><span class="content">Examples</span><a class="self-link" href="#examples"></a></h2>
   <p>Hum for two seconds.</p>
   <h3 class="heading settled" data-level="A.1" id="ex-one"><span class="secno">A.1. </span><span class="content">Quiet hum</span><a class="self-link" href="#ex-one"></a></h3>
   <p>Hum quietly, for the sprocket.</p>
   <h2 class="heading settled" id="changes"><span class="content">2024 changes</span><a class="self-link" href="#changes"></a></h2>
   <p>Everything changed.</p>
  </main>
  <h2 class="heading no-num settled" id="index"><span class="content">Index</span></h2>
  <ul class="index"><li><a href="#dfn-gadget">gadget</a><span>, in 1.1</span></ul>
  <h2 class="heading no-num settled" id="references"><span class="content">References</span></h2>
  <h3 class="heading no-num settled" id="normative"><span class="content">Normative References</span></h3>
  <dl>
   <dt id="biblio-humspec">[HUMSPEC]
   <dd>Invented Hum Specification. Nobody. 2001.
  </dl>
"""

RESPEC = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Gadget Registry</title>
<script src="https://example.invalid/respec.js"></script></head>
<body class="h-entry informative">
<div class="head"><h1 id="title" class="title">Gadget Registry</h1>
<p>W3C Group Note, 3 March 2025</p></div>
<section id="abstract"><h2>Abstract</h2><p>An invented registry of gadgets.</p></section>
<section id="sotd"><h2>Status of This Document</h2><p>Published as an invented note.</p></section>
<nav id="toc"><h2 class="introductory">Table of Contents</h2><ol><li><a href="#intro">1. Intro</a></ol></nav>
<section id="intro"><h2><bdi class="secno">1. </bdi>Introduction</h2>
<p>Gadgets are registered here.</p>
<section id="scope"><h3><bdi class="secno">1.1 </bdi>Scope</h3><p>Only humming gadgets.</p></section>
</section>
<section class="appendix" id="app"><h2><bdi class="secno">A. </bdi>Registry entries</h2>
<p>None yet.</p></section>
</body></html>
"""


def api_version(
    shortname: str, date: str, status: str, uri: str, title: str, errata: str | None = None
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "status": status,
        "uri": uri,
        "date": f"{date[:4]}-{date[4:6]}-{date[6:]}",
        "title": title,
        "shortlink": f"https://www.w3.org/TR/{shortname}/",
    }
    if errata:
        out["errata"] = errata
    return out


def spec_page(
    items: list[tuple[str, str, str, str, str]], *, page: int = 1, pages: int = 1, series_version: str = ""
) -> dict[str, Any]:
    """One page of `/specifications?embed=1`: (shortname, title, series, latest date, status label) per spec."""
    rows = []
    for name, title, series, latest, label in items:
        row: dict[str, Any] = {
            "shortname": name,
            "title": title,
            "shortlink": f"https://www.w3.org/TR/{name}/",
            "_links": {
                "self": {"href": f"https://api.w3.org/specifications/{name}"},
                "latest-version": {
                    "href": f"https://api.w3.org/specifications/{name}/versions/{latest}",
                    "title": label,
                },
                "series": {"href": f"https://api.w3.org/specification-series/{series}"},
            },
        }
        if series_version:
            row["series-version"] = series_version
        rows.append(row)
    return {"page": page, "pages": pages, "total": len(rows), "_embedded": {"specifications": rows}}


def series_page(current: dict[str, str], *, page: int = 1, pages: int = 1) -> dict[str, Any]:
    rows = [
        {
            "shortname": series,
            "name": series,
            "_links": {"current-specification": {"href": f"https://api.w3.org/specifications/{spec}"}},
        }
        for series, spec in current.items()
    ]
    return {"page": page, "pages": pages, "total": len(rows), "_embedded": {"specification-series": rows}}


class FakeW3C:
    """A transport over a dict of address -> body. A missing address is the `LibError` the real transport raises
    for an HTTP error. Every request is recorded."""

    def __init__(self) -> None:
        self.pages: dict[str, bytes] = {}
        self.requests: list[str] = []

    def put_json(self, url: str, payload: dict[str, Any]) -> None:
        self.pages[url] = json.dumps(payload).encode("utf-8")

    def put(self, url: str, body: str | bytes) -> None:
        self.pages[url] = body.encode("utf-8") if isinstance(body, str) else body

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.requests.append(url)
        if url not in self.pages:
            raise LibError(f"{url}: HTTP 404", "retry later")
        return self.pages[url]

    @property
    def transport(self) -> Callable[[str, int], bytes]:
        return self


API = "https://api.w3.org"
LISTING = f"{API}/specifications?embed=1&items=1000&page=1"
SERIES = f"{API}/specification-series?embed=1&items=1000&page=1"


def version_url(shortname: str, date: str) -> str:
    return f"{API}/specifications/{shortname}/versions/{date}"


MULTI_URI = "https://www.w3.org/TR/2011/REC-multi-20110607/"
MULTI_COVER = """<!DOCTYPE html><html><head><title>Multi Page Spec</title></head><body>
<h1>Multi Page Spec</h1>
<h2 id="abstract">Abstract</h2><p>An invented specification in three files.</p>
<h2 id="contents">Table of contents</h2>
<ul><li><a href="ch1.html">1 First</a><li><a href="ch2.html#top">2 Second</a><li><a href="ch3.html">3 Third</a>
<li><a href="../other/x.html">elsewhere</a><li><a href="https://example.invalid/y.html">away</a></ul>
</body></html>
"""
MULTI_CHAPTER = """<!DOCTYPE html><html><head><title>Chapter {n}</title></head><body>
<h1>Chapter {n}</h1>
<h2 id="c{n}">{n} Chapter {n}</h2><p>The gizmo of chapter {n} spins.</p>
<h3 id="c{n}-1">{n}.1 Part</h3><p>Sub text {n}.</p>
</body></html>
"""
