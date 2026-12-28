# nicsrc: Linux kernel NIC and Hyper-V netvsc/RNDIS source and docs

`nicsrc` serves six C files of the Linux kernel's network drivers and two driver guides, fetched by you from their own
hosts, cut into citable sections and indexed in your own home. It exists so that a reader of a paravirtual NIC can cite
`vmxnet3-defs§Vmxnet3_RxDesc` or `netvsc§netvsc_send` instead of a line number in a file that moves.

Fetch: `primarysource nicsrc fetch` (8 requests, 3 seconds apart, about 270 KB). Serve: `primarysource mcp --collection
nicsrc`. Tools: `nicsrc_search`, `_read`, `_outline`, `_info`, `_cite`. Other commands: `list` (every file with
its address and licence), `index`, `verify`.

## 1. What is fetched

All six C files come from `raw.githubusercontent.com` at one commit of torvalds/linux, **the commit of tag v7.3 that
the `kconfig` collection already pins** (`c03c1a14507dfaf8b856c2608f9ac216021fc222`), so a ref into `nicsrc` and one
into `kconfig` name the same tree. No commit is resolved at fetch time: a branch head would make the sha256 pins
meaningless. The commit is part of each URL and of each file's `version` in `install.json`.

| doc_id | File | Bytes fetched | sha256 (first 12) |
|---|---|---|---|
| `vmxnet3-defs` | `drivers/net/vmxnet3/vmxnet3_defs.h` | 27,842 | b42cdb88a7df |
| `vmxnet3-int` | `drivers/net/vmxnet3/vmxnet3_int.h` | 16,474 | c6e0c68d1191 |
| `hyperv-net` | `drivers/net/hyperv/hyperv_net.h` | 45,505 | 276131a31af7 |
| `rndis-filter` | `drivers/net/hyperv/rndis_filter.c` | 46,836 | 3c6b30799a84 |
| `netvsc` | `drivers/net/hyperv/netvsc.c` | 54,884 | adee4bbf45cd |
| `rndis` | `include/linux/rndis.h` | 17,269 | 84f50c1afb02 |
| `e1000` | docs.kernel.org `.../ethernet/intel/e1000.html` | 35,056 | c2fe9c3cd84d |
| `e1000e` | docs.kernel.org `.../ethernet/intel/e1000e.html` | 31,549 | 83633b2eec4c |

Two sizes differ from what the owner measured earlier (`rndis_filter.c` 46,830, `netvsc.c` 54,619): the pinned commit
is not the one measured. The sizes above are the bytes fetched and the digests are pinned in `sources.toml`. The two
documentation pages are rendered from the kernel's *current* documentation tree, not from v7.3, so they carry no digest
in `sources.toml`; `pins.json` records the first rendering and a later one is refused until `--repin`.

## 2. Refs and sections

`nicsrc:<doc_id>§<name>[¶n]`, or `<doc_id>:<first>-<last>` for a line range. In a C file a section is one top-level
**function, struct, union, enum, typedef, variable or `#define`**, named by its identifier (`netvsc§netvsc_send`,
`rndis§RNDIS_MSG_INIT`, `vmxnet3-defs§Vmxnet3_RxDesc`). The comment directly above a declaration belongs to it. Lines
before the first declaration are `preamble`. A name declared twice (both arms of an `#ifdef`) gets `-2`, `-3` in file order; a prototype (`prototype name`) or `struct x;` (`forward struct x`) never takes the bare id from a definition of the same name, so `hyperv-net§netvsc_device` is the struct and `netvsc_device-2` its forward declaration. A name
that starts with an underscore is written with a `u` in front (`u__free_netvsc_device`); an anonymous enum is named by
its first enumerator, and each later enumerator has its own section. `outline('<doc_id>')` lists the names with their line ranges. The e1000 pages are cut at their
headings like any HTML page.

The splitter (`primarysource/readers/csource.py`) is a line scanner, not a C parser: nothing is preprocessed, a
declaration is recognised by starting in column 0, and a declaration written in an unusual style can be named
imperfectly. An anonymous enum (and a `typedef enum {...}`) gives every enumerator a section of its own, `enumerator <NAME>`, so `vmxnet3-defs§VMXNET3_REG_CMD` resolves; the enum's own section is named by its first enumerator (or the typedef name) and holds the opening and that enumerator, and a tagged enum stays one section. Enumerators that share a line stay together. `#include` lines after the first declaration are the section `includes` (`includes-2`, ...), and the closing `#endif` lines at the end of the file are the section `trailer`, so an include guard does not stay in the last declaration. A comment at the end of a code line belongs to that line, not to the declaration below. Check the heading of a section before relying on its name.

## 3. Licence

Not behind the terms gate: the kernel is GPL-2.0-only (`COPYING` at the commit root; the kernel's
`Documentation/process/license-rules.rst`). `list` shows each file's licence line, and `install.json` records the file's
own SPDX tag read at fetch: `GPL-2.0-only` for the Hyper-V files, `GPL-2.0` (the older spelling) for `rndis.h`, and none
for the two vmxnet3 headers, whose own notice says GPL version 2 only. The text is kept in your home, never in this
repository; if you redistribute it, the GPL applies.

## 4. How it is fetched, and why git.kernel.org is excluded

- The importer sends its own `primarysource-importer` User-Agent and no browser identity; it reads each host's robots.txt first (a 401, 403 or 5xx answer closes the host, 404 means no rules).
- Before the first request to a host it reads that host's `robots.txt` (through the same pacing), and refuses any path
  the rules disallow without requesting it. A host with no `robots.txt` is open; one that cannot be reached is not
  fetched from (RFC 9309). A `Crawl-delay` longer than the 3 second interval is honoured, up to 60 seconds; a host
  that asks for more is refused. The rules are read for the
  groups named `primarysource-importer` and `*`.
- A 429 or 503 is retried after 30, 60 and 120 seconds; any other refusal stops that file.
- **git.kernel.org is never used**: its `robots.txt` disallows all automated clients, so neither a cgit blob URL nor a
  snapshot from it is requested. The mirror on GitHub carries the same commit.

## 5. Not included

- Any other driver or file: `vmxnet3_drv.c` and the rest of the Hyper-V driver (`netvsc_drv.c`, `netvsc_bpf.c`, ...), `drivers/hv/` (VMBus) and the `e1000` sources themselves are not fetched.
- Older kernel versions: the commit is one pin; another commit means another `sources.toml`.
- The Intel e1000 and e1000e driver *code* (the pages are the user guides).
- Cross references: a name mentioned in one file is not a link to its definition in another.
