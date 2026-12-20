# ghidrahelp: Ghidra's help for PDB loading and symbol servers

One tree, `pdb`: the two HTML help pages in `Ghidra/Features/PDB/src/main/help/help/topics/Pdb/` of
`NationalSecurityAgency/ghidra` at the commit of the tag `Ghidra_12.2_build` (`8ca9077040cc`, 2026-10-15): `LoadPDB`
(Load PDB: symbol servers and symbol storage, menu actions, troubleshooting) and `PDB`. Measured 2026-12-20: 2 documents,
9 sections, 63 blocks, 19.6 KB.

Import: `primarysource ghidrahelp import` (`git` over HTTPS, one commit with no blobs and then that one folder; the repository
is about 400 MB). Serve: `primarysource mcp --collection ghidrahelp`. Pin: manifest sha256
`a2ce42e56ed311e9f355e3aa8e6d282aa66ab331372ad995d06ac988fd680d72`. Licence **Apache-2.0** (the repository's `LICENSE`),
placement **layer**.

The pages are HTML 4, converted with the core HTML reader (`readers/html.py`) and read as Markdown. Refs:
`ghidrahelp:LoadPDB§Symbol Servers and Symbol Storage` (§1.1). That section states, for what Ghidra expects of a Microsoft-style
store: the single-level path `<name>.pdb/<GUID as 32 hex digits><age in hex>/<name>.pdb` (an 8-digit ID for older
tool chains), the two-level form with the first two letters of the name as a bucket folder and `index2.txt` at the root,
`pingme.txt` and a `000admin` directory expected in a storage directory, and compressed files with a trailing underscore
(`*.pd_`) that Ghidra decompresses into its local storage. It describes Ghidra, not a Microsoft specification.

## Not done

The Java that implements the store (`Ghidra/Features/PDB/src/main/java/pdb/symbolserver/`: `LocalSymbolStore`,
`HttpSymbolServer`, `SymbolFileInfo`, ...) is source code and is not imported; the screenshots in the help folder are not kept.
