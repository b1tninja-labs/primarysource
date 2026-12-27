# uefi: the UEFI Forum specifications

The catalogue at [uefi.org/specifications](https://uefi.org/specifications): UEFI, UEFI Platform Initialization
(PI), ACPI, the UEFI Shell and the PI Distribution Packaging specification, each in many versions and errata
editions. A document is one version of one specification, with an id made of the family and the version:
`uefi-2.11`, `pi-1.9`, `acpi-6.5`, `shell-2.2`, and `-a` for an errata edition (`uefi-2.10-a`). The catalogue
records for each its title, version, date, whether it is the current version or which edition succeeds it
(`superseded by`), the HTML edition's URL if there is one, and the PDF's URL.

Only editions the Forum publishes as HTML (`https://uefi.org/specs/<UEFI|PI|ACPI>/<version>/`) are imported. A
PDF-only edition is catalogued and listed as `pdf only, not imported`.

```
primarysource uefi fetch                  # the catalogue and the access terms
primarysource uefi sync                   # every current HTML edition, plus uefi-2.11 and pi-1.9
primarysource uefi sync --only acpi-6.5   # one named edition ("--only all" is every HTML edition)
primarysource uefi index                  # extract the stored pages again and rebuild the index; no network
primarysource uefi docs
primarysource uefi search "removable media file names" --doc uefi-2.11
primarysource uefi read "uefi:uefi-2.11§3.5.1.1"
primarysource uefi read "uefi:uefi-2.11#uefi-image-types"
primarysource uefi cite "uefi:pi-1.9-vol3§3.2.1.1"
```

## Fetching

One request per second, to `uefi.org` only, after `robots.txt` has been read; a URL it disallows is not requested.
The pages are kept byte for byte under `$PRIMARYSOURCE_HOME/uefi/pages/<edition>/`, with a `manifest.json` that
records each page's URL, size and sha256 (a page whose digest no longer matches is fetched again). A page that
could not be fetched is listed in the manifest and in the `sync` output, and every read of that document then
carries a `partial:` line naming the missing pages. Extracted sections are in `extracted/`.

The specifications page says the specifications are available to read only and grants no licence to distribute,
reproduce or implement them. The collection therefore never ships text: the corpus stays on the reader's disk,
like the ITU and USB-IF ones, and `catalog.json` records that note with the date it was read.

## Refs

- `uefi:uefi-2.11§3.5.1.1`: the section number the specification prints. ACPI and UEFI appendices are `A`, `A.1`.
- `uefi:uefi-2.11#uefi-image-types`: the HTML anchor the publisher gives a heading or a table. A table's anchor
  reads from its caption; `cite` on it names that one block.
- `¶n`: the nth block of the section (a paragraph, a table, a fenced code block).
- PI is one document per volume: `pi-1.9-vol1` to `pi-1.9-vol5`, and `pi-1.9` for the front matter and revision
  history. Each volume numbers its chapters from 1.

Tables come back as pipe tables with their caption in front, C structures and GUID definitions as fenced code
blocks, whole, never truncated; a long section pages by `max_tokens` at block boundaries.

## MCP tools

`uefi_search`, `uefi_read`, `uefi_cite`, `uefi_outline`, `uefi_docs` (`primarysource mcp --collection uefi`). A
running MCP server must be restarted to list them, or, with `--collection auto`, asked to `primarysource_reload`.
