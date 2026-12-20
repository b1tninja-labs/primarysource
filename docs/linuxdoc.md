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
primarysource mcp --collection linuxdoc     # linuxdoc_search, linuxdoc_read, linuxdoc_outline, linuxdoc_cite, linuxdoc_docs, linuxdoc_status, linuxdoc_skipped, linuxdoc_versions
primarysource linuxdoc skipped              # the selected files an import left out, each with its reason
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

## Versions

A version is a kernel tag. `v6.6` is the **default**: pinned in the catalogue with its manifest digest, imported on first
use, and what a bare ref (`linuxdoc:arch/x86/boot§2`) reads. Any other release tag git.kernel.org offers (`v6.6.87`,
`v7.3`, `v7.4-rc1`) is imported **when a ref names it** or by `import --commit <tag>`, with no catalogue change:

```
primarysource linuxdoc versions              # pinned, imported and offered tags, newest first, each marked imported or not
primarysource linuxdoc versions v6.6 --limit 20
primarysource linuxdoc read "arch/x86/boot@v7.3§Memory Layout"      # imports v7.3 the first time (about 225 MB)
```

- The tag list comes from the git protocol (`aiogit.ls_remote_or_raise`: a few KB, no archive), so `versions` needs the
  `[linuxdoc]` extra (`aiogit`, MIT licence, one dependency, `aiohttp`; read 2026-12-17) and the network. Only
  `vN.N`, `vN.N.N` and `-rcN` tags are offered; an annotated tag is taken at its commit. On 2026-12-17 the source offered
  956 of them, the newest `v7.4-rc7`.
- **The digest of a tag outside the catalogue is not known ahead**: the first import records the manifest digest in
  the install record (trust on first use, `pinned: false` in the report), and a later import of the same commit must
  match it. The download is the same kind of snapshot, about 225 MB each, so naming a new tag in a ref downloads it
  once; `PRIMARYSOURCE_LINUXDOC_NETWORK=offline` stops that.
- A ref with `@<tag>` or `@<commit prefix>` reads that edition; the `cite:` line carries the commit, so a citation says
  which version it quoted. `linuxdoc_versions` is the MCP tool (only collections with a version source have it).
- `linuxhv` (`docs/linuxhv.md`) is the Hyper-V folder of one other tag (v7.3); it can be retired once v7.3 is imported
  here, and is kept until then.
- Only `v6.6` has been imported and measured. v7.3 and the rest have not been fetched.

## What is kept (measured 2026-12-17)

4,518 documents, 24,948 sections, 125,621 blocks, 0 reader warnings; about 97 MB stored with the index.

- `Documentation/**/*.rst` and `*.txt`: a document's id is the path without `Documentation/` and without `.rst`
  (`arch/x86/boot`, `arch/x86/zero-page`, `virt/hyperv/vmbus`); a `.txt` keeps its extension (so it cannot collide with an `.rst`).
- `arch/x86/include/uapi/asm/*.h` and `arch/x86/include/asm/e820/types.h`: ids are the full path
  (`arch/x86/include/uapi/asm/bootparam.h`). A header is one section, "Declarations", split into blocks at blank lines, each
  fenced; nothing is preprocessed.
- Refs: `linuxdoc:arch/x86/boot§The Real-Mode Kernel Header`, `linuxdoc:arch/x86/boot§2`, `linuxdoc:arch/x86/zero-page§0`,
  `linuxdoc:arch/x86/boot@ffc253263a13§15`, `...¶n` the nth block.

## Ids for paths the ref grammar cannot spell

The ref grammar (`DOC_PATTERN` in `pkgdocs/runtime.py`, a document id before the optional `@commit`) is a letter or digit
followed by letters, digits and `. _ / + -`; `§ # ¶ :` and whitespace separate the parts of a ref, and `@` starts the
commit. So a path was refused if it held a space, `,`, `(`, `)`, `=`, `#`, `:`, `%`, any non-ASCII character or any other
character outside that set, or began with `.`, `_`, `-`, `+` or `/`; and a path with `@` was worse, because the old check
accepted `foo@bar` and a ref then read it as document `foo` at edition `bar`, so that document could never be read. A
first import skipped 492 selected files this way (the list was not kept, and no installed edition was at hand to
re-measure it: the next import has none left for this reason, and `skipped` lists any that remain).

Decision: **escape, do not skip.** The collection's `doc_pattern` is the grammar plus `%XX` (`ID_PATTERN`), and `build` writes
each character it cannot hold as `%` and the two upper-case hex digits of each UTF-8 byte; a leading character that is not
a letter or digit is escaped too, and `%` itself is `%25`:

| path | id |
|---|---|
| `Documentation/foo bar.rst` | `foo%20bar` |
| `Documentation/_private.rst` | `%5Fprivate` |
| `Documentation/x@y1.rst` | `x%40y1` |
| `Documentation/100%.rst` | `100%25` |
| `Documentation/Café notes.txt` | `Caf%C3%A9%20notes.txt` |

- **Reversible and collision-free:** `%` is always escaped, so decoding is unambiguous (`unescape_id`) and two paths never
  share an id. The path stays in the document's metadata (`path`), and `docs`, `outline` and `cite` show the escaped id.
- **No existing id changes:** a path made only of allowed characters is its own id (`escape_id` returns it unchanged), and an
  escaped id has a `%` that no unescaped id can have. The one exception is an id with `@`, which could not be read before.
- Hex digits are accepted in either case in a ref; the id is stored upper-case. `%23` in the *section* part of a ref still
  means `#` as before; it is not touched in the id.
- It fits the grammar: `DOC_PATTERN` is unchanged for every other collection; only `linuxdoc` sets `doc_pattern`.

## Skipped files: counted, named and recorded

A file the filter selects can still be left out by the build, for one of two reasons, both recorded: **`not UTF-8
text`** (the reader refused its bytes) and **`id not a valid document name`**, which since the escape below holds only a
path that is not Unicode (a tar member name that was not UTF-8). A file over the per-file ceiling is not skipped but
refuses the whole import (`LIMITS`), and a file the filter does not select is only counted (`not selected`), so those
two never appear in the list.

The build returns the paths with the reasons, and the import writes them into the edition's `edition.json`
(`skipped_files`, beside the counts in `skipped`), so they can be read later with no import, no archive and no network:

```
primarysource linuxdoc skipped                    # <path>  <reason>, newest default edition, 200 a page
primarysource linuxdoc skipped "id not a valid"   # only the reasons that contain this text
primarysource linuxdoc skipped --version v6.6 --start 200
```

`linuxdoc_skipped(reason, limit, start, version)` is the MCP tool (every `pkgdocs` collection has it; one whose build
names no paths answers "no skipped files"). `status` and `versions` print one line under each imported edition,
`4,5xx documents from N selected files; M skipped (reason: n, ...)`, and `import` prints the counts and the first 20
paths, then points at `skipped`. An edition imported before this was recorded says "skips were not recorded"; import it
again to get the list.

## Left out, and not examined

- **Devicetree bindings (`.yaml`), images, scripts, sample code and every other non-text file** of `Documentation/`: the
  filter takes `.rst` and `.txt` only.
- Nothing selected is left out for its name any more (see below); the 492 files the first import skipped for it should be
  served by the next import (not yet run: it is a 225 MB download).
- **Headers other than the x86 uapi/asm and e820 ones.** Which other headers the documents cite when they define a layout
  was not scanned for; `include/uapi/` and the other architectures are not included.
- **Cross-references.** `include::`, `:ref:` and links in the reStructuredText are not resolved; the reader keeps their text.
- A `.txt` is read with the reStructuredText reader: plain text with no underlined headings is one flat section.

## Tests

`tests/test_pkgdocs_collections.py::test_linuxdoc_keeps_documentation_text_and_the_layout_headers_and_names_them_by_path`,
`::test_linuxdoc_builds_rst_text_and_header_documents_with_path_licence_and_sha256` and the parameterised pin, licence and
packaging checks over `SPECS`. They use invented text and no network. The real import was a run, not CI.
