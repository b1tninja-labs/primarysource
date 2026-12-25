# `dmtf`: DMTF specifications (CIM and WBEM), from the user's own PDFs

```
pip install "primarysource[dmtf]"                    # pypdf, needed only to import
primarysource dmtf import D:\reference\dmtf          # after setting PRIMARYSOURCE_DMTF_ACCEPT_TERMS=1
primarysource dmtf read "dmtf:DSP0004-2.8.0§5.2"
primarysource mcp --collection dmtf                  # dmtf_read, dmtf_search, dmtf_outline, dmtf_cite, dmtf_docs
```

The repository holds no DMTF text. Home: `PRIMARYSOURCE_DMTF_HOME`, else `$PRIMARYSOURCE_HOME/dmtf`.

## 1. Terms: what is known

- **The owner's reading, 2026-12-10:** the owner read DMTF's terms and reports that the documents appear to be openly
  available with no use restrictions.
- **A notice read here, 2026-12-10.** `https://schemas.dmtf.org/wbem/cim-xml/2/dsp8044_2.4.0.xsd` (DSP8044 2.4.0, dated
  2014-01-16, a DMTF Standard) carries "All rights reserved" and lets members and non-members reproduce DMTF
  specifications and documents "for uses consistent with this purpose" (the DMTF's: promoting enterprise and systems
  management and interoperability), with correct attribution; the version and release date are to be noted. It also
  warns that implementing may involve third-party patent rights. That is a permission with conditions, **narrower
  than "no restrictions"**.
- **Not verified.** The website's Terms of Use and the notices on DSP0004, DSP0200, DSP0201 and DSP0207 themselves
  have not been read by a session of this project: `www.dmtf.org` answered with HTTP 403 on 2026-12-06
  (`docs/cim-sources.md` §1.3).
- So the collection is local-only behind the terms gate (`docs/terms-gate.md`), like `can`: no text in the repository,
  a wheel or an image, and each user who imports makes their own statement. Citations name the number and version.

## 2. Files and refs

Download the PDFs in a browser; this package fetches nothing. `import` goes by file name, which has to carry the
number and the version (`DSP0004_2.8.0.pdf`), and the document id is both (`DSP0004-2.8.0`), so two versions never
overwrite each other. Any DSP number is accepted; titles are filled in for DSP0004, DSP0200, DSP0201 and DSP0207.
Clauses come from the PDF's bookmarks (numbered headings when it has none) and `¶n` counts sentences.

### Automatic fetch: considered and rejected

Fetching the PDFs on first use, as other collections do, was considered and not built. `www.dmtf.org` refused
automated requests with HTTP 403 on 2026-12-06, the website's terms are unverified in this repository, and the PDFs
are the owner's to supply. `schemas.dmtf.org` does serve files, but those are the CIM Schema (the separate
`cimschema` collection), not these specifications. So when nothing is imported the error says the owner downloads the
PDFs from dmtf.org in a browser, runs `primarysource dmtf import <folder>`, and needs
`PRIMARYSOURCE_DMTF_ACCEPT_TERMS` set first.

## 3. Not checked

No DMTF PDF had been imported when this was written: the tests use an invented standard. Clause cutting on the real
documents, and the cover pattern `identify` looks for, are unverified until the first real import.

## 4. Machine-readable material on schemas.dmtf.org (looked at 2026-12-10, nothing imported)

`https://schemas.dmtf.org/wbem/` is an open directory listing on a different host from `www.dmtf.org` (no
`robots.txt`). It holds the **CIM Schema** (the class definitions) and XSD/WSDL files and registries, not the four
specifications this collection imports:

| Path | What |
|---|---|
| `cim-xml/2.2.0/cim-schema/<version>/` | one CIM-XML file per class with qualifiers and descriptions; schema versions 2.29.0 to 2.55.0 (`+` variants include experimental classes). 2.55.0: 1,649 files (1,587 `CIM_`, 61 `PRS_`, a class index) |
| `cim-html/<version>/` | the same schema as a browsable HTML application |
| `cim-xml/2/` | the DSP8044 XSD for CIM-XML |
| `wsman/1/`, `wscim/1/`, `messageregistry/1/` | XSD and WSDL files, among them the message registry schema (DSP0228) |

The per-class XML is the `cimschema` collection (`docs/cimschema.md`), built 2026-12-10.

The owner had `PRIMARYSOURCE_DMTF_ACCEPT_TERMS=1` added to the checkout's `.env` on 2026-12-10, which is their statement
under `docs/terms-gate.md`.
