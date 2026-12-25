# IEEE collections: `posix` and `ieee802`

Two collections in one subpackage, `primarysource/ieee/`. `posix` has its own extra, `[posix]`, which adds no
dependency; `ieee802` needs `[ieee]` (`pypdf`, to import PDFs), the umbrella for both:

```
pip install "primarysource[posix]"             # or "primarysource[ieee]" for posix and ieee802
primarysource posix import susv5.tgz          # your own download, see section 4 (also builds the search index)
primarysource posix search "sprocket gasket"   # ranked sections; `primarysource posix index` rebuilds the index
primarysource mcp --collection posix            # tools posix_read, posix_outline, posix_search, posix_grep, posix_pages, posix_info, posix_cite
primarysource ieee802 import file.pdf 802.1Q-2022   # a PDF you downloaded yourself (sections 4 and 9b)
primarysource ieee802 download --family 802.3        # or download 802.1Q-2022: your account fetches (section 9e)
primarysource mcp --collection ieee802          # tools ieee802_read, ieee802_outline, ieee802_search, ieee802_cite, ieee802_docs
primarysource mcp --collection auto             # every collection that has local data (section 9)
```

**`fetch` asks your own browser to open a page; signing in, accepting terms and downloading are yours.**
`ieee802 download` is the one command that signs in to IEEE, with your own account (section 9e), and it has
been tried live on 2026-12-14: it fetched a real GET PDF (2,596,944 bytes of `8021X-2020.pdf`, matching the
browser's copy). Everything else has been exercised on invented PDFs only.

The repository holds **no IEEE or Open Group text**: only code, the catalogue (designations, titles, URLs, sizes
and sha256 digests) and invented test pages. Text you import lives under `$PRIMARYSOURCE_HOME/posix/` and
`$PRIMARYSOURCE_HOME/ieee802/`, for your personal use.

## 1. What the collections cover

| Collection | Covers | Source | Unit of `¶n` |
|---|---|---|---|
| `posix` | IEEE Std 1003.1-2024 | the free HTML edition from The Open Group | block |
| `ieee802` | IEEE 802 standards | PDFs from the IEEE GET Program | sentence |

**POSIX is one edition with three designations.** The same text is published as:
- IEEE Std 1003.1-2024;
- The Open Group Base Specifications Issue 8;
- ISO/IEC/IEEE 9945: the second edition is 9945:2026 (replacing the 2009 first edition). IEEE's own page for
  1003.1-2024 (standards.ieee.org, read 2026-11-13) lists the ISO/IEC/IEEE 9945 standard with the same Issue 8
  title. The 2026 year and the March 2026 date come from search-result snippets only (iso.org answered HTTP 403
  to an automated fetch), so they are not verified from the primary page. The ISO edition is sold and is not
  imported here.

The catalogue's `posix_family` block (`catalogue.POSIX_FAMILY`) records metadata for 17 standards of the 1003.x family:
designation, title, status, publication date, supersedes / superseded-by and source URL as IEEE prints them
(read 2026-11-13, through a page summariser), no text. A field the page did not state is listed in `not_stated`
and left empty, not filled from elsewhere.

IEEE publishes the 2024 edition as "IEEE/Open Group Standard for Information Technology--Portable Operating
System Interface (POSIX) Base Specifications, Issue 8", designation IEEE 1003.1-2024, an Active Standard
published 2024-06-14 (standards.ieee.org, read 2026-11-13). A cite names IEEE first, then Issue 8, because the
IEEE designation is the one the standard is published under. The edition id `posix-2024` is the year of
IEEE Std 1003.1-2024; an earlier edition (`posix-2017`) is not catalogued and is refused as not imported.

The collection holds the HTML edition: four volumes, XBD (`basedefs/`), XSH (`functions/`), XCU (`utilities/`)
and XRAT (`xrat/`), plus front matter, index and help pages.

**IEEE 802**: selected standards are free through the IEEE GET Program (section 10). The bundled catalogue lists
eight editions: 802.1Q-2022 and 802.3-2022 (read 2026-11-12), and 802.2-1998,
802.1AB-2016, 802.1AB-2026, 802.1X-2020, 802.1AX-2020 and 802.11-2024 (read 2026-12-05). The GET listing itself
(ieeexplore.ieee.org) answered HTTP 418 to an automated fetch, so more entries need a person to read it.

**Out of reach:** paid standards. IEEE 754, 1588 and 1284 are sold, not in the GET Program as far as the
searches showed; ISO/IEC/IEEE 9945 is sold too. Nothing here buys, borrows or works around that.

**Why two collections and not one.** Licence, placement and pin are per collection (PLAN.md §5.4, §5.8), and
the two publishers' terms differ: The Open Group's terms for POSIX, IEEE's GET terms for 802.

## 2. Licence and terms

**POSIX.** The Open Group's terms page, read 2026-11-12: <https://pubs.opengroup.org/onlinepubs/terms.htm>.
In summary:
- the Base Specifications / IEEE Std 1003.1 are a joint work, and both The Open Group and the IEEE hold
  copyright;
- you may read them and download them for personal use, "provided you have given your name and email
  address";
- you may not amend, copy, reprint, sell or otherwise re-use them without permission from both holders;
- the hard copy is authoritative.

The download page (<https://pubs.opengroup.org/onlinepubs/9799919799/download/>, read 2026-11-12) offers the
archives "for local installation and personal use only". It says that downloading implies agreement with those
terms. It presents no form.

**IEEE 802 (GET Program).** <https://standards.ieee.org/products-programs/ieee-get-program/>, read 2026-11-12:
- you must accept IEEE's Terms and Conditions of Use before the PDF is available;
- the documents are not in the public domain;
- IEEE is the sole copyright holder.

The terms page itself (<https://ieeexplore.ieee.org/Xplorehelp/overview-of-ieee-xplore/get-program-terms-of-use>)
answered HTTP 418 to an automated fetch, so its copy and automation limits are **unverified**. Read them
yourself before importing.

## 3. Placement and the catalogue

Both collections are **volume, never image**. Neither text may be baked into a container image or shipped in a
wheel. A shared server reads it from a mounted volume that holds your own import.

`primarysource/ieee/catalogue.json` is package data. For each collection it records:
- the licence id: `LicenseRef-OpenGroup-IEEE-personal-use` or `LicenseRef-IEEE-GET-Program`;
- the placement (`volume`);
- the terms URL, the date it was read, and a summary.

For each edition it records the designations, title, publisher, edition date, page URL and source URL, plus the
expected archive name, its size and its sha256; no 802 entry has a digest pinned. It also holds the 1003.x family
metadata (section 1) and the 802 working groups (section 8b). The GET Program listing you capture yourself is a
separate file in your home (section 9c). `catalogue.py` exposes the pins as module constants (`POSIX_2024`,
`POSIX_TERMS`, `IEEE802_TERMS`), so the core's manifest can lift them (section 8).

## 4. How you obtain and import each document

Nothing in this package downloads a document, signs in or sends a request to IEEE or The Open Group. Giving a
name and email address, logging in, or accepting terms is your act, never the tool's.

**POSIX.** Download `susv5.tgz` (the gzip tar) from the download page above, under its terms, then run:

```
primarysource posix import path/to/susv5.tgz
```

The import:
1. checks the file's sha256 against the pin
   (`11c7ee3e98febe3d58d03a02885d0fab9a3564d06a9b02742d9d138ae341a957`, 4,962,222 bytes) and refuses on a
   mismatch. The error names the cause and says where to download again. Only the `.tgz` is pinned: the
   `.zip`, `.tar` and `.tar.bz2` downloads hash differently and are refused;
2. streams the tarball (`tarfile` mode `r|gz`, no seeking, no `extractall`) and writes only the HTML pages
   under `susv5-html/`. It skips symlinks, images, scripts and stylesheets;
3. refuses the whole import, leaving nothing installed, on any of:
   - a member with an absolute, `..`, backslash or drive-letter path;
   - a page over 4 MB;
   - more than 10,000 members;
   - more than 200 MB of pages;
   - an archive over 64 MB;
4. writes into a staging directory, then renames it to `$PRIMARYSOURCE_HOME/posix/posix-2024/` with an
   `install.json` record. A reader sees the old edition or the new one, never half of one.

**IEEE 802.** Obtain the PDF yourself through the GET Program, then run:

```
primarysource ieee802 import file.pdf 802.1Q-2022
```

`IEEE Std 802.1Q-2022` is accepted as the designation too. The terms variable must be set (section 9). The import:
- refuses a malformed designation (any well-formed one is accepted, section 8b), a file that does not start with
  `%PDF-` or is over 300,000,000 bytes, and an encrypted PDF. It never decrypts;
- needs `pypdf`, from the `[ieee]` extra. Without it, the error names `pip install "primarysource[ieee]"`;
- refuses a PDF that would give nothing to search: one with no text apart from repeated headers and footers (a
  scan has no text layer; this collection does no OCR), or one with neither bookmarks nor numbered headings. A
  refused import writes nothing, so an earlier import of the same standard stays;
- stores the bookmarks (with clause numbers) and the page text under `$PRIMARYSOURCE_HOME/ieee802/<designation>/`,
  and the clauses cut from them in `cut.json` beside them;
- rebuilds the search index.

A PDF with text but no bookmarks is cut at its numbered headings, and reads and outlines carry a `warning:` saying
so. That is less exact than bookmarks: a heading that is not recognised (an `Annex A` title line, for one) leaves
its text in the clause before it.

Cutting a large standard takes seconds, so `cut.json` keeps the result. It is used only while `install.json`, the
cutting code and the Python version are the ones it was made from. Missing, stale or damaged, it is made again on
the next read; where the home cannot be written (a read-only volume), every process cuts for itself.

No 802 digest is pinned, so each import records the file's sha256 in `install.json` and compares it with nothing:
importing another file under the same designation replaces the earlier one.

## 5. Ref grammar and unit

Both use the core's `RefGrammar` (`<doc>§<section>[#anchor][¶n]`; `::` is the ASCII spelling of `§`).

**posix**:
- `posix-2024§functions/open` is a whole page;
- `posix-2024§functions/open#tag_17_372_03` is the section under one heading;
- `posix-2024§functions/open#tag_17_372_03¶2` is one block of that section.

The parts:
- The document is the edition, `posix-[0-9]{4}`.
- `§` names a page by its path without `.html`: `functions/open`, `utilities/pax`, `basedefs/stdio.h`,
  `basedefs/V1_chap03`. `utilities/[` is the one page whose name starts with `[`.
- `#` names an HTML anchor on that page: The Open Group's own `tag_…` ids, which are stable within an edition.
  An id that sits just before a heading (`#open` on `functions/open`) finds that heading.
- A bare `functions/open#tag_17_372_03` reads the 2024 edition.

**Unit: block.** A block is what the HTML converter emits: a paragraph, a list item, a code block, a table or a
definition term. `¶n` counts blocks:
- with an anchor: the blocks under that heading, the heading itself excluded and its subsections included;
- with a page only: every block of the page, headings included.

The HTML has real paragraphs, but it also has lists, tables and code, so block is the honest unit.

**ieee802**: `802.1Q-2022§5.4¶2`.
- The document is the standard by number and year: `802E?(\.[0-9]+[A-Za-z]*)*-[0-9]{4}`, as in `802.1Q-2022`,
  `802.15.4-2020`, `802.3bz-2016` and `802E-2020`.
- `§` is a dotted clause or annex: `5.4`, `A.1`, `31B.1`. A second clause with the same number gets a suffix and
  is addressed as an anchor, `#5-1`.
- **Unit: sentence.** `¶n` is the nth sentence of the clause's extracted text, because a PDF yields sentences,
  not paragraphs. The text is the clause's own: from its bookmark's heading to the next bookmark's, so its
  subclauses are separate refs. A bookmark with no clause number (`Bibliography`) is addressed by anchor,
  `802.1Q-2022#bibliography`; `ieee802_outline` lists every ref.

## 6. Reading

- **posix**:
  - `posix_outline(page)`: the page's headings, each with its ref.
  - `posix_read(ref, max_tokens)`: text paged by the core's `budget.page`. The core's footer follows
    (`cite:`, `unit:`, `span:`, and when there is more `next:`, a ref to pass back).
  - `posix_search(query, limit, start)`: the sections that best answer a question, from the core FTS5 index
    (`primarysource/ieee/posix_index.py`). One core document per page, one section per heading keyed by its
    anchor, indexed with the blocks it owns (not its subsections'); a heading word weighs four times a body word,
    words are stemmed, and every word is required before any is relaxed (`relaxed:` says so). A hit is
    `posix-2024§page#anchor¶n` (`¶n` is the block holding most of the query's words, left off when only the
    heading matched), then the page title, heading and a snippet; `next: start=N` pages. The index is
    `$PRIMARYSOURCE_HOME/posix/posix-2024.sqlite`, built at the end of `posix import` or by `posix index`. It is
    stale when the edition's `install.json` changed (a re-import) and then refused, with `action: primarysource
    posix index`; a missing index says the same. Nothing matching is `nothing matches '<query>'`.
  - `posix_grep(text, volume, limit, start)`: one `<ref>: <snippet>` line per matching block. The match is
    literal and case-insensitive. It is bounded by the hit limit (at most 200), a 10-second scan budget and a
    200-character needle, and it resumes with `start`.
  - `posix_pages(volume)`: page ids.
  - `posix_info(name)` resolves a function, utility or header name to the page that documents it; `posix_cite(ref)`
    gives the citation for any ref, with the sha256 span of the text it names.
  - A citation reads `IEEE Std 1003.1-2024 (The Open Group Base Specifications Issue 8), XSH open, DESCRIPTION ¶2`.
- **ieee802**, from the stored extraction (no `pypdf` needed; page furniture is dropped, the text is cut at the
  bookmarks and split into sentences):
  - `ieee802_outline(designation, start)`: the clauses as refs with their PDF pages, 150 lines at a time
    (`next: start=N`). `802.1Q-2022§5` lists clause 5 and what is under it. A `warning:` footer says how many
    bookmarked headings were not found in the page text.
  - `ieee802_read(ref, max_tokens)`: the clause's sentences, paged by `budget.page`; `¶n` starts at sentence n and a
    `next:` footer is a ref that read accepts back. The cite line reads `IEEE Std 802.1Q-2022, cl. 5.4 <title>`.
  - `ieee802_cite(ref, style)`: the core citation (`verbose`, `short`, `markdown`, `comment`) with the sha256 span
    of the exact sentence or clause.
  - `ieee802_search(query, limit, start, standard)`: the clauses that best answer a question, from the core index
    (`primarysource/ieee/ieee802_index.py`): one document per imported standard, one section per clause (contents
    and front matter left out), heading words weigh four times body words, at most 50 hits a page. A hit is
    `802.1Q-2022§5.4¶3` (`¶n` left off when no sentence holds a query word).
    - `standard` is one imported edition (`802.1Q-2022`) or a family: `802.3` takes 802.3-2022, 802.3dd-2022 and
      802.3.1-2024 but not 802.30; `802.1Q` takes its editions and amendments. One that matches nothing is refused
      with the list of what is imported.
    - Clauses of an edition whose later edition is also imported rank after all others.
    - A hit line is marked `[amendment to 802.3]` (or `[amendment]`), `[older edition; later: ...]`, or
      `[superseded: IEEE lists it as not active]`.
  - A later edition counts if it is imported or listed as Active in your own GET catalogue (section 9c); the
    bundled catalogue is not consulted. `read` then warns, and `cite` says the edition is not current.
  - The index is `$PRIMARYSOURCE_HOME/ieee802/ieee802.sqlite`, built by `ieee802 import`, `sweep` and `index`. After
    another import, or a change to the cutting code or Python version, it is stale and refused, with
    `action: primarysource ieee802 index`.

The same functions run from the command line as `primarysource posix outline|read|search|index|grep|pages|info` and
`primarysource ieee802 outline|read|cite|search|docs|index`.

## 7. Limits and measurements

Measured on the real archive on 2026-11-12, with `tools/ieee_import_posix.py` (opt-in, not a test):

| | |
|---|---|
| members | 1,715 (1,696 files, 11 directories, 8 symlinks) |
| HTML pages | 1,616, totalling 24,248,288 bytes; the largest is 459,326 bytes |
| encoding | UTF-8 on every page (4 declare iso-8859-1 and still decode as UTF-8) |
| import | 0.9 s |
| conversion | every page in 17.8 s; 124,986 blocks and 23,944 headings |
| headings without an anchor | 139: on front-matter, index and contents pages, and on 16 `utilities/` stubs (`break`, `set`, ...) that redirect to the special built-ins chapter |
| other checks | 0 duplicate section ids; 0 truncated pages |

Limits:
- The posix search index has not been measured on the real archive.
- The 802 import and reader have never run on a real GET PDF: clause boundaries depend on finding each bookmark's
  heading as a line of the extracted text, which only a real PDF can show. There is no 802 grep.
- The converter's ceiling is 4,000,000 characters of output per page.
- Anchors are per edition: a future edition renumbers `tag_…` ids.
- The archive is installed as files (one HTML file per page), not read from the tarball on every request. The
  readers open one page file at a time; none unpacks an archive.

## 8. Proposed core changes

The HTML reader is now in the core (`primarysource/readers/html.py`), pinned by `tests/test_readers_html_*.py`.
`primarysource/ieee/_html.py` re-exports it and keeps only the `POSIX` profile, which adds five rules to `GENERIC`:
- two chrome classes, `NAVHEADER` and `topOfPage`;
- `inner_anchor`: an `<a name id>` that opens a heading names the heading. Without it, every POSIX heading loses
  its anchor;
- `small_print_centre`: a `<center><font size="2">` banner is furniture;
- `plain_blockquote`: a blockquote is indentation, not a quotation;
- `rules`: `<hr>` emits nothing.

Still proposed for the core, **the pins** (`cl.collection_manifest`). The manifest needs these fields for these
collections:
- `licence`: an SPDX id or `LicenseRef-…`;
- `placement`: `layer`, `volume` or `none`;
- `terms_url` and `terms_read` (a date or a note);
- per edition: `id`, `designations` (one or more), `title`, `publisher`, `edition_date`, `page_url`, and
  `source_url` (nullable: 802 PDFs have no pinned download URL);
- per edition: `archive` (the expected file name), `size` and `sha256`. A pin may be null, and the manifest must
  say what a null pin means;
- per edition: `root`, the archive's member prefix (`susv5-html/`).

**Dependencies.** `pypdf>=5`, the `[ieee]` extra, is imported only by the 802 PDF import. `posix` has its own empty
`[posix]` extra and needs nothing outside the standard library to import or read, and `mcp` only to be served.

## 8b. The whole 802 family, not a list of entries

`ieee802` imports **any well-formed 802 designation**, `802.<group><letters>-<year>`: a base standard
(`802.1Q-2022`), an amendment (`802.3bz-2016`, `802.1Qbv-2015`), a dotted group (`802.15.4-2020`). Letter case follows
the bundled catalogue, else the first import, else your GET catalogue (`802.1q-2022` is `802.1Q-2022`). A separate
corrigendum (`802.3-2022/Cor 1`) has no designation here and is not importable. A designation outside the catalogue is imported as an *uncatalogued* edition: title
`IEEE Std <designation>`, date the year, no pin, no page URL beyond the GET listing. The catalogue
(`primarysource/ieee/catalogue.json`) only adds what was read from IEEE's pages (section 10); it is no longer a
gate. A malformed designation is refused and the error lists the catalogued ones.

`ieee802_docs` (and `primarysource ieee802 docs`) lists what is imported, what the catalogue knows to fetch, and
the working groups of the family as the 802 committee lists them (read 2026-12-06 from
<https://www.ieee802.org/> and <https://www.ieee802.org/NADots.shtml>):

- active, as listed on the 802 home page: 802.1 Higher Layer LAN Protocols; 802.3 Ethernet; 802.11 Wireless LAN;
  802.15 Wireless Specialty Network; 802.18 Radio Regulatory TAG; 802.19 Wireless Coexistence; 802.24 Vertical
  Applications TAG;
- disbanded: 802.2 Logical Link Control; 802.5 Token Ring; 802.16 Broadband Wireless Access; 802.17 Resilient
  Packet Ring; 802.20 MBWA; 802.21 Media Independent Handover; 802.22 Wireless Regional Area Networks; 802.23
  Emergency Services; and 802.4, .6, .7, .8, .9, .10, .12, .14 (titles not stated).

A disbanded group's standard may still be imported if you hold the PDF; whether IEEE offers it free is per
standard. The page that lists every free 802 PDF is
<https://ieeexplore.ieee.org/browse/standards/get-program/page/series?id=68>; it answered HTTP 418 to automated
fetches, so go through it in a browser and save each family's PDFs, then import them by designation. Amendment
letters follow the group number (`802.1ABcu-2021`, `802.1AXdz-2025`, `802.11be-2024`); that is read from examples,
not from a stated rule.

## 9. Turning the 802 tools on in an MCP client

A server serves the collections named on its command line. Either name it, `primarysource mcp --collection
ieee802` (repeatable beside others), or use `--collection auto`, which serves every collection that has local data
(`primarysource/autoserve.py`):

- `ieee802` and `posix` count as having data when their home folder holds a search index. Imported files without
  one are skipped as `no data in <folder>`: run `primarysource ieee802 index` (or `posix index`).
- The composed server has a `primarysource_collections` tool that says what is served and why the rest is not.
  `--exclude-collection ieee802` leaves it out.
- What is served is decided when the server starts. After a first import, call `primarysource_reload`, or restart the
  client (`docs/mcp-auto.md`).

1. **The terms gate.** `ieee802` is behind the core's terms-acknowledgement gate (`primarysource/terms.py`,
   `docs/terms-gate.md`): import, fetch, sweep, index, outline, read, cite and search refuse unless
   `PRIMARYSOURCE_IEEE802_ACCEPT_TERMS` is `1`, `true` or `yes`. It is your assertion that you accepted IEEE's GET
   terms; it is not checked against anything. An import with it set records the acknowledgement in the standard's
   `install.json`, and serving needs both the variable and that record. `posix` is not gated. `ieee802 catalog` and
   `ieee802_docs` are not gated either: they list designations and metadata, never document text.
2. Until a standard is imported, a read says it is not imported and names the import command.
3. Importing needs `pypdf` (`pip install "primarysource[ieee]"` in the venv that runs the CLI). Serving and reading
   do not.

`primarysource identify <pdf>` says whether a PDF is one the collection recognises, and the exact import command. It
looks for `IEEE Std 802…-YYYY`, so it may not recognise 802.2 (published as ISO/IEC 8802-2): import that one by
designation, `802.2-1998`.

## 9b. Fetching: you click, the tool imports

```
primarysource ieee802 fetch 802.3-2022
```

If the file is not there yet, it opens a page in your default browser (the document's PDF page from your GET
catalogue of section 9c; without one, the standard's product page or the general 802 listing) and waits (10
minutes, `--timeout`; `--no-open` opens nothing) for `8023-2022.pdf` in `~/Downloads` (`--downloads`), then imports
and indexes it. A file already there is imported at once; a repeat download (`8023-2022 (1).pdf`) counts, and a
half-saved file is waited on. You sign in and click the download yourself. The command itself sends nothing and
reads no password: Xplore guards sign-in with a bot manager and a CAPTCHA, which a program must not get round, so
there is no scripted login. The file name rule was seen on two downloads (`8021X-2020.pdf`, `802E-2020.pdf`); a new
PDF with another name is mentioned with the `ieee802 import` command for it.

A HAR capture of a sign-in holds your password and session cookies in clear text: delete it when you are done.

To import what you have already saved, without opening anything:

```
primarysource ieee802 sweep
```

It imports the PDFs in `~/Downloads` (`--downloads`) whose name starts with `802`, matching the name, with or
without its dots, to a designation in your GET catalogue, the bundled one or an earlier import; a name that is
itself a designation with dots (`802.15.4-2020.pdf`) also works. It skips what is already imported, names each file
it does not recognise or cannot take, rebuilds the index if anything was imported, and exits 1 if a file failed.

## 9c. The catalogue, from your own browser capture

```
primarysource ieee802 catalog ieeexplore.ieee.org.har
primarysource ieee802 catalog --family 802.3
primarysource ieee802 fetch --family 802.3
primarysource ieee802 sweep-har ieeexplore.ieee.org.har
```

Browse the GET 802 pages while your browser's network log records, save it as a HAR **with content**, and `catalog`
keeps each document's designation, title, status and Xplore number in `<home>/ieee802/get-program.json` (your disk
only; no abstract, account detail, cookie or password is kept, and nothing is sent). A later capture is merged in;
a damaged file is set aside as `get-program.damaged`. Without a HAR, `catalog` lists the Active documents (of
`--family`; `--superseded` lists the others too).

With a catalogue, `fetch` opens a document's own PDF page instead of the product page, and `fetch --family` goes
through a family's Active documents that are not imported, one at a time (`--superseded` adds the others). A file
that cannot be imported is reported and the next one is fetched; if nothing arrives it stops, and the same command
resumes. Corrigenda are listed but not importable. Set your browser to download PDFs rather than display them, or
save each from the viewer. Delete the HAR afterwards.

### 9d. The capture itself: `sweep-har`

A HAR of a session in which the browser downloaded PDFs already holds those PDFs, complete, as captured response
bodies (a capture with content stores base64 bodies; the GET Program serves the PDF through `stampPDF/getPDF.jsp`,
named by a `content-disposition` header or a `filename=` query parameter). `sweep-har` reads that capture and nothing
else:

```
primarysource ieee802 sweep-har ieeexplore.ieee.org.har [--downloads DIR]
```

It merges the capture's GET listing into the catalogue (as `catalog` does), writes each complete captured PDF into
the downloads folder under the name the browser gave it, then imports them exactly as `sweep` does. A body the
capture left out, a cut-off one, or one from another host is skipped; a PDF already on disk is used as it is. The
command sends nothing: **no request is replayed**, so the capture's session cookies and tokens are never used, and
nothing is downloaded that the browser did not already fetch. That is the boundary: automating the *download from
IEEE* stays with the person, because Xplore guards it with a bot manager and a CAPTCHA and its GET terms are unread
(sections 2 and 10); what may be automated is importing what the person's own browser captured. The terms gate
applies (`PRIMARYSOURCE_IEEE802_ACCEPT_TERMS`), and the HAR holds your password and session cookies in clear text:
delete it when you are done, as with `catalog`.

The two documents the 2026-12-13 capture held (`8021X-2020.pdf`, `802E-2020.pdf`) came back byte-identical to the
files the browser had saved earlier: the capture route reproduces the download, for the documents that were
downloaded during the capture. A capture that holds a 95 MB PDF body (section 9e's `802.3-2022`) is large but
within `sweep-har`'s 1 GB reading limit; the account route is the lighter one for big documents.

### 9e. The account route: `ieee802 download`

```
primarysource ieee802 download 802.1X-2020
primarysource ieee802 download --family 802.3 [--superseded] [--limit N]
```

The browser is still where a person signs in and is challenged. What is automated here is the step around those
gates: the owner's account signs in once and fetches the GET PDF itself. `IEEE_EMAIL` and `IEEE_PASSWORD` in
`.env` (the same convention as `ISO_EMAIL`/`IEC_EMAIL`; added there 2026-12-14, migrated from the owner's HAR
capture — the same credentials the browser signs in with); without them the error names the variables. A
designation outside your GET catalogue is refused, because its Xplore number is unknown; capture the listing
first (section 9c) or use `fetch` for that one document. The login
is the POST the browser's sign-in modal makes (`/servlet/LoginModalController`), and the download is the URL
the stamp page links to (`/stampPDF/getPDF.jsp?arnumber=…`). The terms gate applies: the run is refused before
any request unless `PRIMARYSOURCE_IEEE802_ACCEPT_TERMS` is set.

Measured live on 2026-12-14 (the probes are in `scripts/`):

- the PDF endpoint answered the whole document to a script — 2,596,944 bytes of `8021X-2020.pdf`, the same as
  the browser's copy (sizes matched exactly). A second live probe on 2026-12-14 logged in and fetched
  `802.3-2022`: 95,692,738 bytes through `stampPDF/getPDF.jsp?tp=&arnumber=9844436`. The response then named
  the file by its document number (`9844436.pdf`), not by the designation as the browser's download did, so a
  fetch through the account saves under the number when Xplore sends no `filename`; the import reads the
  designation from the catalogue, so the name on disk does not matter;
- a login was once refused with errorCode -211, "institution or membership concurrency limit has been reached",
  and later succeeded: the limit is real and transient. The code therefore never retries a stated refusal in a
  loop — one login, reported with its remedy ("close another session"), because a retry can cost the person a
  session elsewhere. Only a non-200 reply is tried once more;
- the GET listing *page* is a JavaScript shell (36 KB, no REST endpoint embedded), so the family route still
  needs the HAR capture for its listing (`catalog`); what the account route automates is the fetch and import
  of documents the catalogue already knows.

Rules kept: one request per document, a 1-second gap between documents, one login for a whole family run,
documents already imported cost nothing, a document that fails does not end the run, and no endpoint beyond
the two above is touched. A challenged or expired session is a stop, not an evasion: no CAPTCHA is solved and
`fetch` (the browser route) remains.

## 10. How the IEEE GET Program works (read 2026-12-05)

Sources: <https://standards.ieee.org/products-programs/ieee-get-program/> and the standards.ieee.org product pages
named in section 11 (HTTP 200, read through a page summariser, so the per-standard free/not-free statements below are
second-hand and the owner should confirm them on the page). The listing on ieeexplore.ieee.org and the GET terms
page answered **HTTP 418** to every automated fetch, so what they say is **not verified**.

- The program is sponsored access: IEEE and sponsors make a **selected** standard available as a PDF at no cost.
  The program page lists the families (it names "GET IEEE 802 Standards"). It says "Only the selected standard will be
  made available", and that amendments and corrigenda are made available to complete the associated active standard.
- **There is no age rule** on the program page. A standard is free if sponsored, not because it is old. Free status is
  per standard: a product page says the PDF is available "at no cost compliments of the IEEE GET program" (seen on
  802.1Q-2022, 802.1AB-2016 and, for amendments, on the 802.3 and 802.11 pages). Other 802 pages show an
  "Access via the IEEE Get Program" button without saying so; 8802-1AB-2017 shows no GET button at all.
- **Terms.** The program's website requires you to accept IEEE's Terms and Conditions of Use before the PDF file is
  available. The documents are labelled "not in the Public Domain" and IEEE remains the sole copyright holder. Whether
  an IEEE account or sign-in is also needed, how the PDF is delivered (direct link or through Xplore), whether it is
  watermarked, and any automation limit are all unread: the terms page is the one that says.
- **Who does what.** Accepting the terms, signing in and downloading are the owner's acts. This package sends IEEE
  nothing; it imports the file you saved (sections 4 and 9b). The 802 listing is
  <https://ieeexplore.ieee.org/browse/standards/get-program/page/series?id=68> (named by the product pages; 802.11
  amendments are on `?id=93`). The import has not been tried on a real GET PDF.

## 11. What pxekit and pcapkit need, and where to get it

Each row is a PDF for the owner to fetch, under the terms above, then import with the designation shown. Open the
product page, use its GET button, accept the terms, save the PDF, then:

```
primarysource identify <file.pdf>
primarysource ieee802 import <file.pdf> <designation>
```

| Need | Designation to import | Product page | Free through GET? |
|---|---|---|---|
| Ethernet MAC frame, Length/Type field, minimum and maximum frame, preamble and FCS (cl. 3) | `802.3-2022` | <https://standards.ieee.org/ieee/802.3/10422/> | GET button; base entry did not say "no cost" |
| VLAN tag (TPID 0x8100, TCI, PCP/DEI/VID), S-tag and C-tag, bridge frame handling | `802.1Q-2022` | <https://standards.ieee.org/ieee/802.1Q/10323/> | yes, "no cost compliments of the IEEE GET program" |
| LLC (DSAP/SSAP/control) and SNAP (OUI + EtherType, 0xAA 0xAA 0x03) | `802.2-1998` (the ISO/IEC 8802-2 adoption) | <https://standards.ieee.org/ieee/8802-2/2349> (the 1994 page `/2348/` and the 1985 802.2 page `/802.2/10092/` are superseded) | **probably not**: the 1994 and 1985 pages show Purchase and Subscription only, no GET button |
| LLDP frames seen in captures (maybe) | `802.1AB-2016` (or its successor `802.1AB-2026`, page not read) | <https://standards.ieee.org/ieee/802.1AB/6047/> | yes, "no cost compliments of the IEEE GET program" on its page; it is superseded by 802.1AB-2026 (<https://standards.ieee.org/ieee/802.1AB/11787>, catalogued, its page not read); the 8802-1AB-2017 page has no GET button |
| 802.1X / EAPOL (EtherType 0x888E) (maybe) | `802.1X-2020` | <https://standards.ieee.org/ieee/802.1X/7345> | GET button |
| LACP / marker frames (maybe) | `802.1AX-2020` | <https://standards.ieee.org/ieee/802.1AX/6768> | GET button |
| Wireless frames in captures (only if pcapkit decodes 802.11) | `802.11-2024` | <https://standards.ieee.org/ieee/802.11/10548/> | GET button |

Order of use: 802.3 and 802.1Q first (Ethernet II framing and VLAN tags, which cover almost everything pxekit puts on
the wire), then 802.2 for LLC/SNAP. EtherType and OUI *values* are in the IANA registry, not in these PDFs: use
`iana` (`ieee-802-numbers`) for them. If the 802.2 PDF is not free, it is a purchase decision for the owner; the `rfc` tools (search "SNAP", "IEEE 802 networks") are the free place to look for the IP-over-802 encapsulation meanwhile.
