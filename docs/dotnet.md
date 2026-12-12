# `dotnet`: the .NET runtime's additions to ECMA-335

```
primarysource dotnet import                       # six files from raw.githubusercontent.com
primarysource dotnet read "dotnet:ecma-335-augments§Heap sizes"
primarysource mcp --collection dotnet             # dotnet_read, _outline, _search, _cite, _docs, _status
```

ECMA-335's 6th edition is from 2012. What the .NET runtime has since added or corrected, and the debugging format
it uses, are Markdown files in `dotnet/runtime`, not Ecma publications. Read the standard itself with the `ecma`
collection (`docs/ecma.md` §7).

## 1. Source, pin, licence

Repository <https://github.com/dotnet/runtime>, directory `docs/design/specs`, commit
`9f757a11b5b2204df76292039aade675beb6d219` of `main` (2026-12-11 UTC), retrieved 2026-12-10. The pin is the
manifest digest of the six files, recorded in `dotnet/catalogue.py`.

| Document id | File | What it is |
|---|---|---|
| `ecma-335-augments` | `Ecma-335-Augments.md` | additions and corrections to the standard |
| `portable-pdb` | `PortablePdb-Metadata.md` | the Portable PDB debugging metadata format |
| `pe-coff` | `PE-COFF.md` | debug directory entries and deterministic PE/COFF files |
| `memory-model` | `Memory-model.md` | the .NET memory model, against ECMA-335's weaker one |
| `runtime-async` | `runtime-async.md` | a draft of changes for "runtime async" |
| `licence` | `LICENSE.TXT` | imported with them, as the licence asks |

Licence: MIT, "Copyright (c) .NET Foundation and Contributors" (the repository's `LICENSE.TXT` at that commit).
Nothing forbids local indexing, and nothing is behind a form or login.

## 2. Choices

- **Single files, not a tarball.** An archive of `dotnet/runtime` is far larger than six files, so `specs.py` reads
  each from raw.githubusercontent.com (one request a second) and packs them for the shared `pkgdocs` importer.
  `import --archive <tar>` takes such a tar made by hand.
- **`main`, not a release tag,** so the runtime-async draft is included. Moving the pin means a new commit and
  digest in `catalogue.py`.

## 3. Gaps

Tables are kept as Markdown rows. Links between the documents and into ECMA-335 are not turned into refs. The rest
of `docs/design` (the Book of the Runtime among it) is not collected.
