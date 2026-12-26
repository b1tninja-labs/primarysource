# `fido`: FIDO Alliance specifications

The Alliance's whole published body: CTAP (FIDO2), UAF, U2F, the metadata statement and metadata service
specifications, the registries, and the common files (AppID and facets, security reference, glossary, ECDAA). It is
fetched by the user from fidoalliance.org, read from the HTML editions, and served with refs such as
`fido:ctap-2.2§6.1`. Fetching, converting and serving the HTML editions needs only the standard library; the one document published only as a PDF needs `pypdf`, which is the `[fido]` extra. Not hand-picked:
`primarysource fido catalogue` reads the Alliance's own download page and every document it lists with an HTML or PDF
edition is in the catalogue (60 on 2026-12-02).

## Use

```
primarysource fido catalogue                       # the download page -> catalogue.json (one request)
primarysource fido list --family ctap              # ids, status, lineage, date
primarysource fido fetch ctap-2.1 ctap-2.2         # ids, or a family for every version of it
primarysource fido fetch --current                 # the newest Proposed Standard of each family
primarysource fido fetch --status proposed-standard --dry-run
primarysource fido search "authenticatorMakeCredential"
primarysource fido read "fido:ctap-2.2#authenticatorMakeCredential"
primarysource fido reparse                         # convert the stored pages again, no request
primarysource mcp --collection fido                # needs [mcp]; tools fido_read/search/outline/cite/docs
```

The home is `PRIMARYSOURCE_FIDO_HOME`, else `$PRIMARYSOURCE_HOME/fido`, else the per-user data directory:
`catalogue.json`, `html/<doc>.html` (each page as fetched, or `<doc>.pdf` for a PDF-only document), `extracted/<doc>.json`, `install.json` (address, sha256 as
first fetched, status, section count per document) and `index.sqlite`.

## Refs

`fido:<doc>[§<section>][#<anchor>][¶n]`.

- `<doc>` is a document id (`ctap-2.2`, `uaf-protocol-1.2`, `metadata-service-3.1.1`, `registry-2.3`) or a bare family
  (`ctap`), which means the newest Proposed Standard **among the imported documents**. Every result names the document
  it read, and `cite` always prints the resolved id, so a citation never rests on "current".
- `§<section>` is the number the document prints (`6.2`, `A`, `12.5`); a heading with no number (Abstract, Status,
  References, IDL Index) is addressed by its anchor. A section reads together with the sections nested under it.
- `#<anchor>` is the id the specification gives a heading (`#authenticatorMakeCredential`). Section numbers change with
  a version (CTAP 2.1 and 2.2 differ); anchors mostly do not. Cite by anchor where the ref has to survive a new version.
- `¶n` is the nth block of the span; the heading itself is ¶1.

## Status and lineage

The Alliance's file names say the stage (`-wd-`, `-rd-`, `-id-`, `-ps-`, `-errata-`) and a date. The collection's
status vocabulary is therefore the Alliance's, not the one a reader might expect:

| stage | `status` |
|---|---|
| `wd` | `working-draft` |
| `rd` | `review-draft` |
| `id` | `implementation-draft` |
| `ps` | `proposed-standard` |
| `errata` | `errata` |

**There is no "final" and no "deprecated"** anywhere on the Alliance's pages, and none is invented here. A Proposed
Standard is the last stage; an older version is replaced, not withdrawn. What can be said is derived per family and
shown by `fido_docs` and in a `warning:` footer: `current` (the newest Proposed Standard), `superseded by <id>`,
`ahead of <id>` (a draft newer than the current standard, e.g. `ctap-2.3.1`), `draft` (no standard in the family yet)
and `errata`. The Alliance's patent promise is stated on its download page to apply from Proposed Standard on and not to
Working Draft or Review Draft specifications, which is one more reason a draft is flagged.

**The listing's own captions are not used.** They are wrong in places (every U2F row says 1.2; one "2.1" row links an
Implementation Draft from 2018), so version, stage and date come from each document's address.

Two documents of one family never share an id: a repeated stage and date is the same document linked twice (the
registry 1.1 under two names, recorded as `also`); a repeated version at another stage gets `-<stage>-<date>`.

## Which format

HTML. The download page says the PDFs are produced as a convenience and to read the HTML if the PDF is badly
formatted; the HTML is Bikeshed output with a stable id on every heading, real tables and `<pre>` blocks, which is what
the refs and the verbatim code blocks need. CTAP, UAF, metadata, registry, common files and U2F all have HTML editions. One
document, the UAF 1.1 errata, is published **only** as a PDF. Its file name has no stage or date, so the catalogue
takes them from the folder it sits in (`fido-uaf-v1.1-id-20170202/`) and the word "errata" in the name, and it is
`uaf-1.1-errata`. `fetch` stores its PDF as `html/uaf-1.1-errata.pdf`, reads it with `pypdf` (bookmarks, else numbered
headings) and `pdftotext` when that is on PATH, and keeps one sentence per block, the unit the other PDF collections
cite. Figures and table columns are whatever the PDF's text layer gave, and the extraction says so as a warning. The
reader is the core's `readers/pdf.py`, so it adds no second storage engine: the result is the same sections as a page's.
A PDF of three pages or fewer is not cut by the core's numbered-heading splitter, which took the contents rows for headings: `store._cut_short` reads its per-page lines, drops running headers and page numbers, treats a numbered line as a heading, and drops a heading line that appears again later (a contents row) and the line that opens the list. On the real PDF (2 pages, 2026-12-02) that gives 7 sections (front matter, 1, 1.1, 2, 2.1, A, A.1) where it gave 5 with the contents rows and the references list inside neighbouring sections; every sentence of the Android Key Attestation erratum is still the one block under `§2.1`. In a section whose title says "reference" each `[KEY]` entry is one block (`store._blocks_of`), since the core's sentence splitter cut an entry at every author initial: on the real PDF the normative references went from 19 blocks to 3. Pinned by `tests/test_fido.py::test_a_short_pdf_drops_its_contents_rows_and_keeps_each_clause_under_its_number` and `::test_a_short_pdfs_reference_entry_is_one_block_not_one_per_author_initial`. Without `pypdf` that one document is reported by `fetch` as failed, naming the extra, and the rest are unaffected.

W3C Web Authentication is listed on the page but is the W3C's document, not the Alliance's; it belongs to the `w3c`
collection. No CTAP 2.0 document is on the Alliance's pages today, so it is not in the catalogue.

## Source, terms and pacing

- **Source.** fidoalliance.org/specifications/download/ (server-rendered, one `tablepress` table per family). The
  Alliance has no public specification repository: the CTAP pages point to `github.com/fido-alliance/fido-2-specs` for
  issues, but that address answers 404 and the organisation's public repositories (read 2026-12-02) hold tools and
  demos only, none with a licence. The listing links the U2F documents as web.archive.org
  snapshots of fidoalliance.org addresses; the original addresses still serve them (checked 2026-12-02), so the
  original is the source and the snapshot (as the raw `id_` capture) is asked for only if the original answers 404 or
  410. Linked snapshots are kept in the catalogue's `also`.
- **Terms.** Read 2026-12-02: fidoalliance.org/terms-of-use/ ("Updated: May 2018"). It authorises downloading and
  copying the Alliance's material provided every copyright and proprietary notice is kept and the terms are complied
  with, and forbids commercial use of it; a mirror is for internal use only. No Creative Commons or other open licence
  is stated. The Terms say nothing against automated retrieval, and robots.txt (read the same day) allows it with
  `Crawl-delay: 10` and disallows only `/wp-admin/`. So the fetch is paced at one request every 10 seconds, never
  parallel, and sends this package's user agent (`primarysource-importer`, `fetch.USER_AGENT`).
- **Consequences.** The text lives only in the user's home, for the user's own non-commercial use. No page, extract or
  fixture of it is in this repository or an image (the tests use invented pages), and the stored page keeps its
  notices. The collection does not use the terms gate (`docs/terms-gate.md`): nothing is imported from a file the owner
  supplied, and the acceptance is the Alliance's own for what is downloaded; whoever uses this for anything commercial
  must read the Terms themselves. Not legal advice.
- **Pins.** `install.json` records each page's sha256 as first fetched (trust on first use). A later fetch whose bytes
  differ is `changed` and refused until `--repin`, because published files are edited in place.

## What conversion keeps

`primarysource.readers.html` converts the Bikeshed page. The collection reads the whole `<body>` rather than only
`<main>`: the title block (with the stage and date), abstract, status of the document and the references and IDL index
all sit outside `<main>`. Read through `<main>` alone, CTAP 2.2 came out as 199 sections without the front matter, references or IDL index;
reading the body gives 211. `tests/test_fido.py::test_a_bikeshed_page_becomes_numbered_sections_with_anchors` pins it. The `<head>` is
stripped first because the reader reads no body at all from a Bikeshed page that still has one
(`::test_the_head_of_the_page_does_not_hide_its_body`).

- **Field tables** (the parameter, option and response tables) become pipe tables, one row per field, the numeric keys
  (`clientDataHash (0x01)`) in the first cell. Links in a cell stay as markdown links, so a cell is noisier than the
  page but loses nothing. Pinned by `::test_field_tables_survive_as_rows_with_their_numeric_keys`.
- **`<pre>` blocks** (CDDL, CBOR diagnostic notation, annotated hex dumps, WebIDL, JSON, Go) become fenced blocks whose
  text is unchanged, column alignment, trailing comments and the typographic quote in `h’…'` included.
  Pinned by `::test_cddl_cbor_diagnostic_and_hex_blocks_are_kept_character_for_character`.
- **Figures are lost, captions are not.** A picture (the byte-layout diagrams of the older U2F pages are images) becomes a line `[figure: <alt text>]` when it has alt text, placed just before its caption (`Fig. 2 Registration Request Message`), and `[image]` when it has none; nothing is invented. Anything the Alliance shows only in a figure is not in the corpus beyond its alt text: read the HTML page or the PDF for it. Pinned by `::test_a_figure_keeps_its_caption_and_loses_only_the_picture` and `::test_a_figure_with_alt_text_gets_a_marker_before_its_caption`.
- **Bibliography links read as their name.** `[[WebAuthn]](#biblio-webauthn)` and `[[FIDOCTAP](#bib-FIDOCTAP)]` become `[WebAuthn]` and `[FIDOCTAP]`; when the entry's URL is a W3C Technical Report page (`https://www.w3.org/TR/<shortname>/`) the name is followed by the w3c ref, `[WebAuthn] (w3c:webauthn-2)`, which `w3c_read` takes. Dated and editor's-draft URLs name no stable shortname and stay plain; the shortname is not checked against an imported w3c corpus. Pinned by `::test_a_reference_to_a_w3c_report_names_the_w3c_ref_and_others_stay_plain` and `::test_an_entry_without_a_url_does_not_borrow_the_next_entrys`. A link with descriptive text (`[Common Criteria](#biblio-commoncriteria)`) is left as written, and a code block is never touched. Pinned by `::test_a_bibliography_link_reads_as_its_bracketed_name_and_code_is_untouched`. Applies after `primarysource fido reparse`. A TR address with no level that the corpus uses (`/TR/PNG/`) is written as its newest level, `w3c:png-3`.
- **Older pages are headed by their page title.** The 2014 and 2017 pages (U2F, UAF) keep their title in a block the
  reader does not carry over, so their first section would be "Abstract". A page with no level-1 heading gets a
  section `title` made from its `<title>`; a Bikeshed page, which has its own, is left alone. Applies to documents
  fetched after this change, or after `primarysource fido reparse`. Pinned by
  `::test_an_older_page_with_no_title_heading_is_headed_by_its_page_title`.
- A section is a heading and its own blocks; bibliography entries and definitions are text inside their section, not
  sections of their own.

Verified on real pages of every family (below). A page with no headings becomes one section with a warning rather than failing.

## Search

A hit line shows the section's ref, its title and a snippet; a snippet that begins with the section's own heading has it removed (it repeats the title), unless the heading is all the snippet holds. The index is unchanged. `::test_a_search_line_does_not_open_with_the_sections_own_heading`. `python -m primarysource.fido.cli` runs the command line (`::test_the_module_runs_from_the_command_line`). A markdown link in a snippet reads as its text. Versions of one specification whose hit has the same title and snippet share one line: the best-ranked version carries it and the rest follow as `(also in ...)`; the text outside the snippet may still differ, which `fido_compare` shows. Pinned by `::test_a_search_line_shows_a_links_text_and_not_its_address` and `::test_search_finds_sections_with_refs_and_can_be_limited_to_a_document_or_family`.

BM25 over section title and body, keyword only (PLAN.md §5.7). One rank rule is this collection's own: a section whose
title is the query (a command, a structure, an extension, the title without a trailing `(0x01)`) comes first, and one
whose title holds every query word is lifted. Without it, `authenticatorMakeCredential` ranked its own section
eleventh, behind sections that merely mention it. `::test_search_finds_sections_with_refs_and_can_be_limited_to_a_document_or_family`.
A section of a superseded version is also scored at 0.6, so the same command in CTAP 2.3 comes before the one in 2.1 and
2.2 (before it, CTAP 2.1 came first). `::test_a_superseded_version_ranks_after_the_current_one_for_the_same_text`.

## Comparing versions

`fido_compare(a, b)` (CLI `fido compare A B`) takes two refs of one family: two documents (`fido:ctap-2.2`,
`fido:ctap-2.3`) or a section in each (`fido:ctap-2.2#authenticatorGetInfo`, `fido:ctap-2.3#authenticatorGetInfo`).
Sections are paired by the specification's own anchor, which survives renumbering; only where a heading has no anchor
on one side are they paired by printed number. The result lists sections only in a, only in b, those that kept their
anchor and changed number, and those whose text differs, each with the blocks added and removed (the number on the
heading line is not counted as text). Two section refs compare the sections and what is nested under them and add a
block-level unified diff; a changed markdown table is reported by row (rows added, removed, and changed where the
first cell is kept), and any other changed block shows whole. `limit` caps each list and a `partial:`
line says what was cut. Real corpus: CTAP 2.3 has 9 sections that the 2.3.1 working draft omits (7.6.1 to 7.6.3 and
11.5.1 to 11.5.2, nested ones included).
Tables are paired by their header row, so this holds when the two sides have different numbers of blocks: `::test_compare_pairs_tables_by_header_when_the_block_counts_differ`.

`search` takes `current` (`--current`): documents a later version supersedes are left out. A hit from a document that
is not a current Proposed Standard ends with its status in brackets, for example `[working-draft, ahead of ctap-2.3]`.

## Real-corpus check, 2026-12-02

Fetched into `D:\reference\fido`: the catalogue (59 documents: 54 Proposed Standard, 2 Working Draft, 1 Implementation
Draft, 1 Review Draft, 1 errata) and CTAP 2.1 and 2.2 only (195 and 211 sections). All 33 and 65 `<pre>` blocks of the
two pages are character-identical to the fenced blocks in the extraction. `fido search authenticatorMakeCredential`
puts `fido:ctap-2.2§6.1#authenticatorMakeCredential` first among CTAP 2.2's hits; its field table and option table are
intact. §6.1 itself has no CDDL block in CTAP 2.2: the CDDL there is in the extension sections (for example
`fido:ctap-2.2§12.5`, the `minPinLength` and `pinComplexityPolicy` outputs), and the CBOR diagnostic and annotated hex examples are in §10.2 and §10.3 (interoperating with CTAP1/U2F) and §12.7.
Then the rest, the same day: 38 documents from fidoalliance.org imported (CTAP 2.1 to 2.3.1 and the 2.1 errata, PXP,
UAF 1.1 and 1.2, metadata statement and service 3.0 to 3.1.1, the convenience service, the registries, ECDAA, AppID,
security reference, glossary; 2,333 sections indexed). Across all of them every `<pre>` block that is published
text matches a fence; the only three that do not are inside HTML comments in the UAF 1.2 sources (a commented-out
Swift API and a URL scheme), which the reader rightly omits. No document produced a conversion warning.

**The 21 U2F-era documents** (U2F 1.0 and 1.2, and the AppID, glossary and security-reference 1.0 to 1.2 editions)
were first tried through the web.archive.org snapshots the listing links, and the archive answered `HTTP 429` to every
request from this machine (a rate-limit header, a data-centre network named), so none came. That was the wrong source:
the original fidoalliance.org addresses serve them. After the catalogue took the original as the source they all
imported (18 new; 59 documents, 2,768 sections in all), with no conversion warning, and every `<pre>` block outside an
HTML comment matches a fence. These are the 2014 and 2017 pages, a different generator from Bikeshed, so this is also
the evidence that the converter handles them.

The importer is nevertheless polite to a host that refuses: a refusal is retried with exponential backoff (30 s, 60 s,
120 s; `--retries` and `--backoff` set it; a `Retry-After` is honoured, one over 15 minutes is not waited for), each
refusal also doubles that host's spacing and each success relaxes it, and once the retries are spent the host is
skipped for the rest of the run (`skipped`, exit status 1).

## Checking for a new listing

`primarysource fido check` reads the download page once (at the Crawl-delay pacing) and compares it with the cached
`catalogue.json` and `install.json`, downloading no document and writing nothing. It reports new documents, documents
gone from the listing, entries whose address, stage, date or title changed, and imported documents whose lineage state
changed because of the new entries (a newer Proposed Standard makes an imported one `superseded by ...`). Exit status 0
means nothing differs, 1 that something does. `--update` also writes the new catalogue; `fido fetch` then imports what
is wanted. The comparison is `importer.compare`, a pure function.

## Windows API header

Microsoft's `webauthn.h` and the plugin-authenticator headers (`webauthnplugin.h`, `pluginauthenticator.h`) are headers of the Windows SDK, read by the `sdkheaders` collection, not served here. `docs/winheaders.md` has the placement decision and the terms.
