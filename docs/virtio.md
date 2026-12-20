# `virtio`: the OASIS VIRTIO specification and its protocol documents

Recorded 2026-12-05, asked for by the owner: the Virtual I/O Device (VIRTIO) specification as a citable collection, so
that work on virtio drivers, devices and boot tooling cites `virtio-1.4§2.7` and not memory. It is fetched by the user
from `docs.oasis-open.org`, `www.qemu.org` and `virtio-fs.gitlab.io`, read from the HTML editions, and served with refs such as
`virtio:virtio-1.3§2.7`. Standard library only, so the `[virtio]` extra is empty: it names the collection.

## Use

```
primarysource virtio list                            # catalogue, what is imported, what `virtio` means
primarysource virtio fetch                           # every catalogued document (10 requests, 2 s apart)
# no fetch needed first: a read, search, outline or info of a document not imported yet downloads it
primarysource virtio fetch virtio-1.4 vhost-user     # ids, or the family `virtio` for every OASIS version
primarysource virtio fetch --approved --dry-run      # leave out the 1.3 draft; say what would be fetched
primarysource virtio fetch virtio-1.4 --file saved.html   # a page you saved yourself
primarysource virtio search "used buffer notification"
primarysource virtio read "virtio:virtio-1.4§2.7" --max-tokens 800
primarysource virtio info virtio-1.4                 # source address, retrieval time, sha256, terms
primarysource virtio reparse                         # convert the stored pages again, no request
primarysource mcp --collection virtio                # needs [mcp]; tools virtio_read/search/outline/cite/info
```

The home is `PRIMARYSOURCE_VIRTIO_HOME`, else `$PRIMARYSOURCE_HOME/virtio`, else the per-user data directory:
`html/<doc>.html` (each page as fetched, less the analytics script), `extracted/<doc>.json`, `install.json` (address, sha256, status, section
count per document) and `index.sqlite`. None of it is in this repository or an image.

## Fetching: automatic, no acceptance needed

`pip install "primarysource[virtio]"` adds no dependency (the extra is empty, as the collection is standard library
only). The first use of a document fetches it: `virtio_read("virtio:virtio§2.7")` downloads the newest approved
version, a search with no `doc` downloads the newest approved version and the QEMU and virtio-fs pages (not the
older versions or the 1.3 draft, which are fetched when named), and the index is rebuilt (`autofetch.py`). It uses the
same `Fetcher` as `virtio fetch`, so https, the three hosts, a 2 s pace and the network settings all hold:
`PRIMARYSOURCE_VIRTIO_NETWORK=offline` (or `PRIMARYSOURCE_NETWORK=offline`, or a read-only process) turns it off and
the "not imported, run `primarysource virtio fetch`" error comes back. A failed download is an error naming the
document and the command.

No variable asks the owner to accept terms, because the terms below do not require it (copying and local indexing are
permitted; the OASIS notice must travel with a redistributed copy and the text is never in the repository). A
collection whose publisher did require acceptance would use `primarysource.terms`
(`PRIMARYSOURCE_<NAME>_ACCEPT_TERMS`, as `can` and `gm` do); `docs/terms-gate.md` says how.

## Documents

| id | what | status | published | address |
|---|---|---|---|---|
| `virtio-1.0` | VIRTIO 1.0 | Committee Specification 04 | 3 March 2016 | `docs.oasis-open.org/virtio/virtio/v1.0/cs04/virtio-v1.0-cs04.html` |
| `virtio-1.1` | VIRTIO 1.1 | Committee Specification 01 | 11 April 2019 | `.../v1.1/cs01/virtio-v1.1-cs01.html` |
| `virtio-1.2` | VIRTIO 1.2 | Committee Specification 01 | 1 July 2022 | `.../v1.2/cs01/virtio-v1.2-cs01.html` |
| `virtio-1.3` | VIRTIO 1.3 | **Committee Specification Draft 01** | 6 October 2023 | `.../v1.3/csd01/virtio-v1.3-csd01.html` |
| `virtio-1.4` | VIRTIO 1.4 | Committee Specification 01 | 8 April 2026 | `.../v1.4/cs01/virtio-v1.4-cs01.html` |
| `vhost-user` | vhost-user protocol | snapshot of QEMU's docs (11.1.93, master) | 2026-12-05 | `www.qemu.org/docs/master/interop/vhost-user.html` |
| `vhost-user-gpu` | vhost-user-gpu protocol | snapshot of QEMU's docs | 2026-12-05 | `www.qemu.org/docs/master/interop/vhost-user-gpu.html` |
| `virtio-balloon-stats` | balloon memory statistics interface | snapshot of QEMU's docs (11.1.94) | 2026-12-13 | `www.qemu.org/docs/master/interop/virtio-balloon-stats.html` |
| `pci-ids` | virtio-pci and QEMU PCI ID allocation | snapshot of QEMU's docs (11.1.94) | 2026-12-13 | `www.qemu.org/docs/master/specs/pci-ids.html` |
| `virtio-fs-design` | virtio-fs design document | page snapshot, no version number | 2026-12-13 | `virtio-fs.gitlab.io/design.html` |

**Version 1.3 is a draft.** On 2026-12-05 `docs.oasis-open.org/virtio/virtio/v1.3/` held only `csd01/` and a copy of it
as `virtio-v1.3.html`; `v1.3/cs01/` was an empty directory. The collection says so in a `warning:` line on every
result from it and never takes it for "the newest": the bare family `virtio` means the highest *approved* version
imported (`virtio-1.4` today). A result that took that default says `defaulted: true`; `cite` prints the resolved id.

**The QEMU and virtio-fs pages are moving targets.** `docs/master` is whatever QEMU's tree says today, and the design
page has no version. Their cite lines carry the day the stored content was retrieved (reset when a re-fetch brings
different bytes) and the install record the sha256. virtio-fs itself is also a device of the OASIS specification
(`§5.11` in 1.2 to 1.4).

## Refs

`virtio:<doc>[§<section>][#<anchor>][¶n]`. Every tool takes the same spellings of a document, whatever the case.

- `<doc>` is an id from the table (`virtio-1.3`, `vhost-user`), `1.3` for `virtio-1.3`, or the family `virtio`.
- `§<section>` is the number the OASIS document prints (`2.7`, `5.2.3`, `B.1`; an appendix by its letter). A section
  reads together with the sections nested under it. **Numbers move between versions**: split virtqueues are `§2.4` in
  1.0 (the only kind there), `§2.6` in 1.1, `§2.7` in 1.2 to 1.4; the block device is `§5.2` throughout; the device
  initialisation sequence is `§3.1`. Cite a version, not "the spec".
- `#<anchor>` addresses a section without a number: every QEMU and virtio-fs section (`#message-specification`) and
  the OASIS `#table-of-contents`. A QEMU page prints no numbers; its heading anchors are what the page links to.
- `#<label>` names an OASIS section independently of its number, from the LaTeX label TeX4ht leaves in a comment on a
  cross-reference: `virtio:virtio-1.4#sec-basic-facilities-of-a-virtio-device-split-virtqueues` reads `§2.7`, and the
  same label reads `§2.6` in 1.1. Only a heading the document links to has one (50% to 64% of numbered headings), a
  version may lack one another has, and 1.0 has no split virtqueue label. `virtio_outline` prints them.
- `#x1-...` is the target of an in-text link in the OASIS text (`](#x1-350007)`): it reads the section it points to.
  These ids change between versions.
- `¶n` is the nth block of the span (the heading is ¶1). A block is a paragraph, a list item, a table or a code
  fence; structures and `#define`s are returned verbatim with their lines.

`doc` in search and info takes the same names; `virtio` is the newest approved version and `all` is everything.
A search with no `doc` covers that version and every document outside the OASIS specification.

Real refs measured on 2026-12-05 (`docs` is not a test): split virtqueues `virtio:virtio-1.4§2.7` (and
`virtio-1.2§2.7`, `virtio-1.1§2.6`, `virtio-1.0§2.4`); feature bits and negotiation `virtio:virtio-1.4§2.2`,
`virtio:virtio-1.4§3.1` (device initialisation, FEATURES_OK), `virtio:virtio-1.4§6.1` (reserved feature bits); the block
device `virtio:virtio-1.4§5.2`, its feature bits `§5.2.3`, config layout `§5.2.4`; file system device
`virtio:virtio-1.4§5.11`; packed virtqueues `§2.8`; PCI transport `§4.1`; vhost-user messages
`virtio:vhost-user#message-specification`.

## How a page is read

The OASIS pages are written by TeX4ht. `store.repair`, `store.decode` and `store.convert` deal with what the shared
HTML reader would get wrong: chapter headings carry an `<hr>` that hides them; listings (`lstlisting` and the included
`lstinputlisting`) are `<div>`s of non-breaking spaces with a `<br>` per line, turned into `<pre>`; footnotes are all
at the end of the page and are moved after the block that holds their marker (`[^n]`); superscripts are kept as `^`
(`2^32`, not `232`); the ruled lines of a table would be empty rows and are dropped; and a byte that is not UTF-8 is
read as Windows-1252, noted in the install record's `warnings`. Cloudflare adds an analytics `<script>` to some
responses; it is not part of the document, is removed before the page is hashed and stored, and so the recorded sha256
equals the digest of the page as `curl` receives it.

A page whose title is not the catalogued document, or an OASIS page with no numbered heading (a bot challenge, say),
is refused before anything is written. Search leaves out the table of contents and favours a shallower section between
like ones, so a chapter or section ranks above its many per-device subsections.

Counts on 2026-12-14 (UTC): 319, 454, 725, 773, 970 sections for 1.0 to 1.4; 43 vhost-user, 16 vhost-user-gpu, 1
balloon statistics, 3 PCI IDs, 11 virtio-fs design.

After an upgrade of this package, `primarysource virtio reparse` rebuilds the extractions from the stored pages.

## Terms, as read

- **OASIS** (every version): the notice at the end of the front matter says the document and translations "may be
  copied and furnished to others, and derivative works that comment on or otherwise explain it ... may be prepared,
  copied, published, and distributed, in whole or in part, without restriction of any kind, provided that the above
  copyright notice and this section are included"; the document itself may not be modified. 1.1 to 1.4 are under the
  **Non-Assertion Mode** of the OASIS IPR Policy (patent disclosures: the TC's IPR page); 1.0's front matter points to
  the TC's IPR page without naming a mode. **Nothing forbids a local, read-only copy and index**, which is all this
  collection makes. Redistribution would need the notice with every copy, so the text stays out of the repository and
  every wheel anyway (AGENTS.md: no document text in the tree).
- **QEMU** documentation: each page's footer says "QEMU and this manual are released under the GNU General Public
  License, version 2"; the source file's header says GPL version 2 or later. Local use is not restricted.
- **virtio-fs design page**: its footer licenses the website under Creative Commons Attribution-ShareAlike 4.0
  International. Local copying and indexing are permitted.
- Nothing was found that forbids indexing locally. Not legal advice.

## Not done

- A heading nothing links to has no label, and none is invented; a heading with two labels keeps one.
- `vhost-vdpa` (a stub with no protocol content on 2026-12-13) and QEMU's usage how-tos are not in the catalogue.
- Ranking: for "feature negotiation" `§2.2` comes fifth, after the reserved-feature-bit sections.
- The OASIS "diff from previous version" pages are not imported.
- No PDF; the HTML is the authoritative rendering OASIS names beside the `tex/` sources.
