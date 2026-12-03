# `openspecs`: Microsoft Open Specifications

```
primarysource openspecs fetch                         # the Learn table-of-contents tree, no page HTML
primarysource openspecs sync                          # download every catalogued page and index it
primarysource openspecs sync --only MS-SMB2           # one specification
primarysource openspecs index                         # rebuild the index from pages already stored
primarysource openspecs clean                         # strip Learn page furniture from stored pages, then reindex
primarysource openspecs read "openspecs:MS-SMB2§2.2.1¶2"
primarysource mcp --collection openspecs              # openspecs_read, openspecs_search, openspecs_outline,
                                                      # openspecs_cite, openspecs_docs
```

The repository holds no Open Specifications text. The catalog, the page text and the index live under
`$PRIMARYSOURCE_HOME/openspecs/`.

## 1. Source

Microsoft publishes the library as HTML on Microsoft Learn, not as one archive. The crawl starts at
<https://learn.microsoft.com/en-us/openspecs/toc.json>. Each family directory and each specification directory
has its own `toc.json`. A specification page is an entry in that specification's table. A guessed `toc.json`
that returns HTTP 404 is recorded in `catalog.json` as missing and is not an error. The root table being
missing is an error.

There is no current `[MS-CAB]` body in that tree. Cabinet structure is the 1997 cabinet chapter. `[MS-MCI]` is
MSZIP. `[MS-PATCH]` is LZX DELTA, a derivative of Cabinet LZX, not the 1997 Cabinet LZX bitstream. The crawl
indexes the pages Learn actually publishes, including `[MS-MCI]` and `[MS-PATCH]`, and does not invent a page
for the 1997 chapter.

The on-disk registry hive is not an `[MS-*]` page in that tree either. `fetch` records the archived Technet
article <https://learn.microsoft.com/en-us/previous-versions/cc750583(v=technet.10)> as `TN-CC750583`. `sync`
downloads that one page and stores one section per chapter heading.

## 2. What is stored

`fetch` writes `catalog.json`: document id, section id, title, URL, depth. `sync` writes `pages/<DOC>/<section>.json`
(the converted blocks and the sha256 of the HTML) and `sections.sqlite` (the FTS5 index). A page whose stored
URL still matches the catalog is not downloaded again. The sha256 is that of the HTML as fetched, and it is not
compared on a later sync, so cleaning a stored page never makes it count as changed.

Every Learn page wraps its text in furniture: the language and edit links, two rules, a "Note", two sign-in
notices and the page's own title at the head; a rule, "Additional resources", a rule and the date of the last
update at the tail. `sync` strips it at conversion (`primarysource/openspecs/chrome.py`), so `¶1` is the first
paragraph of the page's text and the title is not a block. `primarysource openspecs clean` applies the same
rule to pages already stored, with no network, and rebuilds the index; a second run changes nothing. A page
without the head furniture is left alone, so a title repeated as text survives. `--only MS-SMB2` limits it.

The documents are free to view and download. Many of them describe patented technology, some of it under the
Open Specifications Promise or the Microsoft Community Promise and some of it under a separate licence. This
package does not redistribute the text. The copy is the user's, on the collection's own volume.

Fetched 2026-11-17: 1,058 documents, 184,698 pages, 1,082 tables of contents. Eight guessed tables returned
HTTP 404, all of them overview directories whose children were already listed by the parent table
(`MS-COMPLANLP`, `MS-STDSUPLP`, `MS-DATAPORTLP`, `ms-openspeclp`, `ms-protocolslp`, and the lowercase twins of
the three family directories). There is no `[MS-CAB]` page in the catalog. `[MS-MCI]`, `[MS-PATCH]` and
`[MS-XCA]` are.

## 3. Refs

`openspecs:MS-SMB2§2.2.1¶2`. The prefix is optional. The document id is case-insensitive. `§` is the section
number from the table-of-contents title, or a slug when the title does not start with a number. `¶n` counts
blocks on that Learn page.

`cite` takes a ref with a `¶n`. Given a section ref alone it cites the section's first body block (the first
block with text that is not just the section title) and the `cite:` line names that block, for example
`openspecs:MS-SMB2§2.2.1¶2`, so the citation is paragraph-precise. A section with no such block is an error whose
hint names the remedy.

## 4. Tables with spans, and bit diagrams

The protocol structures in these documents are HTML tables whose cells carry `colspan` and `rowspan`. The shared
converter (`readers/html.py`) lays every cell on its grid, so each row of a pipe table has the same number of slots.
A table with no spans is written exactly as before. In a table with spans:

- the text of a spanning cell stays in its first slot (leftmost, topmost);
- every other slot the cell covers holds `<` (same cell as the slot to its left) or `^` (same cell as the slot
  above; a slot covered by both spans is `^`);
- a cell whose text really is `<` or `^` is written `\<` or `\^`.

Markers instead of repeated text because a 32-bit row would otherwise say the same field name 32 times, and because
repeated text looks like several cells that happen to agree. `colspan`/`rowspan` of 0 or not a number is 1; 256 is
the largest value read.

**Bit diagrams.** When the first row is a ruler (at least 8 cells reading 0, 1, 2 ...; a position in the tens may
be spelled "1 0" and the ones after it by their last digit alone, as these documents do), the table is rewritten to one
row per field, which states the width that the markers only imply:

    | Row | Bits | Field |
    | --- | --- | --- |
    | 1 | 0-15 | type |
    | 1 | 16-31 | length |
    | 2-3 | 0-31 | payload |

`Row` counts the diagram's lines after the ruler, starting at 1 ("2-3" when the field spans two). `Bits` is the
inclusive range, or one number for a single bit, so the width is range end - start + 1. A cell with no text is `-`.
A ruler that is not at the top, or that has spans of its own, is not recognised and the table keeps the marker form.

Pages stored before this change keep their old blocks. `sync` does not download a page it already holds, so to
convert a document again, delete its `pages/<DOC>` folder and run `sync --only <DOC>`.

## 5. What the conversion keeps of a Learn page

Measured on the stored pages of MS-RDPBCGR, MS-RDPEUSB, MS-RDPEGFX, MS-NLMP, MS-VHDX, MS-CSSP, MS-RSVD and, for
the RDP family, MS-RDPRFX, MS-RDPELE, MS-RDPEMT, MS-RDPEUDP (only the converted blocks are stored, so a loss is
judged from them and from the converter's code).

**Kept.** A figure is `[image: <alt>]` (or `[image]` with no alt) and its caption follows as the next block (figure
blocks in the sample: 18 + 20 in RDPBCGR/RDPRFX, 5 RDPEUSB, 15 RDPEGFX, 5 NLMP, 7 VHDX, 1 CSSP, 5 RSVD). Code and
pseudocode in `<pre>` keep their lines and indentation. A `<pre>` inside a table cell becomes a code span with
`<br>` between its lines. Footnote markers (`<1>`) and the Product behavior notes (`<1> Section 1.5: ...`) are
ordinary text and survive. Section cross-references are plain text that already names the section ("section
2.2.2.1"); the pages do not link them. Nested lists are indented; definition lists keep term and definition.

**Fixed by this change** (new pages only; see the re-sync note):

- `<sup>`/`<sub>` were dropped, so 2<sup>32</sup> read `232` and k<sub>RP</sub> read `*k*RP`. They are now `2^32` and
  `k_RP` (`x_{i+1}` when the script is not one word). A footnote marker in a `<sup>` stays `<1>`. Off for other
  collections (`Profile.scripts`).
- A `<br>`, a paragraph or a list item in a table cell became a space. They are now `<br>` between the parts, and a
  list item starts with `- ` (`Profile.cell_breaks`). The pipe table stays valid: `|` in a cell is `\|`.
- Every reference link was left as raw markdown (`[[ITUX660]](https://go.microsoft.com/fwlink/?LinkId=...)`, 398
  blocks in RDPBCGR alone, 24-59 in each other document) because `to_plain` could not see through the nested
  brackets. It now reduces to the label, `[ITUX660]`, as every other link does. A relative link on a page known by
  its URL resolved to `https:/learn...` (one slash); it now resolves with `urljoin`.
- A no-break space (the pages' indentation of pseudocode and ASCII diagrams, 199 blocks in RDPBCGR, 307 in RDPEGFX) is
  stored as a plain space.

**Still lost, and why.**

- The figure itself. A `[image: ...]` is all a reader gets of a sequence diagram, a packet layout or a graph
  (RDPRFX figures 11-12, the RDPBCGR connection sequence). The alt text is a short title, not a description, and a
  block of `[image]` with no alt (14 in RDPEGFX, 6 in VHDX) says only that a figure exists. Recovering the content
  needs the image bytes, which the converter does not fetch.
- Inline `<svg>` is skipped with the other page chrome. Nothing in the stored pages shows Learn using it for
  figures (they are `<img>`), but without the raw HTML that is a guess; a figure drawn as `<svg>` would vanish
  without a trace.
- An `<img>` `title` or `src` is not used when `alt` is empty.
- Roughly 15 percent of pages have no blocks (93 of 623 in RDPBCGR, e.g. 3.1.8.4 "Compression Types" and 3.1.8.4.1
  "RDP 4.0"). They are the parents in the table of contents; whether the live page has body text there cannot be
  judged from the stored output. Needs one raw page to settle.
- Tables inside a cell are flattened to text (`n1 n2`), with no row or column marks.
- Emphasis inside a heading or a cell (`*k*` for an italic variable) is kept as markdown asterisks; only a few
  blocks are affected.

**Re-sync.** `sync` does not download a page it already holds. To get the above, delete `pages/<DOC>` and run
`sync --only <DOC>`. Most affected, by the counts above: MS-RDPBCGR, MS-RDPEGFX, MS-RDPRFX, MS-RDPELE (reference
links, scripts, code indentation), then MS-NLMP, MS-RSVD, MS-CSSP, MS-VHDX, MS-RDPEMT, MS-RDPEUDP. Every document
with a references section (all of them) has the raw reference links, so a full re-sync is what clears them.
