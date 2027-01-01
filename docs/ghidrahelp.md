# ghidrahelp: Ghidra 12.2 help, GhidraDocs and selected notes

Four trees of `NationalSecurityAgency/ghidra` at the commit of the tag `Ghidra_12.2_build` (`8ca9077040cc`,
2026-10-15). Licence **Apache-2.0** (the repository's `LICENSE` and `NOTICE`), placement **layer**.

| Tree | What it holds | Pin (manifest sha256 of the selected files) |
|---|---|---|
| `pdb` | The two HTML help pages in `Ghidra/Features/PDB/src/main/help/help/topics/Pdb/` | `a2ce42e56ed311e9f355e3aa8e6d282aa66ab331372ad995d06ac988fd680d72` (measured 2026-12-20: 2 documents, 20 sections, 77 blocks, 19.6 KB; remeasured 2027-01-01) |
| `help` | Help HTML under `Ghidra/**/src/main/help/help/topics/` | `cf8e6ef481e335448e9e9fb06e9b796643a52d16cc73a0c4c9cf67af06b92413` (measured 2027-01-01: 249 files, 3.5 MB) |
| `docs` | GhidraDocs prose and SLEIGH HTML | `75f82757ea145ccd643a6a6c0d96521abec73f3eb5bd766bb05a9e5eea8e6dfd` (measured 2027-01-01: 20 files, 501 KB) |
| `notes` | Selected Markdown notes listed below | `1073f71bfbd1d6f99d324249729543d51503aab1c45e86151e1055304ba967b7` (measured 2027-01-01: 9 files, 749 KB) |

Digests were measured from a sparse git checkout of commit `8ca9077040cc43cd790babcfccf19475622a3e9a`. The pin is
the digest of the files `include` keeps, under the keys the fetcher returns: `pdb` keys are relative to the PDB
folder (`LoadPDB.html`, `PDB.htm`); `help` and `notes` keys are repository paths; `docs` keys are relative to
`GhidraDocs` (`CheatSheet.html`, `languages/html/sleigh.html`).

Import: `primarysource ghidrahelp import` (`git` over HTTPS; the repository is about 400 MB). `SPEC.fetch_pin`
chooses a `GitSubtree` per tree: `pdb` is one folder; `help` uses `HELP_TOPICS` as `subdirs`; `docs` is
`GhidraDocs`; `notes` names `NOTE_FILES` as `extra`. Evidence is `LICENSE` and `NOTICE`. Serve:
`primarysource mcp --collection ghidrahelp`.

## Fetch prefixes

- **pdb:** `Ghidra/Features/PDB/src/main/help/help/topics/Pdb` alone, so the digest of relative names stays valid.
- **help:** each `Ghidra/<group>/<module>/src/main/help/help/topics` directory listed as `HELP_TOPICS` in
  `catalogue.py` (39 directories at the pin). Several prefixes, so keys are repository paths.
- **docs:** `GhidraDocs`, with `include_docs` keeping the files below. One prefix, so keys are relative to that
  folder.
- **notes:** the named files in `NOTE_FILES` (`GitSubtree.extra`). Keys are repository paths: two notes are named
  `README.md`.
- **evidence:** `LICENSE`, `NOTICE`.

`FETCH_PREFIXES` in the catalogue is the union of the help topic directories, `GhidraDocs` and the note files.

## Include and exclude

**Kept**

- Help HTML (`.htm`, `.html`) under `Ghidra/**/src/main/help/help/topics/`, including nested pages such as
  Version Tracking provider help. Sample-extension help pages in that layout are kept.
- GhidraDocs root HTML: `CheatSheet.html`, `GhidraCodingStandards.html`, `GhidraFilesystemStorage.html`.
- `GhidraDocs/GettingStarted.md` (the tag Markdown; there is no HTML twin at that path).
- SLEIGH HTML: `GhidraDocs/languages/*.html` and `GhidraDocs/languages/html/*.html`.
- Markdown notes: `DevGuide.md`; `WhatsNew.md` and `ChangeHistory.md`; PyGhidra `README.md` files;
  `analyzeHeadlessREADME.md`; `svrREADME.md`; the GhidraDev and Sleigh Editor Eclipse plugin `README.md` files.

**Left out**

- Images (`.png`, `.gif`) beside the help and under GhidraDocs.
- `GhidraDocs/GhidraClass/` (class-slide HTML, course Markdown, exercise binaries and sources).
- `.slaspec`, scripts, Java, CSS, `manual_index.txt`.
- GhidraMCP, the javadoc zip, `GhidraBuild/Skeleton` help, and `empty.htm` outside the topics layout.
- Generated HTML twins of tag Markdown (the Debugger class materials are class slides and are already excluded).
- The Java that implements the PDB symbol store.

Javadoc is a separate future extra, not part of this collection.

## Readers and refs

Help and GhidraDocs HTML are HTML 4. The build strips `<blockquote>` so indented headings become sections, converts
with the core HTML reader (`readers/html.py`), and reads the result as Markdown. A heading's `<a name>` is its
anchor (`ghidrahelp:PDB#dia`). Anchors on list items are not kept. Markdown notes and `GettingStarted.md` are read
with the Markdown reader.

**PDB tree ids** stay the file stem, so these refs keep working when that tree is imported:

- `ghidrahelp:LoadPDB§Symbol Servers and Symbol Storage` (§1.1)
- `ghidrahelp:PDB`

The repository path without its extension is an alias of each PDB page.

**Other trees** use path-based ids (repository path without extension):

- `ghidrahelp:GhidraDocs/GettingStarted`
- `ghidrahelp:GhidraDocs/languages/html/sleigh`
- `ghidrahelp:DevGuide`
- `ghidrahelp:Ghidra/Features/PyGhidra/src/main/help/help/topics/PyGhidra/interpreter`

A file stem is an alias only when it is unique in that tree. `interpreter` is the stem of two help pages (Jython
and PyGhidra), so the path is required. `README` is likewise not unique among the notes. Help pages whose stem
is already a `docs` alias (`GettingStarted`, `CheatSheet`, `GhidraCodingStandards`, `GhidraFilesystemStorage`)
are not aliased: `GettingStarted` reads `GhidraDocs/GettingStarted`, and the Debugger help page is read by its
path.

The Load PDB section named above states, for what Ghidra expects of a Microsoft-style store: the single-level path
`<name>.pdb/<GUID as 32 hex digits><age in hex>/<name>.pdb` (an 8-digit ID for older tool chains), the two-level
form with the first two letters of the name as a bucket folder and `index2.txt` at the root, `pingme.txt` and a
`000admin` directory expected in a storage directory, and compressed files with a trailing underscore (`*.pd_`)
that Ghidra decompresses into its local storage. It describes Ghidra, not a Microsoft specification.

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
`HttpSymbolServer`, `SymbolFileInfo`, ...) is source code and is not imported. Javadoc is a separate future extra.
