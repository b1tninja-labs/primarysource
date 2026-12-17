# linuxdoc: the Linux kernel's Documentation/ tree at v6.6, and the x86 layout headers

Recorded 2026-12-17, asked for by `hvworker` (the owner approved git.kernel.org, tag v6.6, about 225 MB, by that source
only). It serves the `.rst` and `.txt` files of `Documentation/` of torvalds/linux at the tag `v6.6` (commit
`ffc253263a1375a65fa6c9f62a893e9767fbebfa`, the series of the 6.6.x kernels), plus the headers that define the layouts
the x86 boot documents describe, through `pkgdocs` like `kconfig` and `linuxhv`. Each document records its source path,
its licence and the sha256 of its source bytes. `linuxhv` (`docs/linuxhv.md`) holds a newer tag of the Hyper-V folder
alone; this collection is the whole tree at the older, host-matching tag.

```
primarysource linuxdoc import               # first use does this by itself; one request, about 225 MB, read as a stream
primarysource linuxdoc search "zero page boot_params"
primarysource mcp --collection linuxdoc     # linuxdoc_search, linuxdoc_read, linuxdoc_outline, linuxdoc_cite, linuxdoc_docs, linuxdoc_status
```

## Source, pin and licence

- **Fetched from** `https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/snapshot/linux-<commit>.tar.gz`: the
  repository snapshot, the only way git.kernel.org gives a subtree. It is about 225 MB compressed (224,912,857 bytes on the
  identical cdn.kernel.org file, measured 2026-12-17). It is read as a stream, never extracted to disk; the raw archive is
  not kept. The size ceilings are raised for this tree only (`LIMITS` in `catalogue.py`).
- The import measured 2026-12-17 used the snapshot named by the tag (`.../snapshot/linux-6.6.tar.gz`); the catalogue asks for the
  one named by the commit (the pin test requires the commit in the URL), which answered HEAD with the same `Etag`
  shape. The two were not compared byte for byte (a second 225 MB download was not approved); the manifest digest
  below is what an import checks, so a difference would be refused, not served.
- **Pin:** the manifest digest of the 4,518 selected files, `7207d9a85bed1a6836f3326b1d185ffc77807c2bbe33f81df0c3e6b850cceab2`
  (an import checks it; a mismatch yields nothing). `git ls-remote` gave the tag object `5260836abb7056beed3f3f0d0e4262c11f36f0d0`
  and the commit `ffc253263a1375a65fa6c9f62a893e9767fbebfa`.
- **Licence:** GPL-2.0-only (`COPYING`: "GPL-2.0 WITH Linux-syscall-note"; `Documentation/process/license-rules.rst`: "GPL
  version 2 only", as read for `kconfig`). A file's own SPDX tag is recorded as its licence; otherwise
  `GPL-2.0-only (COPYING, no file tag)`. The uapi headers carry the syscall note. Placement is **layer**. Reading these as
  a reference is documentation use; copying their text into another work carries the GPL.

## What is kept (measured 2026-12-17)

4,518 documents, 24,948 sections, 125,621 blocks, 0 reader warnings; about 97 MB stored with the index.

- `Documentation/**/*.rst` and `*.txt`: a document's id is the path without `Documentation/` and without `.rst`
  (`arch/x86/boot`, `arch/x86/zero-page`, `virt/hyperv/vmbus`); a `.txt` keeps its extension (so it cannot collide with an `.rst`).
- `arch/x86/include/uapi/asm/*.h` and `arch/x86/include/asm/e820/types.h`: ids are the full path
  (`arch/x86/include/uapi/asm/bootparam.h`). A header is one section, "Declarations", split into blocks at blank lines, each
  fenced; nothing is preprocessed.
- Refs: `linuxdoc:arch/x86/boot§The Real-Mode Kernel Header`, `linuxdoc:arch/x86/boot§2`, `linuxdoc:arch/x86/zero-page§0`,
  `linuxdoc:arch/x86/boot@ffc253263a13§15`, `...¶n` the nth block.

## Left out, and not examined

- **Devicetree bindings (`.yaml`), images, scripts, sample code and every other non-text file** of `Documentation/`: the
  filter takes `.rst` and `.txt` only.
- **492 selected files whose names the document-id grammar cannot hold** (skipped and counted by the import). Which
  they are was not listed; the characters the grammar allows are letters, digits and `. _ / + -`.
- **Headers other than the x86 uapi/asm and e820 ones.** Which other headers the documents cite when they define a layout
  was not scanned for; `include/uapi/` and the other architectures are not included.
- **Cross-references.** `include::`, `:ref:` and links in the reStructuredText are not resolved; the reader keeps their text.
- A `.txt` is read with the reStructuredText reader: plain text with no underlined headings is one flat section.

## Tests

`tests/test_pkgdocs_collections.py::test_linuxdoc_keeps_documentation_text_and_the_layout_headers_and_names_them_by_path`,
`::test_linuxdoc_builds_rst_text_and_header_documents_with_path_licence_and_sha256` and the parameterised pin, licence and
packaging checks over `SPECS`. They use invented text and no network. The real import was a run, not CI.
