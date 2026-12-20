# `cfr`: title 47 of the Code of Federal Regulations (FCC rules)

US rules on radio: Part 15 (unlicensed devices), Part 97 (amateur radio) and the other services. Standard library only.

```
pip install "primarysource[cfr,mcp]"
primarysource cfr import                    # fetches about 20 MB from www.govinfo.gov
primarysource cfr read "15.247(b)"
primarysource cfr search "spurious emissions"
primarysource mcp --collection cfr
```

## Getting the data

`primarysource cfr import` downloads the title 47 XML itself (one request to `www.govinfo.gov`, through the allow-listed fetcher) and indexes it; `--file <xml>` is the alternative when you already hold a copy. No variable is needed: US Government works carry no terms to accept. The command is the only thing that fetches: a read or a search never does, and when nothing is imported its error says `action: primarysource cfr import`. `PRIMARYSOURCE_CFR_NETWORK=offline` (or `PRIMARYSOURCE_NETWORK=offline`) and `PRIMARYSOURCE_READONLY=1` refuse the download, and `--file` still works offline.

## Source and terms

The bulk file `https://www.govinfo.gov/bulkdata/ECFR/title-47/ECFR-title47.xml`. US Government works are not copyrighted; material a rule quotes or incorporates from others may be. The eCFR is **not an official legal edition**, and every citation says so.

`import` keeps parts 2, 15, 18, 22, 24, 25, 27, 73, 74, 80, 87, 90, 95, 96, 97 and 101. `--parts 15,97` chooses others, `--all-parts` keeps the title, and `--file <xml>` reads a saved copy. Running it again adds an edition; the newest import is used.

## Refs

| Ref | Meaning |
|---|---|
| `cfr:15.247`, `47 CFR 15.247` | a section |
| `15.247(b)(1)` | a paragraph, with its sub-paragraphs when read |
| `47-15§subpart-C`, `47-15§appendix-A` | a subpart or an appendix |
| `...¶2` | from the second block |

`outline` of a part lists subparts, sections and appendices; of a section, its paragraphs.

## What is derived, and what is missing

- The XML has no paragraph hierarchy: each paragraph is a flat element starting `(a)`, `(1)` or `(i)`. The ids are derived from the sequence. A designation that does not follow is kept and counted in a `warning:`.
- A closing paragraph with no designation is filed with the last designated one before it, which may be deeper than the rule intends.
- A table longer than 3000 characters is cut between rows, each piece repeating the column headings.
- A subject group's own introductory text is `group-<n>`.
- Figures, emission masks and equations are images. They are marked `[graphic not shown]` and named in a warning.

## Checked and not checked

Tests use invented XML in the shape GPO's [user guide](https://github.com/usgpo/bulk-data/blob/main/ECFR-XML-User-Guide.md) describes.

The bulk file dated Nov. 17, 2026 (20 MB, UTF-8) was imported on 2026-12-13: the 16 default parts gave 21,921 sections and paragraphs. Of 1.1 million words of rule text (headings and source and authority notes aside), about 0.1% did not match in a word-for-word comparison, the ones sampled being formula symbols that are joined differently. 32 paragraph designations did not follow in sequence, and each was then checked by hand against the XML. 25 were parser errors, now fixed (each has a test on invented XML): a run-in heading the rule does not italicise (`(3) Tiers. (i)`), a roman numeral directly under a letter with no number between (`(e)` then `(i)`, `(ii)`), a numeral of six or more letters (`xxviii`, `xxxiii`), a designation split by italics (`(a<I>) General.</I>`) and a paragraph that repeats its own letter (`(b)(3)` under `(b)(2)`). 6 are the rule's own oddities and are filed where they stand: a `(3)` with no `(i)` before its `(ii)` (15.709, 73.1820), a second `(f)` (73.185), `(e)` before `(d)` (80.371, two cases) and a typed `(iiii)` (80.1183). 1 (`(64) US64 (i) ...` in 2.106, where the `(i)` follows a footnote name with no full stop) is now read: a `US`, `NG` or `G` footnote name directly before `(1)` or `(i)` is a run-in heading, and no other id in the title changed. A second kind of warning, a duplicate id (53 in the 16 parts, filed with a `-2` suffix), is not an out-of-sequence designation: they come from definitions that are not designated and each carry their own `(1)`, `(2)` (2.1, 25.103, 80.5, 90.7, 96.3, 101.3, 73.7000, 2.902, 90.219), a quoted notice that numbers its lines (2.803) and the rule's own repeats (73.185, 80.371), and are not repaired. Part 80's Subpart R carries `N="W"` in the XML, so a subpart is now named by its heading. The ids of ten deeply nested sections (90.35, 97.3, 15.247, 2.1033, 73.622, 24.709, 25.114, 97.207, 101.105, 73.3594) were printed as trees and read against the paragraphs' order. After the fixes the 16 parts give 21,930 sections and paragraphs and 60 warnings (7 out of sequence, 53 duplicate). Section 2.106 was then read: the eCFR does not publish the Table of Frequency Allocations in 2.106(a) as text but as 68 page images (`/graphics/er..gif`), so no frequency, band or service in the table can be searched or read here, and `search 'amateur 144 MHz'` will not find a table row. Each image is now filed as its own block that names the image file, and a part whose section is mostly images (2.106, and 73.190 and 73.699 in part 73) carries a warning saying so. What is text, and is read: the footnotes, as citable paragraphs numbered by their own designation (`2.106(b)(54)` is `5.54`, `2.106(c)(64)` is `US64`, `2.106(d)` is `NG`, `2.106(e)` is `G`; search the footnote name or the band), and the 25 small tables inside them. The band plan itself is in the rules that restate it (for amateur radio, 97.301 and 97.303); for the table, use the official chart. A frequency not named in a footnote or another rule is not findable here.
