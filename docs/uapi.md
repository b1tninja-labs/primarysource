# uapi: the UAPI Group specifications

`uapi` serves `specs/` of uapi-group/specifications at a pinned commit, read as Markdown: UAPI.1 Boot Loader
Specification, UAPI.2 Discoverable Partitions, UAPI.3 Discoverable Disk Images, UAPI.4 Extension Images, UAPI.5
Unified Kernel Images, UAPI.7 Linux TPM PCR Registry, UAPI.8 package metadata, UAPI.10 version format and the rest.

Import: `primarysource uapi import` (one request, about 1 MB). Serve: `primarysource mcp --collection uapi`. Tools:
`uapi_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

## 1. Source, pin and licence

| | |
|---|---|
| Repository | uapi-group/specifications, `specs/` (the repository has no release tags) |
| Edition | commit `440877a4078a1727960f969b70c72d336848a7e4`, 2026-12-02, label `main-2026-12-02` |
| Fetched from | `codeload.github.com/uapi-group/specifications/tar.gz/<commit>`, read with `subdir="specs"` |
| Pin | manifest digest of the 19 selected files, `a3ec18034456080165e18f0e6cbce3b2360d6cb1ba5136abfea250401650ab27` |
| Licence | **CC-BY-4.0**: the repository README says "All specifications are licensed under CC-BY-4.0"; 17 files carry that SPDX tag, one `CC0-1.0`, one none. Recorded per document |
| Placement | **volume**; the citation carries the credit |

The `website/` tree and `sysext.md` (a redirect stub) are not read. Measured 2026-12-05: 19 documents, 342 sections,
1,467 blocks, 0 warnings.

## 2. Refs

`uapi:<doc>[@<commit>]§<section>[#anchor][¶n]`; `<doc>` is the file name without `.md` (`unified_kernel_image`) or
`UAPI.5`. The page "UAPI.5 Unified Kernel Images" says whether `.linux` is a PE image only by implication; read the
text rather than this summary. Because the pin is a commit of `main`, later imports may differ: name `@440877a4`.

## First use

With nothing imported, the first command or tool that reads data fetches the pinned edition itself, unless the
network setting is `offline` or the process is read-only. `status` never fetches. The fetch is `pkgdocs`'s own: https
only, the named hosts, one request a second, the manifest digest above checked against the bytes read.
