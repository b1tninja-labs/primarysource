# cdrom: El Torito, SUSP and Rock Ridge

`cdrom` serves three CD-ROM format documents from the owner's own copies: the "El Torito" Bootable CD-ROM Format
Specification 1.0 (`eltorito`), IEEE P1281 System Use Sharing Protocol 1.12 (`susp`) and IEEE P1282 Rock Ridge
Interchange Protocol 1.12 (`rrip`). They are not ISO standards (the `iso` collection) and not Ecma standards (`ecma`),
and they are one family (ISO 9660 add-ons), so the collection is named for the medium, as `compfmt` is for compression
formats. Joliet is **not** here: its specification was not downloaded (owner decision pending); ECMA-119 Annex C
(`ecma` 119, 5th and 6th editions) reproduces it.

Import: `primarysource cdrom import` (after the variable above; no network; it reads `sources/` in the collection's home, on this machine
`D:\reference\cdrom\sources`, or the folder named by `PRIMARYSOURCE_CDROM_SOURCES`). Serve: `primarysource mcp
--collection cdrom`. Tools: `cdrom_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`. A running MCP server
shows a new collection only after it is restarted, or, with `--collection auto`, after `primarysource_reload`
(`docs/mcp-auto.md`).

| | `eltorito` | `susp` | `rrip` |
|---|---|---|---|
| Document | "El Torito" Bootable CD-ROM Format Specification | IEEE P1281 System Use Sharing Protocol | IEEE P1282 Rock Ridge Interchange Protocol |
| Version, status | 1.0, 25 January 1995, Phoenix Technologies and IBM | Draft Standard 1.12, "adopted" 1994-07-08, an unapproved IEEE draft | Draft Standard 1.12, page footers dated 1994-08-07, an unapproved IEEE draft |
| Source (third-party copy) | pdos.csail.mit.edu `6.1810/2004/readings/boot-cdrom.pdf` | discmaster.textfiles.com (Amiga CD 1997 #5-6, `makecd_2.1`) `ieee_p1281.pdf` | people.freebsd.org `~emaste/rrip112.pdf` |
| PDF sha256 | `a906b6fa...` | `5b1c5636...` | `4af95880...` |
| Measured | 29 sections, 99 blocks | 23 sections, 118 blocks | 29 sections, 202 blocks |

URLs, byte counts and digests were recorded by the isokit project (`isokit/docs/sources.md`) when it fetched the files
on 2026-12-05; this collection re-hashed the PDFs and they match. No copy states a licence. El Torito's notice says it is available without charge for developing computer systems and
CD-ROM drives; the IEEE notice allows reproduction by standards participants only. Neither records a permission to
keep a copy, so the collection is **behind the terms gate**: `primarysource cdrom import` refuses until the owner sets
`PRIMARYSOURCE_CDROM_ACCEPT_TERMS` to `1` (`primarysource/terms.py`; the owner sets it, never a script or a test other
than on invented data). Placement is **volume**: the text is read from the user's own folder and is never part of an
image or of this repository. With nothing imported, a first read tries the import itself (a local read, no network
request) and, without the variable, answers with the refusal that names it.

## Reading

- Refs cite sections by their **printed** numbers: `cdrom:eltorito§2.1`, `cdrom:susp§5.1`, `cdrom:rrip§4.1.1`;
  a title also works (`eltorito§Validation Entry`). `§0` is the title page and notices. `1.0` is a top-level section
  and its children are `1.1`, `1.2` ...
- Headings are taken from each document's own contents list, so a table row (`0  Byte  Boot Indicator`) or a list
  item (`1. The CD-ROM may boot`) never starts a section. A contents entry whose heading is not found is a
  `warning:` footer line, not a silent loss.
- A unit (`¶n`) is a block up to a blank line, except that a figure or table is one unit: El Torito's from its
  `Offset Type Description` header to its `Figure n` caption; P1281 and P1282's from the `FIGURE n.` / `TABLE n.`
  caption through the non-prose blocks after it. Offsets and columns are as extracted.
- Page headers and footers are dropped, so a figure crossing a page is one unit.

## What the extraction lost (checked against the PDFs on 2026-12-06)

- **El Torito lists its figures after the text.** Figures 2 to 7 (validation entry, initial/default entry, section
  header, section entry, section entry extension, boot record volume descriptor) all follow section 2.5 and are
  blocks of `eltorito§2.5`, not of 2.1 to 2.4. Figures 8 and 9 are in 6.4.
- **El Torito Figures 5 and 6 (printed page 11) were scrambled in the `-layout` text**: byte 0 had no description,
  the "Boot Indicator" text sat on byte 1, and Figure 6's "Extension Indicator" likewise. At import the page is read
  again with `pdftotext -raw`, which keeps the rows in order, at the cost of single-spaced columns. Without
  `pdftotext` on `PATH` the layout text is kept and a `warning:` says so. The other figures were compared with the
  PDF and are intact.
- **P1281 and P1282**: the byte-position lists (`[n] "BP a to b - Name"`) and TABLE 1 (POSIX file modes) are intact. The
  schematic *box* figures (FIGURE 1 of each, the entry diagrams) lost their frame lines and some captions
  within them are jumbled, as in `FIGURE 1. "PX" System Use Entry`; the byte positions they show are also
  in the numbered paragraphs.
- Page numbers are not kept (a printed page number is not a ref); the `�` that the extraction wrote for the
  copyright sign is Windows-1252 and is decoded.

No table tool exists in the package (`pypdf` and `pdftotext` give text only), so nothing else was recovered from the
PDFs.

## Files

`primarysource/cdrom/`: `catalogue.py` (documents, provenance, pin, the raw-page repair), `reader.py` (the
contents-guided reader), `library.py` (the import from a folder; the checks are `pkgdocs`'), `cli.py`, `server.py`.
Tests: `tests/test_cdrom.py`, all on an invented "Widget" format.
