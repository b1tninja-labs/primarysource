# llvmdocs: LLVM's documentation (`llvm/docs`)

One tree, `docs`: `llvm/docs/**/*.rst` and `**/*.md` of `llvm/llvm-project` at the commit of the annotated tag
`llvmorg-23.1.8` (`8bd1f7f0e771`, 2026-12-15). `llvm/docs` is one subdirectory, so `GitSubtree(subdir='llvm/docs')`
is the fetch. Measured 2027-01-01 from a sparse checkout of that subdirectory at the tag (the checkout lived
outside this repository): 1,228 documents (1,144 `.rst`, 84 `.md`), 9,631 sections, 33,812 blocks, 14,078,333
bytes selected.

Import: `primarysource llvmdocs import` (`git` over HTTPS, one commit with no blobs and then the blobs of
`llvm/docs/`; the repository is several gigabytes, so no tarball). Serve: `primarysource mcp --collection llvmdocs`.
Tools: `llvmdocs_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

Pin: tag object `14f30cd491b3` peeled to commit `8bd1f7f0e77138b8a5a310dd1d74e74510aa32a3` (`git ls-remote` and
`gh api`, 2027-01-01). Manifest sha256 `6e7db0f11828703c6af0e4ca492423e7ed66c4d6c0779ac2c2607f5687caae51` (full
digest in `catalogue.py`). The digest is `fetch.manifest_digest` of the selected files, paths relative to
`llvm/docs`. Remeasured 2027-01-01 from a live `GitSubtree` import of the pin; an earlier sparse-checkout
measurement of the same files did not match the bytes `git` returned.

Licence, from `llvm/LICENSE.TXT` at that commit (read 2027-01-01): the LLVM Project is under the Apache License
v2.0 with LLVM Exceptions. Recorded as `Apache-2.0 WITH LLVM-exception`; placement **layer**. The three community
pages `CodeOfConduct.rst`, `ReportingGuide.rst` and `ResponseGuide.rst` carry `SPDX-License-Identifier: CC-BY-3.0`
and are not imported. Images, `_themes`, `_static` and `conf.py` are not selected. Historical `.txt` notes stay
out with the other non-`.rst`/`.md` files.

`GitSubtree` is constructed with an empty evidence tuple: today's cone sparse-checkout adds the parent of a
slashed evidence path as a recursive directory, and the parent of `llvm/LICENSE.TXT` is the compiler tree. The
licence statement above is what was read from that file.

## Readers and refs

`.rst` is read with `pkgdocs.readers.rst`; `.md` with `pkgdocs.readers.markdown`. A document id is the path under
`llvm/docs` without the extension. At this tag the Language Reference is `LangRef.md`.

`llvmdocs:<path>[@<commit>]§<section>`:

- `llvmdocs:LangRef§Abstract`
- `llvmdocs:PDB/MsfFile§File Layout`
- `llvmdocs:SourceLevelDebugging§Debug information consumers`
- `llvmdocs:CommandGuide/llvm-dwarfdump§SYNOPSIS`

A section is an ordinal id, an anchor, a heading or a unique part of one. `¶n` counts blocks.

## Overlap with `dwarf`, `msdocs` and `info`

- **`dwarf`** holds the DWARF standards (and the GNU debug-information notes fetched as PDFs/pages). LLVM's
  `SourceLevelDebugging` and `CommandGuide/llvm-dwarfdump` describe how LLVM emits and dumps debug information.
- **`msdocs`** holds Microsoft's PE/COFF, Authenticode and the pdb-rs PDB/MSF/CodeView pages (the latter marked
  non-authoritative). LLVM's `PDB/` tree (`PDB/MsfFile`, `PDB/PdbStream`, `PDB/CodeViewSymbols`, ...) is LLVM's
  notes on the format its tools read and write.
- **`info`** holds the GNU manuals, including binutils (`readelf`, `objdump`) and GDB. LLVM's CommandGuide
  (`llvm-readelf`, `llvm-objdump`, `llvm-pdbutil`, `llvm-dwarfdump`) is the LLVM tool set.

A question about the standard or the Microsoft pages is answered from those collections; a question about LLVM's
IR, passes, PDB reader or command-line tools is answered here.

## Not done

`clang/docs`, `lld/docs`, `lldb/docs` and the other projects in llvm-project are other subdirectories and are not
imported. Sphinx builds of these pages (llvm.org/docs) were not compared with the tag.
