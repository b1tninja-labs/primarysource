# ghidrahelp: Ghidra's help for PDB loading and symbol servers

One tree, `pdb`: the two HTML help pages in `Ghidra/Features/PDB/src/main/help/help/topics/Pdb/` of
`NationalSecurityAgency/ghidra` at the commit of the tag `Ghidra_12.2_build` (`8ca9077040cc`, 2026-10-15): `LoadPDB`
(Load PDB: symbol servers and symbol storage, menu actions, troubleshooting) and `PDB`. Measured 2026-12-20: 2 documents,
20 sections, 77 blocks, 19.6 KB.

Import: `primarysource ghidrahelp import` (`git` over HTTPS, one commit with no blobs and then that one folder; the repository
is about 400 MB). Serve: `primarysource mcp --collection ghidrahelp`. Pin: manifest sha256
`a2ce42e56ed311e9f355e3aa8e6d282aa66ab331372ad995d06ac988fd680d72`. Licence **Apache-2.0** (the repository's `LICENSE`),
placement **layer**.

The pages indent sections with `<blockquote>`, which is removed before conversion so their headings become sections;
a heading's `<a name>` is its anchor (`ghidrahelp:PDB#dia`). Anchors on list items are not kept.
The pages are HTML 4, converted with the core HTML reader (`readers/html.py`) and read as Markdown. Refs:
`ghidrahelp:LoadPDB§Symbol Servers and Symbol Storage` (§1.1). That section states, for what Ghidra expects of a Microsoft-style
store: the single-level path `<name>.pdb/<GUID as 32 hex digits><age in hex>/<name>.pdb` (an 8-digit ID for older
tool chains), the two-level form with the first two letters of the name as a bucket folder and `index2.txt` at the root,
`pingme.txt` and a `000admin` directory expected in a storage directory, and compressed files with a trailing underscore
(`*.pd_`) that Ghidra decompresses into its local storage. It describes Ghidra, not a Microsoft specification.

## Where the Java at the same tag differs from the help

Read 2026-12-23 in `pdb/symbolserver/` (not imported); file names and line numbers at the tag.

- `pingme.txt` and `000admin` are not required. Only with both does local detection use `index2.txt`; otherwise the level
  is guessed from the contents (`LocalSymbolStore` 144-181).
- HTTP: a `HEAD index2.txt` picks the level and any failure means one level, cached (`AbstractSymbolServer` 66-73,
  `HttpSymbolServer` 155-175).
- The GUID or signature is written uppercase and the age in lowercase hex (`SymbolFileInfo` 213-217, 242-244). The
  two-level bucket is lowercased and the file name is not (`AbstractSymbolServer` 87), so a case-sensitive store can miss.
- Compressed names replace the last character of the extension with `_`, the uncompressed name is tried first
  (`AbstractSymbolServer` 53-54, 123-133), and a flat-directory search does not look for `.pd_`.

## Not done

The Java that implements the store (`Ghidra/Features/PDB/src/main/java/pdb/symbolserver/`: `LocalSymbolStore`,
`HttpSymbolServer`, `SymbolFileInfo`, ...) is source code and is not imported; the screenshots in the help folder are not kept.
