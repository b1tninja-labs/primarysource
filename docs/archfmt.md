# archfmt: archive and codec format documents

`archfmt` serves the format documents `archivekit` (`D:\code\archivekit`, `docs/specs.md`) reads and no other collection
holds: the xxHash specification (XXH32 and XXH64), the Snappy block format and framing format, and the FreeBSD manual
pages `ar(5)` and `cpio(5)`. It is a sibling of `compfmt` and not a tree in it, for one reason: `compfmt`'s pins all
carry a measured digest and are fetched on first use, and these four are fetched file by file (like `truststore`)
with a digest that has **not been measured yet** (below). A tree without a digest must not ride along with trees that
have one.

Import: `primarysource archfmt import --allow-unpinned` (five requests, about 70 KB; see the list below). Serve:
`primarysource mcp --collection archfmt`. Tools: `archfmt_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

Placement **volume** for the whole collection: every notice below must travel with a copy, and the text is read from
the user's own import.

## Sources, pins and licence evidence

Resolved 2026-12-19 with `gh api` (trees, file sizes, git blob sha1, the licence files and the first lines of each
document for a notice). Nothing was downloaded to disk and no document was read in full.

| Tree | Files (path, bytes, git blob sha1) | Pin | Evidence |
|---|---|---|---|
| `xxhash` | `doc/xxhash_spec.md`, 35240, `1a544e9ba977010e824fc7b77aea97dda248351c` | Cyan4973/xxHash `e626a72bc232` (tag `v0.8.3`, 2024-12-29) | the document's own Notices section: "Permission is granted to copy and distribute this document for any purpose and without charge", provided the copyright notice and the notice are preserved (the same grant as lz4's documents). Repository `LICENSE` is BSD-2-Clause and is the library's |
| `snappy` | `format_description.txt`, 4388, `20db66c1f26b3f1850d7105344bc43216cbda7fb`; `framing_format.txt`, 5039, `9764e83de663dc5c3eafada510ac9ccf85324ffb` | google/snappy `6af9287fbdb9` (tag `1.2.2`, 2025-03-26) | neither file has a notice (their first lines are the title and the revision date); `COPYING` of the repository at that commit is BSD-3-Clause, "Copyright 2011, Google Inc.", and covers them as files of the repository |
| `freebsd` | `share/man/man5/ar.5`, 9927, `e26f385fe81570bb4a9c0ca2ef177bb0af79d9c8`; `contrib/libarchive/libarchive/cpio.5`, 13354, `cf84dfba8e68e7dad2a3e1e28ea33664060349bb` | freebsd/freebsd-src `188a89823921` (tag `release/15.2.0`, 2026-12-11; the commit `truststore` pins) | each page's header is the 2-clause BSD licence: "Copyright (c) 2010 Joseph Koshy" (ar, dated 2010-11-28) and "Copyright (c) 2007 Tim Kientzle" (cpio, dated 2011-12-23) |

Not recorded for lack of reading: whether the Snappy files were ever relicensed apart from the repository's `COPYING`
(the repository's licence is the only evidence), and the full text of each notice beyond the header lines.

### The download list a person must approve

| URL | Bytes |
|---|---|
| `https://raw.githubusercontent.com/Cyan4973/xxHash/e626a72bc2321cd320e953a0ccf1584cad60f363/doc/xxhash_spec.md` | 35240 |
| `https://raw.githubusercontent.com/google/snappy/6af9287fbdb913f0794d0148c6aa43b58e63c8e3/format_description.txt` | 4388 |
| `https://raw.githubusercontent.com/google/snappy/6af9287fbdb913f0794d0148c6aa43b58e63c8e3/framing_format.txt` | 5039 |
| `https://raw.githubusercontent.com/freebsd/freebsd-src/188a89823921121b43c933fdee8060a1775d8dab/share/man/man5/ar.5` | 9927 |
| `https://raw.githubusercontent.com/freebsd/freebsd-src/188a89823921121b43c933fdee8060a1775d8dab/contrib/libarchive/libarchive/cpio.5` | 13354 |

The first import is `primarysource archfmt import --allow-unpinned`; it prints each tree's `files sha256`, which
then goes into `_PINS` in `catalogue.py` and replaces `None` (a separate change, after a person has looked at what was
fetched). Until then nothing is fetched on first use: `tests/test_archfmt.py::test_a_pin_with_no_measured_digest_installs_nothing_without_allow_unpinned`.

## Where each reader stands

- `xxhash_spec` is read as Markdown. The real file's headings have not been read here; section refs are by heading.
- `format_description` and `framing_format` are read by the printed-number text reader (`readers/numbered_text.py`),
  which falls back to one section with a warning when a file has no numbered headings. **Not verified against the real
  files**: whether their headings are numbered that way is unknown until the first import.
- `ar.5` and `cpio.5` are read as mdoc (`readers/mdoc.py`), as `truststore` reads certctl(8). The reader's own tests are
  on invented pages; the real pages' macros are unchecked, and a macro it does not know is named in the document's
  warnings.

## Not here, and why

| Source | Decision |
|---|---|
| PKWARE APPNOTE.TXT (ZIP) | **Left out.** archivekit reads it from `pkware.cachefly.net/webdocs/casestudies/APPNOTE.TXT`, a CDN path with no version, tag or commit to pin. The publisher's page (`support.pkware.com`) redirects to a Salesforce site that rendered only a loading notice and answered 401 on the article path, so its terms were not read. The robots.txt of `pkware.cachefly.net` was a 404. No licence that permits a local copy was seen. If the owner reads the terms and wants it, the route is a gated tree of the owner's own file, as `cdrom` does |
| WinZip "AES Encryption Information" (extra field 0x9901) | **Left out.** `https://www.winzip.com/en/support/aes-encryption/` states "Copyright© 2003- Corel Corporation" and "All Rights Reserved" (document version 1.04, last modified 2009-01-30) and grants no permission to copy; the BSD or GPL licence it mentions covers Dr. Gladman's AES code only. Its robots.txt does not disallow the page. The page is not versioned, so there is nothing to pin |
| xz, lzma, LZ4 | Already in `compfmt` |
| ZIP, tar, rpm, deb in other collections | `deb(5)` is in `debpolicy`; the rpm documents are in `rpmdocs`; the `man` collection is the Linux man-pages, which has no `ar(5)` or `cpio(5)` from FreeBSD |
| GNU tar manual nodes, `snappy-java` and Hadoop source | Not placed: not read, and the last two are source code, not specifications |
| bzip2, `.lzma` | No official document; see `boot-sources.md` |
