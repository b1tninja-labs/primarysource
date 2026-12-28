# `unicode`: Unicode Technical Standards and Reports

UTS #46 (Unicode IDNA Compatibility Processing) first; the list in `primarysource/unicode/data/sources.toml` is where
another Technical Standard or Report is added. The page is fetched, or saved from a browser, by the owner into
`$PRIMARYSOURCE_UNICODE_HOME` and served as `unicode_search`, `unicode_read`, `unicode_outline`, `unicode_info` and
`unicode_cite`. It is the `elf`/`itur` shape (`primarysource/refdocs.py` and `primarysource/pdfcorpus`) with the terms
gate added. **No Unicode text is in this repository or an image.**

## 1. The terms, as read on 2026-12-16

- `https://www.unicode.org/copyright.html` section 3.4 allows free download and copies of the Unicode Standard core
  specification and Unicode Technical Reports, which may be annotated and translated, solely for personal or internal
  business purposes and not for public distribution, keeping every copyright and legal notice. A specific document may
  carry broader or narrower terms on its own title page: check it.
- Section 3.1 grants no licence to copy or mirror the website. So this collection is a local, private reading copy and
  is not mirrored, shipped or served to anyone else.
- `https://www.unicode.org/robots.txt`: for `User-agent: *` it disallows obsolete revision files
  (`/reports/tr46/tr46-1.html` to `tr46-32.html`, similar for other reports) and dynamic areas; the unversioned current
  page `/reports/tr46/` matches no rule. Named bots (AhrefsBot, CCBot, ...) get a 60 s crawl delay and some are
  blocked; `*` has none. The importer paces itself at 5 s anyway (`interval` in the list) and fetches one page.
- UTS #46 read as Version 18.0.0, Revision 36, dated 2026-08-31. The list's `status = "final"` is a reading of that,
  not something the page was checked for: the owner should confirm the page's own status line and revision.

The gate (`docs/terms-gate.md`) records the owner's assertion that they have read these terms and accept them; it
checks nothing. Only the owner sets `PRIMARYSOURCE_UNICODE_ACCEPT_TERMS`.

## 2. Commands

```
primarysource unicode list
primarysource unicode fetch [DOC_ID ...] [--force] [--repin]
primarysource unicode import FILE [--doc DOC_ID]
primarysource unicode index
```

Everything but `list` needs `PRIMARYSOURCE_UNICODE_ACCEPT_TERMS=1`; without it the command refuses before it creates
the home, and every MCP tool and the index rebuild refuse too. An import writes an acknowledgement for the document
into `corpus/install.json`; a read needs both the variable and that record.

`fetch` makes one request per document through the core `Fetcher` (https, `www.unicode.org` only, 5 s interval,
retried after 30, 60 and 120 s if the host answers 429 or 503), pins the page by sha256 in `pins.json` and refuses a
later page whose bytes differ until `--repin` (a revision replaces the page in place). `import FILE` is the manual
route when a fetch is not wanted: save the page from a browser (HTML), then import it. It makes no request; the
document is the one whose number (`UTS #46`) is in the page's `<title>`, else name it with `--doc`. An import is a
deliberate act, so it replaces what is stored and re-pins. The page is matched only if its `<title>` holds the number
and its text holds the full name (`Unicode Technical Standard #46`); the command prints the title it matched, and
refuses otherwise with the `--doc` hint.

A page with text but no headings (a bot-check or "Just a moment" page, an error page, a PDF saved under an HTML name)
is refused by both `fetch` and `import`, before anything is pinned, written, indexed or acknowledged, so it never
replaces good text already imported. The record with the terms acknowledgement is written before the index, and a
document with no recorded acknowledgement is fetched again rather than called unchanged, so an interrupted run
cannot leave an index that every read refuses.

The list sets `robots = true`, so `unicode fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

## 3. Refs and tools

`unicode:tr46§4.1` is a heading by its number (a numbered heading `4.1 Validity Criteria` is section `4.1`); an
unnumbered heading has a slug of its text (`acknowledgments`; `unicode_outline tr46` lists them). A line range is
`tr46:120-160`. `¶n` is not used; the unit is a block, as in `elf`. `unicode_info` gives the version and status and
`unicode_cite` the number, section and address with the hash of the cited text.

**A ref is stable only within one revision.** A section number is read strictly: one to three digits, up to three
components, then a space, colon or final dot (`4.1 Validity Criteria` is `4.1`; `2020 Updates` and `4.1.2.3 Foo` get
slugs). A heading that repeats gets `-2`, `-3` by document order, so such a ref moves when a revision adds an earlier
one. When UTS #46 is revised the page is replaced in place; `cite` names the version and the cited text's hash.

**Headings only.** The page's contents link to named fragments (`#Processing`, `#Validity_Criteria`) but only a text
conversion of the page was read, not its source, so whether they are `id` or `name` attributes is not confirmed and
`#anchor` refs are not offered. `ROADMAP.md` carries this as `unicode.anchors`.

## 4. Not done

- **Redirect pacing.** The `Fetcher` paces requests the caller makes, one per 5 s; a redirect the host answers with is
  followed inside that request and is not paced separately. With one document and one request this is harmless, but it
  is a limit, not a guarantee, should a list ever name many pages.

No real page has been fetched or imported, so nothing here is measured on UTS #46's real markup. The mapping table
that UTS #46 points to (`IdnaMappingTable.txt`) is a data file, not part of the page, and is not fetched.
