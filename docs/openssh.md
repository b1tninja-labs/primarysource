# openssh: the OpenSSH protocol documents and man pages

`openssh` serves the OpenSSH project's own protocol documents that `sshkit`, `sigwire`, `keyproof` and `cryptokit`
cite and no other collection serves: `PROTOCOL` (the extensions to the transport, connection, authentication and
SFTP protocols), `PROTOCOL.agent`, `PROTOCOL.certkeys`, `PROTOCOL.chacha20poly1305`, `PROTOCOL.key`, `PROTOCOL.krl`,
`PROTOCOL.mux`, `PROTOCOL.sshsig` and `PROTOCOL.u2f`, plus the two man pages the notes cite, `sshd.8` (the
`authorized_keys` and `known_hosts` formats) and `ssh_config.5` (host patterns). It is built on `pkgdocs` the way
`supplychain` is (`docs/supplychain.md`): pinned git trees, each file checked by size and git blob sha1.

Install: `pip install "primarysource[openssh,mcp]"` (the extra adds nothing). Home: `$PRIMARYSOURCE_OPENSSH_HOME`, else
`$PRIMARYSOURCE_HOME/openssh`. Import: `primarysource openssh import` (12 requests, one per second, to
`raw.githubusercontent.com` only; **it refuses unless the owner has set `PRIMARYSOURCE_OPENSSH_ACCEPT_TERMS`**, section
3). Serve: `primarysource mcp --collection openssh`. Tools: `openssh_read`, `_outline`, `_search`, `_cite`, `_docs`,
`_status`.

**State: built, not imported.** The pins were read from the GitHub API on 2026-12-19; no file has been downloaded
into the repository or the home folder and no test touches the network. The tests use invented text.

## 1. Pins

The repository is `openssh/openssh-portable`, the OpenSSH project's GitHub mirror of its portable tree (upstream is the
OpenBSD source; the project's own repository is on `anongit.mindrot.org`, which this collection does not fetch from).
Both pins are release tags (annotated; the commit is the tag's target). `sshkit/docs/extras.md` pinned the master head
`4b7c22698f82...` (2026-12-12), and that tree has neither `PROTOCOL.certkeys` nor `PROTOCOL.chacha20poly1305`, which
are the two files the notes name; a release tag was preferred, and the two files are taken from the last release that
has them.

| Tree | Tag | Commit | Date | Files | Bytes |
|---|---|---|---|---|---|
| `openssh` | `V_10_6_P2` (the newest tag on 2026-12-19) | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1` | 2026-11-04 | 10 | 187,913 |
| `openssh-10.0` | `V_10_0_P2` (the last tag with the two files; `V_10_1_P1` lacks them) | `2593769fb291fe6c542173927698c69e9f9a08b9` | 2025-04-09 | 2 | 17,983 |

| Tree | Path | Bytes | Git blob sha1 |
|---|---|---|---|
| `openssh` | `LICENCE` | 21,140 | `aeb3017e76c6ca6a53337dfb4af2f434e1628568` |
| `openssh` | `PROTOCOL` | 25,246 | `06081f82a9c99e0b3e419cb5af1d4ee695ee9bd0` |
| `openssh` | `PROTOCOL.agent` | 4,061 | `6dc75c05e47b135a2857e2dfc637f730e6789c1c` |
| `openssh` | `PROTOCOL.key` | 1,618 | `feda2529b9008fb60afdcad2b8e6525d94963649` |
| `openssh` | `PROTOCOL.krl` | 7,037 | `1b59c76be17eb3400ac8e567f147d9024c15886b` |
| `openssh` | `PROTOCOL.mux` | 8,997 | `fef2e13d436f9d3323cd560ec75d2e9b2dda0872` |
| `openssh` | `PROTOCOL.sshsig` | 3,425 | `78457ddfc653519c056e36c79525712dafba4e6e` |
| `openssh` | `PROTOCOL.u2f` | 11,080 | `f8ca56b11c8cfc76adcedf813205e7d00171f913` |
| `openssh` | `ssh_config.5` | 72,339 | `e65bc12529f1593de55d33a2818d41ca70714e8d` |
| `openssh` | `sshd.8` | 32,970 | `92842e3455539fca4a81ed9de0adfc1eb97f0442` |
| `openssh-10.0` | `PROTOCOL.certkeys` | 13,352 | `0a212c635c5dc3d9e427cd3ccb9259c7b3433ea9` |
| `openssh-10.0` | `PROTOCOL.chacha20poly1305` | 4,631 | `0bfff28d70ef4ed06b6a70923f4564c4612ecc63` |

The sizes and blob shas are from the git-tree API, and each was recomputed (`git hash-object`) over the bytes of the
blob read through the blobs API into a scratch folder outside the repository (all twelve matched). `LICENCE` is the same
blob at both tags. Not pinned, not cited by any note: `ssh.1`, `ssh-keygen.1`, `ssh-agent.1`, `sshd_config.5` and the
other man pages; a later change adds a row to `catalogue.py` and the pin.

The pins sit in `primarysource/openssh/catalogue.py` (twelve rows; `supplychain` keeps a generated `data.py` for 428).
`PROTOCOL.u2f` changed after 10.6 (11,080 bytes at the tag, 11,973 on master) and `PROTOCOL.sshsig` too (3,425 and
3,430): a pin of master would read differently.

## 2. Reading

- `PROTOCOL*` files are plain text. A heading is a column-0 line after a blank line that starts with a printed number
  (`1.9 transport: strict key exchange extension`) or is followed by a line of `-`, `=` or `~` of three or more with no
  two-space gap in the title (a table header over a rule is not a heading). Numbered headings keep the **printed
  number** as the section id, so `openssh:PROTOCOL§1.9` is the section the file numbers 1.9; underlined files
  (`PROTOCOL.certkeys`, `.u2f`, `.chacha20poly1305`) number their headings in order, `openssh:PROTOCOL.certkeys§3` is
  the third. Text before the first heading is section `0`. A block is a paragraph, verbatim with its common indent
  removed, so an encoding table keeps its layout; `¶n` is the nth block.
- Man pages are read as their mdoc source, unrendered. A section is a `.Sh` heading, addressed by ordinal or by title
  (`openssh:sshd.8§AUTHORIZED_KEYS FILE FORMAT`). Section `0`, `Header`, is everything before the first `.Sh`:
  the copyright and licence comment, `.Dd`, `.Dt`, `.Os`; it is kept so the notice travels with the text. A block is a
  run of lines up to a blank line, a `.Pp` or the next `.It` or `.Ss` line.
- `LICENCE` is read as plain text with no numbered heading, one section.

## 3. Licence evidence and the gate

Read at the pinned commits (the top-level `LICENCE`, and the file headers by searching each file for `copyright`,
`licen[sc]e` and `redistribut`):

- **The nine `PROTOCOL*` files carry no copyright or licence notice**: none of the three words occurs in any of them
  (this agrees with `sshkit/docs/extras.md`).
- `LICENCE` opens by saying "all components are under a BSD licence, or a licence more free", and that OpenSSH has
  "no GPL code". It is a list of the licences of the software's *components*; it does not mention the protocol
  descriptions, and its first licence is Tatu Ylonen's 1995 grant for "the code I have written".
- `sshd.8` and `ssh_config.5` carry a header comment with the 2-clause BSD terms (Ylonen, Friedl, Campbell, de Raadt):
  redistribution is permitted with the notice retained. Section `0` of each keeps that comment.

What that leaves: the man pages are clearly redistributable with their notice; the `PROTOCOL*` files are in the same
repository, written by the same authors and presumably under the same terms, but **nothing in the tree says so**, and
this is not legal advice. So the evidence does not clearly permit a local copy of the `PROTOCOL*` files. The collection
is therefore a **volume** (`Licence.redistribute = "volume"`: never baked into an image) and **every tree is gated**
(`Spec.gated_trees`, `primarysource/terms.py`, `docs/terms-gate.md` section 7): `primarysource openssh import` refuses
before any request unless `PRIMARYSOURCE_OPENSSH_ACCEPT_TERMS` is `1`, `true` or `yes`. The variable is the owner's
assertion that they have read the terms and accept them; no agent sets it for a real home (the tests set it with
`monkeypatch`, on invented files only). The gate is on the fetch, as `sysvabi`'s is, and does not gate reads of an
already imported copy. The man pages share the gate because the variable is per collection. If the project states a
licence for the `PROTOCOL` files, a later change can lift the gate, move the placement to `layer` and give the trees a
real SPDX id; until then the licence id is `LicenseRef-OpenSSH-unstated`. Every citation names the repository, tag
and commit.

## 4. The download list a human must approve

Nothing has been downloaded. `primarysource openssh import` makes these requests, one per second, with the variable
set, each verified against the pin above (size and git blob sha1; any mismatch installs nothing). The host is
`raw.githubusercontent.com`; `github.com` is refused. Base: `https://raw.githubusercontent.com/openssh/openssh-portable/`.

| # | URL (after the base) | Bytes |
|---|---|---|
| 1 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/LICENCE` | 21,140 |
| 2 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/PROTOCOL` | 25,246 |
| 3 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/PROTOCOL.agent` | 4,061 |
| 4 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/PROTOCOL.key` | 1,618 |
| 5 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/PROTOCOL.krl` | 7,037 |
| 6 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/PROTOCOL.mux` | 8,997 |
| 7 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/PROTOCOL.sshsig` | 3,425 |
| 8 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/PROTOCOL.u2f` | 11,080 |
| 9 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/ssh_config.5` | 72,339 |
| 10 | `d449e662b6b8b8cb20e852d8084c269af1c5e8f1/sshd.8` | 32,970 |
| 11 | `2593769fb291fe6c542173927698c69e9f9a08b9/PROTOCOL.certkeys` | 13,352 |
| 12 | `2593769fb291fe6c542173927698c69e9f9a08b9/PROTOCOL.chacha20poly1305` | 4,631 |

Total 205,896 bytes, about 12 seconds of requests.

## 5. Not here

`sshd_config.5`, `ssh.1`, `ssh-keygen.1`, `ssh-agent.1` (nothing cites them yet); `bcrypt_pbkdf.c` and the other
source files (code, not documents; `sshkit/docs/extras.md` section 3); `draft-ietf-sshm-cert` and the other IETF
documents (the `draft` and `rfc` collections). Whether `PROTOCOL.u2f` and `PROTOCOL.sshsig` at master, which differ from
the tag, should replace the tag pins is a decision for when a note cites a change.
