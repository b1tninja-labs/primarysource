# `cfr`: title 47 of the Code of Federal Regulations (FCC rules)

US rules on radio: Part 15 (unlicensed devices), Part 97 (amateur radio) and the other services. Standard library only.

```
pip install "primarysource[cfr,mcp]"
primarysource cfr import                    # fetches about 20 MB from www.govinfo.gov
primarysource cfr read "15.247(b)"
primarysource cfr search "spurious emissions"
primarysource mcp --collection cfr
```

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

The bulk file dated Nov. 17, 2026 (20 MB, UTF-8) was imported on 2026-12-13: the 16 default parts gave 21,921 sections and paragraphs. Of 1.1 million words of rule text (headings and source and authority notes aside), about 0.1% did not match in a word-for-word comparison, the ones sampled being formula symbols that are joined differently. 32 paragraph designations did not follow in sequence and are counted in their part's warning; they were not all checked by hand. The eCFR's frequency allocation table (2.106) was not checked.
