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

The versions were read from ITU's listing pages and every address answered a HEAD request on 2026-12-13. Only SM.1138-3 has been downloaded and imported. It is one large table whose numbered group labels restart, so the heading splitter found 3 sections starting two thirds of the way in; it is now cut by page (`by_page` in the source list): `p3` is the third page of the PDF, not printed page 3. In the extracted text a column can sit a line off its row, so **check the PDF before pairing an emission designator with a description**. The other eight have not been imported, and how well they split is unknown. The Radio Regulations are not included.
