# `w3c`: the W3C Technical Reports

Recorded 2026-12-02, asked for by the owner: one collection for the whole body of W3C Technical Reports (about 1,700
specifications), not a hand-picked list, so that protocol work (WebAuthn first) cites the specification and not memory.
It records how to use it, what W3C's terms say as read, how the catalogue, versions, statuses and anchors work, what was
measured on real documents and what was not done.

```
primarysource w3c fetch                         # W3C's list of specifications, four requests
primarysource w3c list --status recommendation --search webauthn
primarysource w3c sync --only webauthn-3        # fetch, convert, index (two requests a document)
primarysource w3c sync --dry-run                # default: every Recommendation (318 on 2026-12-02), how long
primarysource w3c sync --only webauthn-3 --version 20260526   # a dated version
primarysource w3c search attestation --status recommendation
primarysource w3c read "w3c:webauthn-3§6.5.4"
primarysource w3c outline webauthn-3
primarysource mcp --collection w3c              # w3c_read, w3c_search, w3c_outline, w3c_cite, w3c_docs
```

`pip install "primarysource[w3c,mcp]"`: the extra adds nothing (standard library only); `mcp` serves.

## 1. Where the files go

```
$PRIMARYSOURCE_W3C_HOME            # one setting for the collection
$PRIMARYSOURCE_HOME/w3c            # otherwise
%LOCALAPPDATA%\primarysource\w3c   # the default
```

In it: `catalogue.json`, `install.json` (per shortname and date: label, status, dated address, sha256, size, warnings,
errata address), `versions/<shortname>/<date>.json` (the sections, which is what reading serves) and `index.sqlite`.
The fetched page itself is not kept. None of it is in this repository, a wheel or an image.

## 2. What W3C's terms say, read 2026-12-02

- **The API** (`https://www.w3.org/api/`): "public and doesn't require authentication", read-only, JSON, rate limit
  6000 requests per IP every 10 minutes. The fetcher makes one request a second, about 600 in ten minutes.
- **`robots.txt`** at www.w3.org has no `Crawl-delay` and does not disallow `/TR/` (it disallows `/TR/?`, which the
  collection never requests). The one for `api.w3.org` was not read; the API's own page invites automated use.
- **Document licence** (<https://www.w3.org/copyright/document-license/>, the 2023 version): copying and distributing
  the contents "in any medium for any purpose and without fee or royalty" is granted if every copy carries a link to
  the original document, the original copyright notice, and the status of the document. "No right to create
  modifications or derivatives of W3C documents is granted", except to facilitate implementation, in software and its
  documentation, with the licence's notice; "the publication of derivative works of this document for use as a
  technical specification is expressly prohibited". Code Components (Web IDL in sections marked as Web IDL, and code
  marked as examples) fall under the W3C Software License instead.

- **WHATWG** (`dom`, `html`, read 2026-12-02; and 22 more read 2026-12-03, all under `*.spec.whatwg.org`; the
  page footer of `encoding` and `console` says CC BY 4.0, BSD 3-Clause for code, and each host's `robots.txt` was read): `robots.txt` disallows only `/commit-snapshots/`, `/review-drafts/` and
  `/branch-snapshots/` (the same three on all seven); the specifications are CC BY 4.0 (code
  portions BSD 3-Clause), which asks for attribution and bars no derivative. The fetcher does not read `robots.txt`
  itself, so the collection keeps to the allowed paths by construction (see Living standards, section 3).

None forbids automated fetching, so the collection fetches. What it does about the licence:

- Text stays on the owner's disk, in the home, as a search aid for the owner: it is not republished, and the
  converted text is not offered as a technical specification.
- Every `cite:` line carries the dated address with the anchor, the document's status and date, and the licence's
  address, which is what the licence asks of a copy. The copyright notice itself is in the page and is not repeated per
  read; a person who republishes a passage adds it.
- There is no terms-acknowledgement gate (`docs/terms-gate.md`): the licence is a grant to everyone, not a click-through.
- This repository contains no W3C text: the tests use invented pages (`tests/w3cfixture.py`).

**Installing and fetching.** The collection is the `[w3c]` extra, which adds no dependency (`pip install
"primarysource[w3c,mcp]"`; in the container, `--build-arg EXTRAS=mcp,w3c`). Because nothing needs accepting, there is
no variable to set: a ref that names a catalogued document that is not imported fetches it first, the same fetch as
`w3c sync --only <name>` (a dated ref, `w3c:name@20260825`, fetches that version), and reads the catalogue first when
none has been fetched. `PRIMARYSOURCE_W3C_NETWORK=offline`, and any read-only process (`PRIMARYSOURCE_W3C_READONLY=1`),
turn this off; the read then fails as before and names the sync command. A fetch that fails says why, and only the
fetched document is added to the index. A dated ref to a Living Standard is never fetched. A search never fetches,
except `search --doc` naming a document that is not imported: it covers what is imported, and `w3c sync` (by default every Recommendation, about 1,700 documents at one request a second) fills the
library in bulk. `tests/test_w3c.py::test_reading_a_catalogued_document_that_is_not_imported_fetches_it_first`,
`::test_no_fetch_on_first_use_when_the_network_is_offline_or_the_process_is_read_only`.

## 3. How it works

**Catalogue** (`catalogue.py`). `GET https://api.w3.org/specifications?embed=1&items=1000&page=N` gives each
specification's shortname, title, series, series version and, as the `latest-version` link, its latest date and status
label; `/specification-series?embed=1` gives each series' current specification. Four requests in all, 1,723
specifications on 2026-12-02. The document id is the shortname, level included (`webauthn-3`, `css-text-3`;
shortnames can contain `+`, as `xhtml+voice` does). A bare series name (`webauthn`) is not a document: reading it
answers with the levels there are.

**Versions.** A specification has dated versions. The dated address (`/TR/2026/REC-webauthn-3-20260825/`) never changes
meaning; the shortname address always shows the latest. `sync` fetches the newest version the catalogue lists, or the one
`--version DATE` names, and keeps every version it has fetched. A ref without a date reads the newest imported version;
`w3c:webauthn-3@20260526§7.1` reads that one and says it is not the newest. The index holds only the newest version of
each document, so a search is not answered with two near-identical drafts of the same text.

**Status vocabulary** (`catalogue.STATUS_SLUGS`). W3C's own labels, as slugs: `first-public-working-draft`,
`working-draft`, `candidate-recommendation-snapshot`, `candidate-recommendation-draft`, `recommendation`, `note`,
`draft-note`, `statement`, `draft-registry` and `retired`; a label not in the table is slugged as it comes. These were
the ten labels in the API on 2026-12-02. The API's `Retired` covers what W3C's process calls superseded, obsolete or
rescinded, and the dated address of the retired version says which: `…/2023/SPSD-MathML-20230307/` is superseded.
`refine_status` reads that code (`SPSD` superseded, `OBSL` obsolete, `RSCND` rescinded); only `SPSD` was seen live, the
other two are mapped without having been seen, and an unlisted code leaves the status `retired`. Every read and search
line names the status, and a draft, a retired document, a version that is not the newest imported and a document whose
series has a newer level (`webauthn-3` in the `webauthn` series, whose current level is `webauthn-4`) each add a
`warning:` footer. A newer level is not a supersession: W3C says nothing like that, so the warning says only that there
is one.

**Sections and anchors** (`extract.py`). A page is read by the core HTML reader (`readers/html.py`), whole, with `<main>`
read as a plain `<div>`: Bikeshed puts the Index, References and IDL Index after `</main>`. A heading's number is read
from its text (`7.1`, `A.2`; `2024 changes` is a title, not a number). A section's `id` is its number when it has one
and its anchor when it has not (Abstract, Index, References), and its `anchor` is the heading's HTML `id`, the address
W3C's own links use and the one that survives renumbering. So `w3c:webauthn-3§6.5.4` and
`w3c:webauthn-3#sctn-generating-an-attestation-object` read the same section, and `§abstract` reads one with no number.
A bibliography entry (`<dt id>`) is a section nested under its heading. Reading a heading reads its subsections too,
each introduced by a `§<number> <title>` line; `¶n` counts blocks in that span.

**Code stays verbatim.** WebIDL, CDDL, ABNF and examples come out as fenced blocks with their line breaks and
alignment as written, which the tests pin with invented IDL and CDDL and the real corpus check confirmed on WebAuthn's
CDDL (`§6.5.4`) and WebIDL (`§5.4.7`).

**Search ranking.** BM25 over section title and body, then a status factor: a draft's score is multiplied by 0.8 and a retired or superseded document's by 0.5, so equal text lists a Recommendation first. A document with a higher level in its series that is also a Recommendation or Note, and imported, is multiplied by 0.9, so `webauthn-3` lists before `webauthn-1` and `webauthn-2`; a draft level does not demote the one below it, and levels 1 and 2 still tie. Measured 2026-12-02 on the full corpus (165,136 sections, a 709 MB index): 0.3 to 0.5 s per search from a cold CLI start. The factors are judgement, not measured against relevance judgements.

**Living standards.** W3C's dated Recommendation of `dom` and of `html` redirects into WHATWG's `/review-drafts/`, which
`robots.txt` there disallows, so those two are read from their living addresses (`importer.LIVING`:
`https://dom.spec.whatwg.org/`, `https://html.spec.whatwg.org/`) through a second fetcher that is allowed those two
hosts only, so that no W3C address can redirect into WHATWG. The version keeps W3C's date (`w3c:dom@20210928`) and
records `living`, the W3C status and the fetch time; its status is `whatwg-living-standard` and its text is what the
site served that day. Every `cite:` says "WHATWG Living Standard fetched <date>" and names CC BY 4.0 instead of the
W3C licence, and every read carries a warning that the standard changes without a new version and that W3C's
Recommendation is a different text. A living document is fetched once; `sync --force` takes a fresh copy.
Twenty-two more WHATWG standards (`catalogue.WHATWG_ONLY`: `fetch`, `url`, `infra`, `streams`, `mimesniff`, `webidl`,
`urlpattern`, `storage`, `xhr`, `console`, `quirks`, `compat`, `compression`, `cookiestore`, `fs`, `testutils`, `hid`,
`serial`, and `whatwg-encoding`, `whatwg-fullscreen`, `whatwg-notifications`, `whatwg-websockets`) are added to the catalogue when `fetch` writes it, dated by the day they were listed because a living
text has no version of its own; they take no request to W3C's API, and their record has no W3C status, so the read
warning does not mention a Recommendation. A later `fetch` and `sync` makes a new dated version beside the old one. `html-markup`
stays refused: its 2013 Note now redirects to the HTML Standard, which is another document. The HTML Standard is one
16 MB page, so the converter's text ceiling is raised for it (`readers.html.Profile.max_chars`, 12,000,000), and MDN's
browser-support boxes (`mdn-anno`) are dropped as page furniture.

**Refs.** `w3c:<doc>[@YYYYMMDD][§<number-or-anchor> | #<anchor>][¶n]`. An id or anchor with a space, `%`, `#`, `§`, `¶`,
`:` or `@` is percent-encoded. `next:` is a ref with the date pinned.

**`cl.section_anchor`.** `model.Section` gained an optional `anchor` (default empty), and this collection is its first
user: `id` is what a ref names, `anchor` is where the section lives in the source document, and for W3C they differ
whenever a heading is numbered. It is the right home for a source address that is not a ref. The core FTS5 index now
stores it (`sections.anchor`, an optional column): a search hit carries `anchor`, and a `w3c_search` line shows it after
the title (` #sctn-none-attestation`) when it differs from the section id. The schema version did not change: an index
without the column still opens for reading (its hits have an empty anchor) and gains the column from the next
writer. Measured on the branch this came from: the real
`w3c` index was rebuilt (`primarysource w3c index`) and 161,822 of its 166,855 sections carry an anchor. A ref's
`#anchor` is still resolved from the stored version, which holds the section map, not from the index.

**A fix in the core HTML reader.** Bikeshed writes no `</head>`, which HTML allows, so the converter's head skip never
ended and every Bikeshed page (WebAuthn, most CSS and many others) read as empty. `<body>` now ends it
(`tests/test_readers_html_structure.py::test_a_head_with_no_end_tag_ends_at_the_body`). The change is to
`readers/html.py` for every collection that uses it.

## 4. Measured on real documents, 2026-12-02

- Catalogue: 1,723 listed, 1,723 kept (the first run kept 1,718: five shortnames with a `+` were refused by a pattern
  written without knowing they exist; the pattern was widened and a test added). Statuses: 530 note, 335 retired, 318
  recommendation, 264 working-draft, 118 draft-note, 68 candidate-recommendation-draft, 54
  first-public-working-draft, 25 candidate-recommendation-snapshot, 8 draft-registry, 3 statement.
- Documents fetched, nothing else: `webauthn-1` (2019-03-04), `webauthn-2` (2021-04-08), `webauthn-3` (2026-08-25),
  each a Recommendation, 205, 240 and 305 sections, 750 indexed. Their series' current level is `webauthn-4`, a First
  Public Working Draft dated 2026-09-15, so each read carries the newer-level warning. `webauthn-2` has an errata page,
  which its reads name.
- Search "attestation" returned `webauthn-3§6.5 Attestation`, `§6.5.3 Attestation Types` and the same sections of
  Level 1 and 2; `w3c:webauthn-3§6.5.4` (Generating an Attestation Object) reads with its CDDL verbatim and cites
  `https://www.w3.org/TR/2026/REC-webauthn-3-20260825/#sctn-generating-an-attestation-object`.
- `sync` of every Recommendation (318), run twice (the second with `--force`, after two reader fixes): 316 imported,
  32,987 sections indexed. `dom` and `html` were refused then: their dated version redirects to `*.spec.whatwg.org`, outside
  the two allowed hosts; they are read from the living addresses now (section 3, last bullet below). `css-fonts-3` first failed because its page has neither `</head>` nor `<body>`; fixed. Five
  documents first came out with only 4 sections (`CSS2`, `SMIL2`, `SMIL3`, `wai-aria`, `UAAG10`): multi-page
  specifications whose dated address is a cover. A cover with at most 8 sections of its own that links at least 3 sibling
  `.html` pages is now followed page by page (up to 300), each section remembering its page so a citation names it:
  `CSS2` 838 sections, `SMIL2` 690, `SMIL3` 1,894, `UAAG10` 594. `wai-aria` stays at 4: its dated address is a short
  stub, not a cover. Sections of different pages that share a number are suffixed and warned about. 19 documents
  carry repeated-heading warnings (suffixed ids) and 8 pages were read as windows-1252. Quality beyond WebAuthn and
  CSS2 was not sampled.
- A sample of every stored document (a script over `install.json` and the extractions, not a test) after a third
  `sync --force`: 44,649 sections in 316 documents. It found and led to three fixes: documents with no section numbers
  fell from 131 to 6 (the number rule now takes `2 Introduction`), documents with no anchors on over 10% of sections from
  165 to 46 (old pages write `<h2><a name=x/>1 Intro</h2>`, now read), and the longest block from 110,000 characters to
  under 16,000 (long fences and tables are cut at line ends, each part a fence or a table with its header). A
  fourth pass reads an `<a name>` placed after the number in a heading (`<h3>1.1 <a name=x>Title</a></h3>`), which took
  the 46 documents lacking anchors down to 38 and made `CSS2` whole. What is left: 38 documents, mostly pre-2010, anchor
  their headings some other way or not at all, so those sections have a number and no anchor (`§1.1` works, `#x` does
  not); the cause was not examined for each; `wai-aria` is a stub; `ldp` has many empty sections because it writes each
  requirement as a heading. `[image: alt]` blocks are the pages' alt text. Text read for quality was WebAuthn, CSS2 and
  a handful of the rest; the sample measures structure, not wording.
- Unanchored sections, after `sync --all`: 280 documents re-synced with two more heading habits read. An anchor
  placed just before a heading (`<a name=x></a><h2>`, as the RIF, OWL 2 and XForms specifications write it) becomes the
  heading's id, and an icon image inside a heading (ITS's "back to contents") no longer becomes part of its title.
  Sections with no anchor are now 5,033 of 165,240 (the count before was not taken); 1,330 of them have a number. The 39 documents that still have numbered but
  unanchored sections (`XFDL`, `ice`, `CCPP-ra`, the `voice-*` requirements) were checked in the live pages for the
  first two and write plain `<H2>1 Title</H2>` with no anchor anywhere: there is nothing to address, so `§1.1` is the
  only ref. All 40 were then fetched and their headings read: all but `xmldsig-core` write plain headings with no anchor near them (eight have no anchors in the page at all), and `xmldsig-core` was a matching bug (its heading holds `<code>`, which the converter writes as backticks), now fixed. `acdi` and `CCPP-ra` anchor only some headings.
- `sync --all` (1,723 specifications, 2026-12-02, about 50 minutes): 1,720 imported, 165,136 sections indexed, 3
  refused (`dom`, `html`, `html-markup`: their versions redirect to `*.spec.whatwg.org`; `dom` and `html` are read as living standards since, section 3). It found three more defects, all
  fixed: 22 old versions have dated addresses outside `/TR/` (`/1998/10/WD-…`), which the address check rejected; a
  ReSpec page with one `<article>` or `role="main"` was read as only that fragment (`findtext`), so every W3C page is now
  read whole; and a page with no headings at all (an Internet-Draft in HTML, `charset-harmful`) is now one section
  of its text. Documents that could have been truncated by the second defect were picked by a low text-to-size ratio or
  a handful of sections and re-fetched (158); most were genuine stubs and did not change, but a document the ratio did
  not flag could still be affected.
- Two audits of the five new documents (2026-12-03) found three defects, now fixed and the seven WHATWG documents
  re-fetched: a `dl.switch` term inside an algorithm step sat at the margin instead of under its step (core reader);
  `<sup>` exponents were flattened (`2<sup>128</sup>` read as 2128); and notes, warnings and examples, whose label the page's
  CSS draws, read as ordinary requirements (the label is now written in, `prepare_marks`). The last two apply to every
  document on its next sync; the other 1,720 were not re-fetched. Left as known: a `<pre>` in a table cell keeps a
  literal `<br>`, and a table cell of several blocks (`url` §1.1's validation errors) becomes one run-on string.
- Three audits of the seventeen (2026-12-03) found: a "Note:" label wrongly written on `div.domintro.note` boxes (20
  sections of `fs`; now "For web developers (non-normative)", the text the page's CSS draws), subscripts and
  `<sup>` of a variable run into the text (`m<sub>I</sub>` read mI; now `m_I`, `2^(bitLength − 1)`), and a code block in a
  list item at the margin instead of under its item (core reader, fixed). All three fixes reach a document on its next sync.
  Left as known, with the section they were seen in: table `colspan` is not expanded (`whatwg-encoding` §5); a paragraph
  after a `dl.switch` is not told apart from the last case (`whatwg-encoding` §8.1.1); relative links in the title block
  and `ipr` (`commit-snapshots/...`) stay relative; a `<dt id>` that ends a list starts a false section
  (`storage` §3, a rule added for sentence-length terms); `<code> <a>` in a heading keeps a space inside the backticks
  (`compat` §3.4.6).
- Seventeen more WHATWG standards (2026-12-03), every section anchored, 168,413 sections in the index: `webidl` 265,
  `urlpattern` 39, `storage` 35, `xhr` 59, `console` 48, `quirks` 57, `compat` 100, `compression` 29, `cookiestore` 61,
  `fs` 47, `testutils` 18, `hid` 60, `serial` 54, `whatwg-encoding` 84, `whatwg-fullscreen` 31,
  `whatwg-notifications` 44, `whatwg-websockets` 31. W3C lists `encoding`, `fullscreen`, `notifications` and
  `websockets` only as stale 2014-2021 drafts under those shortnames, so the living text of each is `whatwg-<name>`
  and the draft stays as it was. Not added: `bluetooth` and `usb` (an empty `robots.txt` and a different page
  template, a decision for the owner) and `nfc` (a stub).
- `fetch`, `url`, `infra`, `streams`, `mimesniff` as WHATWG-only living standards (2026-12-03): 144, 69, 70, 156 and 56
  sections, every one with an anchor; the index then held 167,350 sections. Search for "host parser" lists `url§3`,
  and `cite w3c:fetch§4.1` gives `https://fetch.spec.whatwg.org/#main-fetch` with the CC BY 4.0 licence.
- `dom` and `html` as living standards (2026-12-03 UTC, after the change): `dom` 119 sections, 541,986 characters; `html`
  1,496 sections, 6,213,952 characters, read to its last section ("Intellectual property rights") and 0 MDN boxes left
  (the first run, at the old 4,000,000 character ceiling, would have cut it); search for "MutationObserver mutation
  records" lists `dom§4.3.1` first, and "popover attribute light dismiss" lists `html§6.12.2`.
- Four read-only audits by separate reviewers, 2026-12-03, each on its own slice, checking against the live pages
  before calling a defect ours:
  - 30 documents from before 2005 (89 sections read, 7 live pages fetched), 30 documents from 2015 on (about 95
    sections, 8 live pages), about 85 searches, reads and cites as a WebAuthn implementer would run them, and the 76
    documents read through the windows-1252 fallback (all fetched).
  - **Fixed** (`tests/test_w3c.py`): a syntax box written `<p><code>line<br>line</code></p>` (XSLT 1.1, VML) lost its
    line breaks; the Previous/Next/Top table of a multi-page specification stayed inside every section; a `<pre>`
    that starts and ends with a line break kept blank first and last lines; ReSpec's "WebIDL" label was glued to the
    first line of an interface and the `↵` backlink was left after issues; an algorithm step or long definition whose
    `<dt id>` is a whole sentence became a section with that sentence as its title (now a title of 90 characters at
    most, the sentence as the first block); bibliography entries (`biblio-`, `bib-`) outranked the document they cite;
    an unknown `--status` was answered "no matches" (now the valid slugs are listed); an unknown name printed all 1,700
    imported names (now a count and close matches), and `7.1` as a document is explained; `html-markup` and a dated
    ref to a living standard no longer end in a `run: sync` that cannot apply; `docs` and `outline` show a living
    standard's fetch date, not W3C's date for the Recommendation.
  - **Not a defect of ours**: `Beno&Atilde;&reg;t` and similar are in W3C's own source; U+FFFD in `css-syntax-3` and
    `international-specs` is the text discussing it. No document is misread by the windows-1252 fallback (66 declare
    ISO-8859-1, 7 UTF-8 falsely, none Shift_JIS or similar), and reading the declared charset would make five worse,
    because Python's `iso-8859-1` turns bytes 0x80 to 0x9F into control characters.
  - **Left as they are**, with the reason: the core reader does not expand a `rowspan` (a cell shifts left in
    `css-text-4` 6.3.1), drops a `<br>` inside a table cell (`vocab-ssn-2017`), writes a link inside a code span as
    literal Markdown (`IndexedDB-3`), and puts a `[image]` placeholder (or its alt text) in the text, several together
    when images are adjacent; a ReSpec tabbed example whose Turtle tab is bare text in a `<div>` (`shacl12-sparql`)
    and a stray line break in one `<pre>` grammar (`sparql12-update` 3.1.3) read wrongly. These live in the shared
    reader and a fix would change every collection that uses it. Title blocks ("This version / Editors /
    copyright") and "Status of this document" stay as sections, as does the page's own licence notice.
  - **Judgement, not defects**: a draft is demoted by 0.8, so CSP2 can list above CSP3 for a query about a header both
    define, and `secure-contexts` (a Candidate Recommendation Draft) lists below documents that repeat its terms;
    words joined by dots (`crypto.subtle.digest`) are searched as a phrase, so a section that writes
    `SubtleCrypto.digest()` does not match; and a `read` cut by `--max-tokens` cites the whole section on its first
    page while its `span:` hash covers only the part read (the paging is the core's, `primarysource/cursor.py`).
- Re-fetched in full after those fixes (2026-12-02): 1,722 documents imported, 166,855 sections indexed, 5,000 of them
  with no anchor, and 40 documents with no anchor in any section. One document was refused on purpose (`html-markup`).
- Not verified: the wording of documents beyond WebAuthn, CSS2 and the 60 that the audits above sampled (structure was
  sampled for all, text only for those); pages that hit the converter's 4,000,000 character ceiling (none was reported, which is not proof).

**End-to-end test, 2026-12-13.** A separate reviewer used the command line and the MCP tools on the whole corpus. Fixed:
`search --doc` and `--status` filtered the best 500 hits of the whole corpus, so a word a document holds hundreds of times
could give "no matches" (the documents are now chosen before ranking, `index.search(doc_ids=)`); "newer level" named a
lower one (`core-aam-1.2` pointed at `core-aam-1.1`; the series' current specification counts only when its level is
higher); `docs --catalogue` showed W3C's coarse status and "imported" for a date not held; `--max-tokens 0` raised a
traceback; a `--start` past the last hit printed an empty line; `list --status` took any word. The same round turned on the
reader's `cell_breaks`, resolved relative links against the address read, trimmed code spans in heading titles, and gave
a section more weight when its document and heading titles hold the query's words.
Search was still the weak part after that round (7 of 12 developer questions in the top five), so a second reviewer
measured candidate changes on 56 questions, tuning on 31 and holding 25 out, with the expected sections fixed by reading
them first. Adopted: sections holding only some of the words are ranked beside those holding all, each scored by the share
it holds (`Ranking.blend`; `relaxed` then means the page has such a section), and a document the others cite counts for
more. Snippets are now made only for the page shown.

| | top 1 | top 5 | MRR |
|---|---|---|---|
| tuned on, before | 0.48 | 0.55 | 0.515 |
| tuned on, after | 0.61 | 0.77 | 0.693 |
| held out, before | 0.28 | 0.56 | 0.408 |
| held out, after | 0.52 | 0.88 | 0.669 |

The questions and answers were written by the model that measured them and 25 is a small sample. Known to be worse:
"container queries" moved from 1st to 3rd behind the HTML Standard, and "css specificity calculation" fell out of the
first fifty. Median query time on the machine used was 113 ms (held out) and 152 ms (tuned on).

Those figures were taken before the popups below were removed from the index. Run again afterwards on the same
questions: tuned on 0.68 / 0.81 / 0.732, held out 0.44 / 0.88 / 0.623, median 159 to 200 ms.

The corpus comparison for this round also found that the "Referenced in" popups of Bikeshed (`<aside>`) and ReSpec
(`<div>`) pages had been stored as the body of the last section of each page. They are dropped; after re-fetching the
affected documents the corpus holds 257 million characters where it had 488 million, with the same documents, and fewer
sections only in three that W3C had republished.

## 5. Not covered

- **Terms and definitions** are not sections of their own. A `#id` that is not a heading but that something in the
  page links to (a `<dfn id>` such as `#authenticator`) reads the section that holds it, whole: it cannot narrow to
  the definition's paragraph, and its `cite:` names the section's anchor. An id nothing links to is refused. The map
  is stored when a version is fetched, so versions fetched before it existed need `sync --force` to gain it.
- **`html-markup`** is refused: its 2013 Note redirects to the living HTML Standard, a different document. `dom`
  and `html` are read as living standards (section 3), with these limits: the text is what the site served on the
  fetch date, there is no dated copy to cite (the dated snapshots are under `/review-drafts/`, which `robots.txt`
  disallows), and a fetched copy is not refreshed unless `sync --force` is run. The reasoning that led here, read on
  2026-12-02: `robots.txt` on
  `dom.spec.whatwg.org` and `html.spec.whatwg.org` disallows only `/commit-snapshots/`, `/review-drafts/` and
  `/branch-snapshots/`, and the specifications are CC BY 4.0 (code portions BSD 3-Clause), so fetching is not
  forbidden.
- **Editor's drafts** (`w3c.github.io`), other hosts and the W3C wiki are not fetched; only dated TR versions.
- **Non-HTML versions.** An old Technical Report that is PDF or plain text has no headings to cut; `sync` is meant to
  report it `failed` (no test builds one).
- **Images and figures** are dropped by the converter, and the count is not reported.
- **The index stores no anchor**; see above.

**Windows API header.** Microsoft's `webauthn.h` (the platform API that implements these specifications on Windows) is not here; it is a header of the Windows SDK, read by `sdkheaders` (`sdkheaders:webauthn.h`). See `docs/winheaders.md`.
