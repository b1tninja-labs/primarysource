# hvspec: Microsoft Hypervisor TLFS PDFs and the HV#1 requirements paper

Recorded 2026-12-17, asked for by `hvworker`. Microsoft's Learn landing page for the Hypervisor Top Level Functional
Specification (`learn.microsoft.com/en-us/virtualization/hyper-v-on-windows/tlfs/tlfs`) says no new TLFS PDFs will be
published, and links the last ones and a separate requirements paper in the `MicrosoftDocs/Virtualization-Documentation`
GitHub repository (`live` branch, folder `tlfs/`). This collection fetches those files from there, pins each by sha256,
extracts and indexes them in the owner's home. No text is in this repository. The current text of the specification is
the Learn pages, in `msdocs` family `tlfs` (`docs/msdocs.md`); the PDFs are for the versions and for the requirements
paper, which Learn does not carry.

```
primarysource hvspec list
primarysource hvspec fetch                  # 6 PDFs, 1 request a second, pinned by sha256
primarysource mcp --collection hvspec       # hvspec_search, hvspec_read, hvspec_outline, hvspec_info, hvspec_cite
```

**First use fetches.** With no corpus yet, the first tool call (`hvspec_search`, `hvspec_read`, ...) downloads the six
PDFs (about 15 MB, one request a second), indexes them and answers. No acceptance variable is needed: the documents
carry no click-through and are for "internal, reference purposes". `PRIMARYSOURCE_HVSPEC_NETWORK=offline` (or
`PRIMARYSOURCE_NETWORK=offline`, or a read-only process) turns it off and the "not fetched, run `primarysource hvspec
fetch`" error comes back. Implemented by `CorpusSpec.autofetch` and `refdocs.autofetch`; a document marked
`restricted` is never fetched that way.

Home: `$PRIMARYSOURCE_HVSPEC_HOME`, else `$PRIMARYSOURCE_HOME/hvspec`. The extra `[hvspec]` is `pypdf`; `pdftotext` does the
extraction and the table text, as in `docs/card.md`.

## Documents (downloaded 2026-12-17)

| doc_id | what (its own title page) | status | sha256 |
| --- | --- | --- | --- |
| `tlfs-6.0b` | Version 6.0b, February 2020 (Windows Server 2019, Revision B) | final: the last PDF | 858642504c86ed80b141862048b6d1327c0fe5237b666e4cbe41fb351faee92c |
| `tlfs-5.0c` | Version 5.0c, July 2018 (Windows Server 2016, Revision C) | superseded | dba5ad35fd697afab7c4edb137331b01f493b33f01aa0cde1a07cf2509f73873 |
| `tlfs-4.0b` | Version 4.0b, August 8, 2013 (Windows Server 2012 R2) | superseded | 615b6d9f716c1ef9ba5fe271d8a1f1494d7a9ad57cf97f8017ab989df9de1e93 |
| `tlfs-3.0` | Version 3.0a, August 8, 2012 (Windows Server 2012); Microsoft's page names the file v3.0 | superseded | 6d6d2ff351c3dcd07e6b7b5f13c054bde5509b3e19dce4de01bc954f5a6cbcf2 |
| `tlfs-2.0` | Version 2.0A, May 2012 (Windows Server 2008 R2); the page names the file v2.0 | superseded | bede196ac33cbd485da47e8d0ea6c3c3867e5351b68c88148397d9a3403c2e4a |
| `hv1-requirements` | "Requirements for Implementing the Microsoft Hypervisor Interface", June 13, 2012 (first publication; Windows 8 and Windows Server 2012) | final | 7602819ce9df065457dca126b253beb35effb8ebc1ab94a83347e1ed5dbfc6b7 |

Measured 2026-12-17 into a scratch home: 1651 sections over the six documents. `hvspec_read('tlfs-6.0b§2.4')` returns
"Microsoft Hypervisor CPUID Leaves" and a search for SynIC message buffers finds `tlfs-6.0b§11.3`. The requirements
paper is short (28 KB of text) and splits into few sections; read it by line range.

## Terms, as read 2026-12-17

- **TLFS PDFs.** Page 1 of 6.0b, 4.0b and 3.0a: "provided under the Microsoft Open Specification Promise", the
  furnishing of the materials "does not give you any license to these patents, trademarks, copyrights" beyond it, and
  "You may copy and use this document for your internal, reference purposes." (c) 2020 Microsoft (6.0b). The OSP text
  itself was not read. Free download from Microsoft's public repository, no click-through, so there is no terms gate;
  the copy stays in the owner's home, never in a repository or image.
- **Requirements paper.** Its disclaimer: provided "as-is", no legal rights to any Microsoft intellectual property,
  "You may copy and use this document for your internal, reference purposes." (c) 2012 Microsoft.

## Not right with the source

- Microsoft's landing page links v2.0 at `.../raw/live/master/tlfs/...`, which answers with an HTML page (225 KB), not a
  PDF. The file is at `.../raw/live/tlfs/...` like the others; that address is used.
- v5.0c's file name on the page is `v5.0C.pdf` in the link and `v5.0c` in the label; the link's spelling is used.
- The requirements paper was written for Windows 8 and Server 2012 and cites the TLFS of that time; check a value
  against `tlfs-6.0b` or the Learn pages.

## Tests

`tests/test_hvspec.py::test_the_shipped_source_list_is_pinned_and_names_the_tlfs_and_the_requirements_paper`,
`tests/test_hvspec.py::test_the_collection_is_registered_with_its_prefix`,
`tests/test_hvspec.py::test_the_first_use_fetch_runs_once_when_the_corpus_is_missing_and_not_when_the_network_is_off`,
`tests/test_hvspec.py::test_the_real_first_use_fetch_stands_down_when_the_network_is_off`.
