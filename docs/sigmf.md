# sigmf: the Signal Metadata Format specification

`sigmf` serves the SigMF specification sources at tag `v1.2.6`: `additional_content.md`, the JSON schemas, the
canonical extensions, `README.md` and `CHANGELOG.md`.

Install: `pip install "primarysource[sigmf,mcp]"`. Import: `primarysource sigmf import`.
Serve: `primarysource mcp --collection sigmf`. Tools: `sigmf_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

| | |
|---|---|
| Repository | sigmf/SigMF |
| Edition | tag `v1.2.6`, commit `418d9170c287ebd378122d65426b38b62a43ecf5` (2025-12-21) |
| Pin | manifest digest `305e963d679c76ae70b6036fc5a91674f3bad390e00c5bebe243b1c2adb6ecd6` |
| Licence | **CC-BY-SA-4.0** (`LICENSE.md`) |
| Placement | **volume**, credit on every citation |

`additional_content.md` uses LaTeX `\subsection` headings; the build turns those into Markdown headings before
the Markdown reader runs. The published HTML and PDF are generated and are not fetched.
