# `itur`: ITU-R Recommendations and Reports

Radiocommunication documents, fetched by the user from www.itu.int. ITU-T is the separate `itu` collection.

```
pip install "primarysource[itur,mcp]"
primarysource itur list
primarysource itur fetch                    # about 20 MB
primarysource itur search "necessary bandwidth"
primarysource mcp --collection itur
```

| doc_id | Document | Subject |
|---|---|---|
| `sm.1138` | SM.1138-3 | necessary bandwidth, with examples of emission designators |
| `sm.853` | SM.853-2 | necessary bandwidth |
| `sm.328` | SM.328-12 | spectra and bandwidth of emissions |
| `sm.329` | SM.329-13 | unwanted emissions, spurious domain |
| `sm.1541` | SM.1541-7 | unwanted emissions, out-of-band domain |
| `v.431` | V.431-9 | names of frequency and wavelength bands |
| `m.1677` | M.1677-1 | international Morse code |
| `m.1544` | M.1544-1 | qualifications of radio amateurs |
| `m.2410` | Report M.2410-0 | IMT-2020 minimum technical performance requirements |

## Terms

ITU's [terms of use](https://www.itu.int/en/about/Pages/terms-of-use.aspx) allow download and copy for personal, educational or non-commercial purposes with attribution, and withhold reproduction, distribution and derivative works. Notices inside the documents were not read. No text is in this repository or an image.

## Versions

Each address names one revision. When ITU replaces a Recommendation, update `primarysource/itur/data/sources.toml` from the listing page `https://www.itu.int/rec/R-REC-<number>/en`. The first fetch pins a digest; a changed file at the same address is refused until `--repin`.

## Checked and not checked

The versions were read from ITU's listing pages and every address answered a HEAD request on 2026-12-13. All nine documents were then downloaded and imported on 2026-12-16 (the eight in the table below were run on a real file for the first time; sections are counted after the fixes described under the table).

| doc_id | Sections | How it is cut | Caveats |
|---|---|---|---|
| `sm.1138` | 1 per PDF page (`p3`) | `by_page` | One large table whose numbered group labels restart; `p3` is the third page of the PDF, not printed page 3. A column can sit a line off its row, so **check the PDF before pairing an emission designator with a description** |
| `sm.853` | 8 | `annexes`: `front`, `1`-`3`, `Annex1`, `Annex1.1`, `Annex2`, `Annex3` | Formulae are extracted as mangled glyphs; read the PDF for the equations |
| `sm.328` | 146 | `annexes`: chapters 1-4, then `Annex1`-`Annex7` with their own numbering (`Annex3.1.2`) | Spectrum figures and tables come out as loose text; `4.1` is long because the contents of the annexes sit inside it |
| `sm.329` | 78 | `annexes`: chapters 1-6 (tables of limits are `4.2`-`4.6`), `Annex1`-`Annex6` | The limit tables are text, so a column can slip against its row: check the PDF before quoting a limit |
| `sm.1541` | 126 | `annexes`: chapters 1-2, `Annex1`-`Annex14` | Most of the content is in the fourteen annexes; the masks in the annexes are tables, with the same column caveat |
| `v.431` | 5 | `by_page` (`p1`-`p5`) | The band table: columns interleave, so check the PDF before reading a band's name against its limits. It has no numbered headings |
| `m.1677` | 20 | `annexes`: `front`, then `Annex1` and its paragraph numbers | The paragraph numbers inside the annex (`Annex1.1.1`) read as headings, and the last two (`Annex1.2.1`) restart after `Annex1.4`. The code table is one section |
| `m.1544` | 4 | `by_page` (`p1`-`p4`) | A short Recommendation with no numbered headings; the cover is `p1` |
| `m.2410` | 20 | `keep_bare_chapters`: `1`-`5`, `4.1`-`4.13`, `4.7.1`, `4.7.2` | Text before `1` (cover and notices, to line 68) belongs to no section. Tables of requirements are plain text |

What the first run showed. Annexes restart their numbering at 1, so the numbered-heading splitter read an annex's headings as stray children of the body chapters (`1.3.1` after `2.4.3`) or dropped them as repeated ids: `sm.853` came out as 3 sections with its three annexes inside the last, and `sm.1541` as 61 sections. `annexes` cuts each annex on its own and prefixes its ids (`Annex3.2`), and the text before the first heading (the cover, the contents and the "considering" and "recommends" text) is the section `front`. The splitter also dropped `m.2410` chapters 1-3 as a run of chapters with no subsection; `keep_bare_chapters` keeps them (nist and usb are cut as before). `v.431` and `m.1544` have no numbered headings and were already falling back to pages; that is now stated. Tests: `tests/test_itur.py` (invented text only). Not measured: a heading-by-heading comparison with the PDFs' own bookmarks, and every table against its page. The Radio Regulations are not included.
