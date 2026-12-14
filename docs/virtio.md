# `virtio`: the OASIS VIRTIO specification and the QEMU vhost-user documents

Recorded 2026-12-05, asked for by the owner: the Virtual I/O Device (VIRTIO) specification as a citable collection, so
that work on virtio drivers, devices and boot tooling cites `virtio-1.4§2.7` and not memory. It is fetched by the user
from `docs.oasis-open.org` and `www.qemu.org`, read from the HTML editions, and served with refs such as
`virtio:virtio-1.3§2.7`. Standard library only, so the `[virtio]` extra is empty: it names the collection.

## Use

```
primarysource virtio list                            # catalogue, what is imported, what `virtio` means
primarysource virtio fetch                           # every catalogued document (7 requests, 2 s apart)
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
`html/<doc>.html` (each page as fetched), `extracted/<doc>.json`, `install.json` (address, sha256, status, section
count per document) and `index.sqlite`. None of it is in this repository or an image.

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

**Version 1.3 is a draft.** On 2026-12-05 `docs.oasis-open.org/virtio/virtio/v1.3/` held only `csd01/` and a copy of it
as `virtio-v1.3.html`; `v1.3/cs01/` was an empty directory. The collection says so in a `warning:` line on every
result from it and never takes it for "the newest": the bare family `virtio` means the highest *approved* version
imported (`virtio-1.4` today). A result that took that default says `defaulted: true`; `cite` prints the resolved id.

**The QEMU pages are a moving target.** `docs/master` is whatever QEMU's tree says today. The cite line carries the
retrieval date and the install record the sha256. They are the protocol documents the virtio-fs and other
vhost-user back-ends are written against; virtio-fs itself is a device of the OASIS specification (`§5.11` in 1.2 to
1.4). The virtio-fs project's own pages were not fetched, and not checked for a stable published edition.

## Refs

`virtio:<doc>[§<section>][#<anchor>][¶n]`.

- `<doc>` is an id from the table (`virtio-1.3`, `vhost-user`), `1.3` for `virtio-1.3`, or the family `virtio`.
- `§<section>` is the number the OASIS document prints (`2.7`, `5.2.3`, `B.1`; an appendix by its letter). A section
  reads together with the sections nested under it. **Numbers move between versions**: split virtqueues are `§2.4` in
  1.0 (the only kind there), `§2.6` in 1.1, `§2.7` in 1.2 to 1.4; the block device is `§5.2` throughout; the device
  initialisation sequence is `§3.1`. Cite a version, not "the spec".
- `#<anchor>` addresses a heading with no number: every QEMU section (`#message-specification`) and the OASIS
  `#table-of-contents`. A QEMU page prints no numbers; its heading anchors are what the page links to.
- `¶n` is the nth block of the span (the heading is ¶1). A block is a paragraph, a list item, a table or a code
  fence; structures and `#define`s are returned verbatim with their lines.

Real refs measured on 2026-12-05 (`docs` is not a test): split virtqueues `virtio:virtio-1.4§2.7` (and
`virtio-1.2§2.7`, `virtio-1.1§2.6`, `virtio-1.0§2.4`); feature bits and negotiation `virtio:virtio-1.4§2.2`,
`virtio:virtio-1.4§3.1` (device initialisation, FEATURES_OK), `virtio:virtio-1.4§6.1` (reserved feature bits); the block
device `virtio:virtio-1.4§5.2`, its feature bits `§5.2.3`, config layout `§5.2.4`; file system device
`virtio:virtio-1.4§5.11`; packed virtqueues `§2.8`; PCI transport `§4.1`; vhost-user messages
`virtio:vhost-user#message-specification`.

## How a page is read

The OASIS pages are written by TeX4ht. Three things defeat the shared HTML reader and are repaired first
(`store.repair`, `store.decode`): chapter headings carry an `<hr>` that hides them; listings are `<div class="lstlisting">`
of non-breaking spaces with a `<br>` per line (turned into `<pre>`, so layout survives); and a few bytes are not
UTF-8 (read as Windows-1252, noted in the install record's `warnings`). Cloudflare adds an analytics `<script>` to
some responses; it is not part of the document, is removed before the page is hashed and stored, and so the
recorded sha256 equals the digest of the page served to `curl` (`sha256sum` agrees). Tables become pipe tables; the
reader leaves empty rows in some (`§2.7` has two), which is cosmetic.

Superscripts are written `^` and subscripts `_`. TeX4ht collects every footnote at the end of the page; each is
moved back to the end of the section whose mark refers to it. On the OASIS pages, a link to another place in the
same page is read as its text alone. A `virtio reparse` applies all this to pages already fetched.

Counts on 2026-12-05: 319, 454, 725, 773, 970 sections for 1.0 to 1.4; 43 for vhost-user, 16 for vhost-user-gpu.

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
- Nothing was found that forbids indexing locally. Not legal advice.

## Not done

- The LaTeX labels TeX4ht leaves in HTML comments (`sec:...`) would give refs that survive renumbering; the shared
  reader drops comments, so only the printed number and the QEMU anchors address a section.
- Other QEMU interop pages (vhost-user-fs, vhost-vdpa, virtio-balloon stats) and the virtio-fs project's pages are
  not in the catalogue; a new `Entry` in `catalogue.py` adds one.
- The OASIS "diff from previous version" pages are not imported.
- No PDF; the HTML is the authoritative rendering OASIS names beside the `tex/` sources.
