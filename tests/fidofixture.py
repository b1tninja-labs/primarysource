# ruff: noqa: E501 - the pages are HTML as the Alliance writes it, one long line per element
"""Invented FIDO-shaped pages for the fido tests: a listing in the Alliance's table layout and Bikeshed-style
specification pages. Every word of body text is made up; only the markup (and the shapes of the code blocks an
implementer copies: a CDDL block, a CBOR diagnostic block, an annotated hex dump, a parameter table) follows the real
pages."""

from __future__ import annotations

BASE = "https://fidoalliance.org/specs"
ARCHIVE = "https://web.archive.org/web/20220621122647"

CDDL = """frob-params = {
    1: bstr,               ; widgetHash
    ? 2: tstr,             ; label
    3: [+ frob-opts],
}
frob-opts = &(
    plain: 0,
    fancy: 1,
)"""
DIAGNOSTIC = """{1: h’00112233445566778899AABBCCDDEEFF',
 2: "widget.example",
 3: [{"type": "frob", "alg": -7}]}"""
HEXDUMP = """A1                                  # map(1)
   01                               # unsigned(1)
   50                               # bytes(16)
      00112233445566778899AABBCCDDEEFF"""

_BIKESHED_HEAD = """<!doctype html><html lang="en"><head>
<meta content="text/html; charset=utf-8" http-equiv="Content-Type">
<title>{title}</title>
<style data-fill-with="stylesheet">/* styles */ body {{ color: black }}</style>
<script>var fixture = true;</script>
</head>"""


def page(title: str = "Widget Frobnication Protocol", version: str = "2.2") -> bytes:
    """A Bikeshed-style specification: head, title block, contents nav, then `<main>` with numbered headings."""
    body = f"""<body class="h-entry">
<div class="head"><h1 class="p-name no-ref" id="title">{title}</h1>
<h2 class="no-num no-toc no-ref" id="subtitle">Proposed Standard, 14 July 2025</h2></div>
<nav id="toc"><ol class="toc"><li><a href="#intro"><span class="secno">1. </span>Introduction</a></ol></nav>
<main>
<h2 class="heading settled" data-level="1" id="intro"><span class="secno">1. </span><span class="content">Introduction</span><a class="self-link" href="#intro"></a></h2>
<p>This invented protocol lets a gadget frobnicate a widget version {version}.</p>
<h2 class="heading settled" data-level="2" id="authenticator-api"><span class="secno">2. </span><span class="content">Gadget API</span><a class="self-link" href="#authenticator-api"></a></h2>
<p>The gadget answers the commands below.</p>
<h3 class="heading settled" data-level="2.1" id="frobnicateWidget"><span class="secno">2.1. </span><span class="content">frobnicateWidget (0x01)</span><a class="self-link" href="#frobnicateWidget"></a></h3>
<p>The host sends these parameters:</p>
<table>
 <thead><tr><th>Parameter name<th>Data type<th>Required?<th>Definition
 <tbody>
  <tr><td>widgetHash (0x01)<td>Byte String<td>Required<td>Hash of the widget.
  <tr><td>label (0x02)<td>Text String<td>Optional<td>A name for the widget, at most 32 bytes.
  <tr><td>options (0x03)<td>Array of frob-opts<td>Optional<td>Frobnication options.
</table>
<h4 class="heading settled" data-level="2.1.1" id="sctn-frob-alg"><span class="secno">2.1.1. </span><span class="content">Algorithm</span><a class="self-link" href="#sctn-frob-alg"></a></h4>
<p>The gadget MUST check the zebra setting before it frobnicates.</p>
<pre class="highlight"><span class="nf">CDDL</span>:
{_pre(CDDL)}</pre>
<pre class="example" id="example-1">{_pre(DIAGNOSTIC)}</pre>
<pre>{_pre(HEXDUMP)}</pre>
<h3 class="heading settled" data-level="2.2" id="unfrobnicateWidget"><span class="secno">2.2. </span><span class="content">unfrobnicateWidget (0x02)</span><a class="self-link" href="#unfrobnicateWidget"></a></h3>
<p>This command undoes the quokka operation.</p>
<h2 class="heading settled" data-level="A" id="appendix-examples"><span class="secno">A. </span><span class="content">Examples</span><a class="self-link" href="#appendix-examples"></a></h2>
<p>An appendix paragraph about marmots.</p>
</main>
<h2 class="no-num heading settled" id="references"><span class="content">References</span></h2>
<dl><dt id="biblio-quux">[QUUX]<dd>An invented bibliography entry about quux.</dl>
<h2 class="no-num heading settled" id="idl-index"><span class="content">IDL Index</span></h2>
<pre class="idl highlight def"><c- b>dictionary</c-> <c- g>FrobInput</c-> {{ <c- b>boolean</c-> <c- g>fancy</c->; }};</pre>
</body></html>"""
    return (_BIKESHED_HEAD.format(title=title) + body).encode("utf-8")


def _pre(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def listing() -> str:
    """The download page: a tablepress table per family, with the Alliance's quirks kept (a version label that does
    not match its link, a relative link, a link never closed, a zip, a README, a PDF-only entry, an archived U2F page)."""
    ctap = "fido-client-to-authenticator-protocol"
    return f"""<html><body><table id="tablepress-2" class="tablepress tablepress-id-2"><thead><tr class="row-1">
<th colspan="3" class="column-1">FIDO2 Specifications</th></tr></thead><tbody>
<tr><td class="column-1"><strong>WIDGET TO GADGET PROTOCOL (WGP)</strong> <br />
Invented description text.<br />
<p><strong>2.3.1 Working Draft: </strong><a href="{BASE}/fido-v2.3.1-wd-20260529/{ctap}-v2.3.1-wd-20260529.html">HTML</a> | <a href="{BASE}/fido-v2.3.1-wd-20260529/{ctap}-v2.3.1-wd-20260529.pdf">PDF</a><br />
<p><strong>2.2 Proposed Standard: </strong><a href="{BASE}/fido-v2.2-ps-20250714/{ctap}-v2.2-ps-20250714.html">HTML</a> | <a href="{BASE}/fido-v2.2-ps-20250714/{ctap}-v2.2-ps-20250714.pdf">PDF</a><br />
<p><strong>2.1 Proposed Standard: </strong><a href="{BASE}/fido-v2.1-ps-20210615/{ctap}-v2.1-ps-20210615.html">HTML</a><br />
<p><strong>2.1 Errata: </strong><a href="{BASE}/fido-v2.1-ps-20210615/{ctap}-v2.1-errata-20220621.html">HTML</a> | <a href="https://fidoalliance.org/wp-content/uploads/2025/05/errata-{ctap}-v2.1-errata-20220621.pdf">PDF</a><br />
</td><td></td><td></td></tr>
<tr><td class="column-1"><strong>W3C &#8211; Web Authentication</strong><br /><strong>Download: </strong><a href="https://www.w3.org/TR/webauthn/">HTML</a></td></tr>
</tbody></table>
<table id="tablepress-3" class="tablepress tablepress-id-3"><thead><tr><th colspan="3">UAF Specifications</th></tr></thead><tbody>
<tr><td class="column-1"><strong>FIDO UAF Complete Specifications</strong><br />
<strong>1.2 Proposed Standard: </strong><a href="{BASE}/fido-uaf-v1.2-ps-20201020/fido-uaf--v1.2-ps-20201020.zip">Files</a></td></tr>
<tr><td class="column-1"><strong>FIDO UAF Gizmo Registry</strong><br />
<strong>1.1 Proposed Standard: </strong><a href="{BASE}/fido-uaf-v1.1-ps-20170202/fido-registry-v1.1-ps-20170202.html">HTML</a> | <a href="{BASE}/fido-uaf-v1.1-ps-20170202/fido-registry-v1.1-ps-20170202.pdf">PDF</a></td></tr>
<tr><td class="column-1"><strong>FIDO UAF ERRATA</strong><br /><strong>1.1 Implementation Draft: </strong><a href="{BASE}/fido-uaf-v1.1-id-20170202/FIDO-UAF-Errata-UAF-v1.1-Specification.pdf">PDF</a></td></tr>
<tr><td class="column-1"><strong>FIDO UAF Android This document defines an invented assertion format. 1.2 Proposed Standard:</strong><br />
<strong>1.2 Proposed Standard: </strong><a href="{BASE}/fido-uaf-v1.2-ps-20201020/fido-uaf-apccbor-v1.2-ps-20201020.html">HTML</a></td></tr>
</tbody></table>
<table id="tablepress-4" class="tablepress tablepress-id-4"><thead><tr><th colspan="3">FIDO2 and UAF Common Files</th></tr></thead><tbody>
<tr><td class="column-1"><strong>FIDO Registry of Predefined Values</strong><br />
<strong>1.1 Proposed Standard: </strong><a href="/specs/fido-uaf-v1.1-ps-20170202/fido-uaf-reg-v1.1-ps-20170202.html">HTML</a> | <a href="/specs/fido-uaf-v1.1-ps-20170202/fido-uaf-reg-v1.1-ps-20170202.pdf">PDF</a><br />
<strong>2.3 Proposed Standard: </strong><a href="{BASE}/common-specs/fido-registry-v2.3-ps-20260105.html#sctn-top">HTML</a>
<td class="column-2"></td></tr>
</tbody></table>
<table id="tablepress-5" class="tablepress tablepress-id-5"><thead><tr><th colspan="3">U2F SPECIFICATIONS</th></tr></thead><tbody>
<tr><td class="column-1"><strong>FIDO U2F Gadget Overview</strong><br />
<strong>1.0 Proposed Standard: </strong><a href="{ARCHIVE}/{BASE}/fido-u2f-v1.0-ps-20141009/fido-u2f-overview-ps-20141009.html">HTML</a><br />
<strong>1.2 Proposed Standard: </strong><a href="{ARCHIVE}/{BASE}/fido-u2f-v1.0-ps-20141009/fido-u2f-overview-ps-20141009.pdf">PDF</a><br />
<strong>1.2 Proposed Standard: </strong><a href="{ARCHIVE}/{BASE}/fido-u2f-v1.2-ps-20170411/fido-u2f-overview-v1.2-ps-20170411.html">HTML</a><br />
<strong>Readme: </strong><a href="{BASE}/fido-u2f-v1.0-ps-20141009/fido-u2f-v1.0-ps-20141009-README.txt">TXT</a><br />
<a href="">Files</a></td></tr>
</tbody></table>
<table class="tablepress"><thead><tr><th>Specification</th></tr></thead><tbody><tr><td><strong>U2F 1.0</strong></td></tr></tbody></table>
</body></html>"""
