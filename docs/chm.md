# `chm`: Compiled HTML Help files

Your own `.chm` files (old Windows and vendor SDK manuals), read in place and served with refs. The parser is this
package's own, `primarysource/readers/chm.py` (container, metadata, table of contents) and `readers/lzx.py` (the
compression), standard library only: the `[chm]` extra adds nothing.

## Use

```
primarysource chm import manual.chm          # or a folder; no argument reads the .chm files in the home
primarysource chm import other\manual.chm --as manual-v2
primarysource chm search "key exchange"
primarysource chm outline manual
primarysource chm read "chm:manual§html/topic.htm"
primarysource mcp --collection chm           # needs [mcp]
```

The home is `PRIMARYSOURCE_CHM_HOME`, else `$PRIMARYSOURCE_HOME/chm`, else the per-user data directory.

A ref is `chm:<doc>[§<topic>][¶n]`. `<doc>` comes from the file name; `<topic>` is the file's path inside the help
file (space, `%`, `#`, `§`, `¶` and `:` percent-encoded); `¶n` counts blocks. A book that only groups other topics
is `§book-<n>`. Book numbers follow the contents file, so cite a topic when the ref has to last.

## What the reader does and does not do

- Reads ITSF versions 2 and 3, stored and LZX (`LZXC` 1 and 2) content, and the `.hhc` table of contents.
- Decodes only the reset intervals a file touches. Nothing is unpacked to disk.
- Not done: the binary contents (`#TOCIDX`) and index (`.hhk`), the file's own full-text index, links between
  topics or help files, images, and LZX's x86 call translation (refused with an error). A help file with no `.hhc`
  lists its topics in file name order, with a warning.
- A topic over 4 MiB is left out with a warning. A help file over 2 GiB, or declaring over 4 GiB of content, is
  refused, as is any single member over 256 MiB. The file is memory-mapped on import.

## Evidence

The tests build their own help files and LZX streams from invented text (`tests/chmfixture.py`). The encoder there
was written beside the decoder, so it pins behaviour and proves nothing about real files. That was measured on
2026-11-28 against 7-Zip, on the distinct `.chm` files installed on one Windows 11 machine (Windows, Office, VBA,
7-Zip, PuTTY, PyWin32, Visual Studio tools, a printer driver's help in some thirty languages):

- 94 of 95 files read; the other was empty (0 bytes).
- 19,210 files inside them, 75.6 MB, no byte differing from 7-Zip's extraction.
- Verbatim, aligned-offset and uncompressed blocks all occurred. Window sizes met: 64 KiB (93 files) and 128 KiB
  (one). Larger windows are untried on real data.
- Found this way: the last match of the content can run past the declared length, which the decoder now cuts.
- 69 files gave no table of contents. The ones looked at ship no `.hhc`; the rest were not examined.

The format was implemented from prior knowledge of it; no specification or other reader's source was copied into
the tree. Microsoft's HTML Help Workshop download links answered 404 on the same day, so no stream compressed to
order was tested.

## Licensing

A help file stays under its publisher's terms. The collection keeps extracted text in your home directory and
nothing in the repository or a wheel. There is no terms gate, since no one publisher is named; serve it on your own
machine unless a file's licence says otherwise.
