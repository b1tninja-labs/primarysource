# The `itu` collection: whole series, not a pinned list

ITU-T recommendations, fetched by the user from itu.int. Until now the collection could read only the editions
hand-registered in `primarysource/itu/sources.py` (X.660, X.680-X.697, X.500-X.530). It now admits whole series by
policy: **H, T and X**, with any other letter a one-line change to `admit.ADMITTED_SERIES`.

## What ITU's terms say (read 2026-12-02)

- `https://www.itu.int/robots.txt` disallows `/itudocs/`, `/res/`, `/cgi-bin/` and some named `dms_pub` paths; `/rec/`,
  which holds the catalogue pages and `dologin_pub.asp`, is not disallowed. The catalogue crawler only ever reads
  `/rec/`, at one request per second, with an identifying User-Agent and a disk cache.
- The website terms of use (`/en/about/Pages/terms-of-use.aspx`) say nothing about robots or automated retrieval. They
  permit downloading, copying and use of content "for personal, educational, or non-commercial purposes" with the
  source acknowledged and notices kept, and forbid modifying, reproducing, distributing or selling it, or using it
  commercially, without written permission. ITU publications "may be governed by specific licensing terms".
- `https://www.itu.int/en/ITU-T/publications/Pages/recs.aspx` says the vast majority of Recommendations are available
  as PDF free of charge once finally published, and that texts which are not free include common ITU-T | ISO/IEC texts
  under special arrangements. The catalogue's per-asset access class ("free" or TIES-only) is the authority for any one
  document, and the admission rule reads it.
- Each recommendation's page iii reserves all rights. That is why no text is in this tree, and why a fetch is a command
  the user runs.

Nothing found forbids a user fetching the free PDFs they need by script for their own non-commercial use. This
collection does not redistribute, and the PDFs live under `$PRIMARYSOURCE_HOME/itu`.

## The registration rule (`primarysource/itu/admit.py`)

In an admitted series, resolved from the series catalogue that `primarysource itu catalog sync <letter> --details`
writes into `$PRIMARYSOURCE_HOME/itu/catalog/`:

| Edition | Resolves | Why |
|---|---|---|
| in force (not prepublished), with a free English PDF | `T.125`, or `T.125#1998-02` | the policy |
| in force, two such editions | `KeyError`: name one | ambiguity is an error |
| superseded | only as `T.125#1994-04` | "on request"; ITU lists no assets for it, so the id is derived from the component id and a login page is refused at fetch |
| in force, no free English PDF | refused, with the reason | TIES-only |
| prepublished | refused | a draft digest would pin a draft |
| in `sources.NOT_REGISTERED` | refused | the existing reasons stand |
| series not admitted, or no catalogue yet | refused, naming the sync command | |

The hand-registered editions answer first and unchanged: `sources.resolve` consults `IN_FORCE` and `SUPERSEDED`
before it asks `admit`, so X.660, X.680-X.697 and X.500-X.530 keep their code-pinned digests.

Behaviours worth knowing:

- An edition's key is its month, not its component id: two components of one month (different state letters) are one
  edition, and the one in the "in force" section is kept. Two different months in force remain an ambiguity.
- A series file that is truncated or not JSON is an error naming the file and the `catalog sync <letter> --details`
  action; it is never read as an empty catalogue. Only a file that does not exist means "not synced". The catalogue is
  written through a temp file and `os.replace`, and `catalog sync` of a listing replaces a corrupt file.
- A hand-registered edition still wins over a newer catalogue edition of the same number. `admit.shadowed(letter)`
  lists the catalogue in-force keys it hides, and `catalog sync` prints one line when that is not empty.
- Refs are case-sensitive: `t.125` is refused, and the message says to write `T.125`. `admit.explain_action(key)`
  returns (reason, action); `explain(key)` joins them for one-line messages, and the MCP error puts the action in
  `action:`.
- The manifest that holds the pins is read once per call and cached on its mtime and size, so a fetch that rewrites it
  is seen on the next resolve.
- `primarysource itu info` counts, per series, the hand-registered and the policy-admitted in-force editions apart.

### Pins

An admitted edition has no digest in the source. The first `fetch` checks the size against what ITU's page listed
(refusing to pin bytes that disagree), then records the digest in `manifest.json`. From then on `resolve` returns the
edition carrying that digest, `corpus.has` verifies the file against it, and `fetch --refresh` refuses bytes that
differ; `fetch <edition> --repin` accepts the new bytes on purpose (digests written in code are never re-pinned, and a
failed repin leaves the old pin in place). A file already on disk with no pin is hashed and pinned by the next `fetch`.
A download streams into a `.part` capped at 256 MiB, must come from https www.itu.int (redirects included) and end in
`%%EOF`, and is renamed into place only when complete. An unreadable `manifest.json` is an error, never an empty pin
store: restore it, or delete it and refetch (which drops the pins). This is trust on first use, as nistlib and usblib do. It
detects tampering and silent re-publication after the first fetch; it does not detect either before it, and no
digests for the admitted editions are shipped. Shipping a generated digest file for T and X is possible later and would
close that gap for people who fetch after a re-publication.

### Commands

```
primarysource itu catalog sync H --details     # the series catalogue (resumable; ~1 request/second)
primarysource itu sync --series H T X          # fetch and index every admitted in-force edition
primarysource itu fetch T.125                  # one edition
primarysource itu info                         # counts per admitted series
```

A search whose whole query is an unregistered recommendation is an error, not a silent search of X.690.
`H.1` stays annex H clause 1.

## Clause splitting beyond ASN.1

The splitter was written against the ASN.1 family. Protocol recommendations differ: T.125 carries its ASN.1 modules
inside clause 8 and an annex, and X.224 is tables, figures and very short numbered paragraphs. Measured on the real
PDFs, the one defect was a floor of 20 characters on a numbered paragraph, which dropped real ones such as X.224
13.3.2 ("LI See 13.2.1.") and one-word sub-headings. The floor is now 6 (`text.PARAGRAPH_MIN`); the measurement, which
added 41 clauses in 7 of 32 PDFs and nothing elsewhere, is recorded beside the constant. Four hand-registered
documents gain clauses (X.530 +5, X.660 +1, X.680 +1, X.692 +1) and so does X.690 (2008-11) +2, so `index.SCHEMA` is
bumped and existing indexes are rebuilt on next use. Figures are not extracted by the PDF reader, so a clause that is
mostly a figure (X.224 13.3.1) reads as its lead-in sentence only.

## Syntax tables

Codec recommendations (H.264, and T.832 as the same table style) print a syntax structure as rows: the
statement, then a descriptor such as `u(8)` or a clause reference. `pypdf` often emits one line per row, but
`tidy` collapsed every newline, so the index stored the table as one line and nesting had to be guessed.
`pdftotext -layout` keeps indent and can pair a descriptor with the wrong row.

`primarysource.itu.syntax` rebuilds each table from glyph positions (`visitor_text`): fragments that share a
y are one row, the descriptor stays on that row, and indent follows the syntax column's x. `clauses` still
flattens for heading search, then `syntax.restore` puts the rows back.

A table that runs over a page break prints no header on the later pages, so an open brace at the foot of a page
carries the table, its column positions and its indent onto the next. `index.SCHEMA` is 12 so an older index is
rebuilt.
