# kerneldocs: the kernel documents about boot images, modules and early userspace

`kerneldocs` serves selected `Documentation/` files of the Linux kernel, read as reStructuredText, at two pinned
releases. It is the text `vmlinuxkit` and `kmodkit` checked their layouts against (x86 `boot.rst`, arm64 `booting.rst`,
RISC-V `boot-image-header.rst`, `efi-stub`, `module-signing`).

Install: `pip install "primarysource[kerneldocs,mcp]"`. Import: `primarysource kerneldocs import --commit v7.3` then
`--commit v6.12` (five requests each, about 3 MB, one per second). Serve: `primarysource mcp --collection kerneldocs`.
Tools: `kerneldocs_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

## 1. Source, pins and licence

| | |
|---|---|
| Repository | torvalds/linux, `Documentation/<tree>/` |
| Editions | tag `v7.3` (`c03c1a14507d`, 2026-10-18) and tag `v6.12` (`adc218676eef`, 2024-11-17) |
| Fetched from | gitiles subtree archives `kernel.googlesource.com/.../+archive/<commit>/Documentation/<tree>.tar.gz` (a GitHub tarball of the kernel is hundreds of MB; no mirror). A 503 from gitiles happened once during the build; wait and import that tree again |
| Trees | `arch`, `admin-guide`, `driver-api`, `core-api`, `staging`, each pinned by the manifest digest of its selected files (see `catalogue.py`) |
| Licence | **GPL-2.0-only** (`COPYING`, `Documentation/process/license-rules.rst`); a document's own `SPDX-License-Identifier` is recorded when it has one |
| Placement | **volume**: local corpus only, never shipped |

## 2. What is read

`arch/{x86,arm,arm64,riscv,loongarch,mips,powerpc,s390,sh,xtensa}`: files named `boot`, `booting`, `booting-dt`,
`bootwrapper`, `boot-image-header`, `zero-page`, `memory`, `mm`, `vm-layout`, `uefi` (20 documents at both releases;
`x86/x86_64/mm` included). `admin-guide`: `efi-stub`, `module-signing`, `bootconfig`, `initrd`. `driver-api`:
`early-userspace/buffer-format` and `early_userspace_support`. `core-api/symbol-namespaces`. `staging/lzo`, `staging/xz`.
Measured 2026-12-05: v7.3 29 documents, 140 sections, 826 blocks; v6.12 29 documents, 132 sections, 807 blocks; 0 reader
warnings; every digest matched its pin.

## 3. Refs

`kerneldocs:<tree>/<path>[@<tag-or-commit>]§<section>[¶n]`, for example `kerneldocs:arch/x86/boot@v6.12§THE REAL-MODE
KERNEL HEADER`. Ids are the path below `Documentation/` without `.rst`. Without `@`, the **most recently imported**
edition answers (the store's rule for every pkgdocs collection) and search reads only that one: import `v7.3` last if
it should be the default, and name `@v6.12` or `@v7.3` when a layout must match a kernel.

## 4. Not done

- `Documentation/kbuild/` is the `kconfig` collection (v7.3 only).
- Kernel source files (`header.S`, `kallsyms.c`, `export-internal.h`, ...) are not documents; `vmlinuxkit` and `kmodkit`
  keep reading them as pinned raw files.
- `arch/loongarch/booting` is served at both releases; whether it still disagrees with `asm/image.h` is for
  `vmlinuxkit` to settle by reading both.

## First use

With nothing imported, the first command or tool that reads data fetches the newest pinned edition (`v7.3`, five
requests) itself, unless the network setting is `offline` or the process is read-only; `v6.12` is fetched only by
`import --commit v6.12`. `status` never fetches. The fetch is `pkgdocs`'s own: https only, the named hosts, one
request a second, each manifest digest checked against the bytes read.
