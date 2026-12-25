# `primarysource fetch`

One command that runs several collections' own download commands in turn, so a new machine does not need forty
separate invocations. It calls each collection's command with the arguments recorded in `primarysource/fetchplans.py`,
in the same process, and goes on to the next when one fails. Nothing here downloads by itself.

    primarysource fetch --list                       what each collection runs, and its kind
    primarysource fetch --all --dry-run              what `--all` would run
    primarysource fetch --all                        every `open` collection
    primarysource fetch tcg card --accept-terms      named collections, accepting their terms for this run

## Kinds

- **open**: the collection's docs record a licence that lets the owner copy the text, and nothing is asked of the
  owner. `--all` runs these. Some (`elf`, `dwarf`, `card`, `msos`) have a few sources behind the terms gate; their own
  command leaves those out unless `--accept-terms` is given with the collection named.
- **gated**: every source needs acceptance (`tcg`). Run only when named, and only with `--accept-terms` or the
  variable (`PRIMARYSOURCE_TCG_ACCEPT_TERMS=1`).
- **hold**: no gate, but the docs record personal-use or evaluation terms, no licence reading at all, an account, or a
  very large fetch (`bluetooth` 874 MB, `info` 342 MB, `openspecs` about 51 hours). `--all` leaves these out and says
  so; name one to run it. Whether any of them should be gated is the owner's decision; this table does not make it.
- **owner**: the owner supplies the files (`posix`, `iso`, `gm`, ...) or the collection is derived (`oid`).

`--all` does not take `--accept-terms`: one flag cannot accept the terms of publishers the owner has not named.

## Repeat runs

A collection whose own command downloads again on every run (the `import` of the pkgdocs collections) is marked
`once` and is skipped when the collection already has data (the test `primarysource mcp --collection auto` applies).
`--again` runs it anyway. A `once` fetch that fails or is interrupted leaves `.fetch-incomplete` in the collection's
folder, and the next `fetch` runs it again. A partial import made by the collection's own command leaves no such file.
A collection whose command skips what is installed (`fetch` of the refdocs collections)
always runs.

## Exit code

0 when every selected collection fetched or was skipped; 1 when any failed or was refused by the gate.
