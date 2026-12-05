# plan9: Plan 9 from Bell Labs

`plan9` serves the Plan 9 manual (sections 1-8) and the papers and manuals of `sys/doc` from the final Bell Labs 4th
Edition as re-released by the Plan 9 Foundation. It is built on `pkgdocs` with its own roff reader
(`plan9/roff.py`).

Install: `pip install "primarysource[plan9,mcp]"` (the extra adds nothing). Import: `primarysource plan9 import` (one
request, 68 MB, about 7 seconds; 12 MB stored). Serve: `primarysource mcp --collection plan9`. Tools: `plan9_read`,
`_outline`, `_search`, `_cite`, `_docs`, `_status`.

## 1. Source, read 2026-12-04

| | |
|---|---|
| Repository | `github.com/plan9foundation/plan9`, commit `ed1a9c21e3297d7497a48053d33683375c75fbb4` (2025-10-28, branch `main`) |
| Fetched from | `https://codeload.github.com/plan9foundation/plan9/tar.gz/<commit>`; compressed stream sha256 `7f9b27277645db3797b644b5eb1ec57b4b58320e0fe028d32c7e2a61c69d3c9a`, 16,134 members |
| Pin | manifest digest of the 596 selected files (3,379,307 bytes): `54ec46a78f523e8d8f375964ebf47cbdc9b1cbccbdf2904d3e7d7ba95892c5da` |
| Licence | **MIT**, from `LICENSE` ("Copyright 2021 Plan 9 Foundation"). `NOTICE` records the Bell Labs authorship and the earlier Lucent Public License 1.02; `README` says the fonts keep their owners' terms (none is read) |
| Placement | **layer** |

9front, the live fork, is **not** here: `git.9front.org` did not answer on 2026-12-04 and no GitHub mirror at
`9front/9front` exists. Its manual differs from the 4th Edition's. If the owner wants it, it is a second tree of this
collection; give the URL of an archive that works from the owner's network.

## 2. What is read

- every page `sys/man/1`..`8/<name>` that has a `.TH` line (549 pages; 16 files such as `INDEX` are skipped), as
  `<name>.<section>`: `intro.1`, `attach.5`, `bind.2`, `9p.2`. The `.TH` name is the id; a page that documents several
  names answers to each (`auth.5` reads `attach.5`), and the path spelling `5/attach` works;
- the `-ms` papers `sys/doc/*.ms` (31, as `doc/<name>`: `doc/9`, `doc/net`, `doc/names`, `doc/auth`, `doc/rc`,
  `doc/acme`, `doc/sam` ...). `doc/8½` (the window system paper) is not read: its directory name is not ASCII.

The reader (`roff.py`) takes the `-man` and `-ms` macros as structure: `.SH`/`.SS`/`.NH` become numbered sections,
`.PP`/`.LP`/`.IP`/`.TP` blocks (a labelled paragraph is `tag` then its text on the next line), `.EX`/`.nf`/`.P1` code,
`.TS` tables as rows with ` | `, `.EQ` as `[eqn] ...`, `.PS` figures as `[figure: pic source omitted]`, `.so` as
`[include] path`. It runs no request, defines no macro and expands no conditional; what it drops it counts in the
document's `warnings` (107 across the corpus, most of them `.de` definitions and `.if` lines).

## 3. Refs

`plan9:<doc>[@<commit>]§<section>[#<anchor>][¶<n>]`; a section is an id (`1`, `3.1`), an anchor (`name`, `synopsis`,
`description`, `see-also`), a heading or a unique part of one.

- `plan9:intro.1§NAME` - intro(1); `plan9:intro.5` - intro(5), the 9P protocol; `plan9:attach.5§DESCRIPTION` - attach(5);
  `plan9:9p.2` - the 9P server library; `plan9:doc/9§1` - "Plan 9 from Bell Labs".
- **There is no `9p(5)` in the 4th Edition**: the protocol is `intro(5)` and the message pages `attach`, `walk`, `open`,
  `read`, `stat`, `version`, `error`, `flush`, `clunk`, `remove` of section 5; `9p(2)` is the C library for writing a
  server. Whether 9front has a `9p(5)` was not checked, since 9front is not read.

## 4. Not here, measured

- 9front, as above. - Plan 9's `sys/doc` PDFs and PostScript; the `.ms` sources are read instead.
- `pic` figures are replaced by a note; `eqn` is kept as eqn source, not typeset.
