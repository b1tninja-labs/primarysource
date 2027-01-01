# hackrf: Great Scott Gadgets' HackRF manual

`hackrf` serves `docs/source/` of greatscottgadgets/hackrf at a pinned commit, read as reStructuredText: the
hardware, firmware, host tools, Opera Cake and Gateware chapters.

Install: `pip install "primarysource[hackrf,mcp]"`. Import: `primarysource hackrf import` (one request).
Serve: `primarysource mcp --collection hackrf`. Tools: `hackrf_read`, `_outline`, `_search`, `_cite`, `_docs`,
`_status`.

## 1. Source, pin and licence

| | |
|---|---|
| Repository | greatscottgadgets/hackrf, `docs/source/` |
| Edition | commit `6166455ade2685559d2472e8ec8e178f5279bd14`, 2026-11-24, label `main-2026-11-24` |
| Why not the release tag | `v2026.01.3` has no `gateware.rst`; main does |
| Fetched from | `codeload.github.com/greatscottgadgets/hackrf/tar.gz/<commit>` |
| Pin | manifest digest of the 38 selected `.rst` files, `4aad17169ae54c5a76e7c069687045dcd633cfd6cd6d6555fd9111a510af8b66` |
| Licence | **GPL-2.0-only**, inferred from repository `COPYING`. The RST files carry no SPDX tag |
| Placement | **layer**, with the GPL credit on citations |

`libhackrf` headers are BSD-style and are not in this collection. Chip datasheets stay out.

## 2. Refs

`hackrf:<doc>[@<commit>]§<section>[¶n]`. The document id is the RST file name without `.rst`:
`hackrf:updating_firmware`, `hackrf:gateware`.

## 3. Measured, not CI

2027-01-01: the pin's 38 RST files read with the existing RST reader, 158 sections, 418 blocks, 0 reader
warnings. Tests use invented RST.
