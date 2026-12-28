# linuxsrc: Linux kernel source files, cited by repository, refspec and path

`linuxsrc` serves **source files** of the Linux kernel (the drivers and headers a Hyper-V guest, a framebuffer, an
input stack or PC firmware tables are written against), cut into sections you can cite. `linuxdoc` serves the kernel's `Documentation/`;
this is the code.

## Ref grammar

```
linuxsrc:[<repo>//]<path>[@<refspec>][§<section>][¶<n>]
linuxsrc:[<repo>//]<path>[@<refspec>]:<first>-<last>
```

| part | meaning | default |
|---|---|---|
| `<repo>//` | an alias (`torvalds`, `stable`, `next`, `hyperv`) or a repository path under `/pub/scm/` on git.kernel.org (git protocol) that ends in `.git` (`linux/kernel/git/torvalds/linux.git`) | `torvalds` |
| `@<refspec>` | a tag (`v6.6`), a branch (`linux-6.6.y`, `master`) or a full 40-digit commit | the pinned tag `v6.6` |
| `<path>` | the file's path in the repository | required |
| `§<section>` | a function (`synthvid_send_situ`), `struct x`, `enum x`, `union x`, `typedef x`, a `#define` name (`KEY_ESC`), a define block (`block_KEY_ESC`) or `head` | the whole file |
| `¶<n>` | the nth line of the section | |
| `:<first>-<last>` | file lines, inclusive | |

Examples: `linuxsrc:drivers/video/fbdev/hyperv_fb.c@v6.6§synthvid_send_situ`,
`linuxsrc:stable//drivers/hid/hid-hyperv.c@linux-6.6.y§mousevsc_on_receive¶3`,
`linuxsrc:drivers/input/serio/i8042.c@<commit>:100-140`. `struct` may be left out when the name is unambiguous
(`§screen_info`). A repeated name is `name.2`. The comment directly above an item belongs to it.

An abbreviated commit is refused (only a full id says which commit was cited), except to read an edition already
imported.

## What a citation pins

A tag or branch is resolved to a **commit** when a file is fetched, and the commit is recorded. Every result carries it:

- `status:` gives `repo ...; refspec v6.6 (tag) -> commit <40 hex>` and, for a branch, when it was resolved and that
  the branch moves; it also gives the file's licence;
- `cite:` and `linuxsrc_cite` give the ref with the commit in it (`linuxsrc:<path>@<commit>§<section>`), the lines, the
  file's sha256 and the repository URL;
- `next:` and search hits name the commit, so they read the same bytes later;
- `defaulted:` appears when the repo or the refspec was left out.

`@master` reads whichever commit `master` was when it was last fetched; fetch again to move it, and cite the commit.

## What is fetched

- **Sixty-two paths are pre-pinned** in `primarysource/linuxsrc/data/sources.toml`, at the commit of `v6.6`
  (`ffc253263a13...`, the commit `linuxdoc` pins): `include/uapi/linux/{screen_info,virtio_gpu,virtio_input,input-event-codes}.h`,
  `include/drm/drm_edid.h`, `drivers/gpu/drm/drm_edid.c`, `drivers/video/fbdev/{efifb,simplefb,hyperv_fb}.c`,
  `drivers/gpu/drm/hyperv/hyperv_drm_proto.c`, `drivers/hid/hid-hyperv.c`, `drivers/input/serio/{hyperv-keyboard,i8042}.c`,
  `drivers/input/keyboard/atkbd.c`; and, for the boot display path, virtio and VMBus,
  `arch/x86/include/uapi/asm/bootparam.h`, `drivers/firmware/{sysfb,sysfb_simplefb}.c`, `include/linux/{sysfb,hyperv}.h`,
  `drivers/video/fbdev/vesafb.c`, `drivers/virtio/virtio_input.c` and, in `drivers/gpu/drm/virtio/`, `Kconfig`, `Makefile`,
  `virtgpu_{debugfs,display,drv,fence,gem,ioctl,kms,object,plane,prime,submit,trace_points,vq,vram}.c` and
  `virtgpu_{drv,trace}.h`. `Kconfig` and `Makefile` are not C: each is one `head` section, read whole or by line range.
  For the PC platform: `include/uapi/linux/pci_regs.h`,
  `arch/x86/include/asm/{pci_x86,mpspec_def,desc_defs,segment,bios_ebda}.h`, `arch/x86/pci/{irq,direct,mmconfig-shared}.c`,
  `arch/x86/kernel/{mpparse,ebda}.c`, `arch/x86/boot/pm.c`, `arch/x86/include/asm/e820/types.h`, `include/acpi/{actbl,actbl2}.h`, `include/linux/dmi.h`,
  `drivers/firmware/dmi_scan.c`; and for the VMBus transport, in `drivers/hv/`,
  `{channel,channel_mgmt,connection,ring_buffer,vmbus_drv}.c` and `hyperv_vmbus.h`. `actbl.h` includes `actbl1.h` and `actbl3.h`, which are not in the catalogue.
- A ref naming one of them **at a tag** imports it on first use (a tag does not move), as `linuxdoc` does for a tag,
  when the network setting allows.
- Every other path, and any branch or commit, is fetched **only** by a person running
  `primarysource linuxsrc fetch <path>[@<refspec>]`. Nothing is crawled; `search`, `files` and `outline` of a file that
  is not imported never request anything.
- Files are read with the `git` program over the git protocol, never as web pages: `git fetch --depth 1
  --filter=blob:none <url> <commit>` takes the one commit and its trees (no blobs) into a bare object store under
  `<home>/git/<repo>`, and the blob of each named path is then read from the same remote (`git cat-file blob`, one
  request each), sequential, two seconds apart, with `http.userAgent=primarysource/<version>`. The default repository is
  the GitHub mirror `https://github.com/torvalds/linux.git`; `stable`, `next`, `hyperv` and a `<...>.git` path are read
  from `git.kernel.org` over the same git protocol, and only when a person names them. No `robots.txt` applies, since no
  page is requested. This is the `git` program as the `qemuspecs` collection runs it (`gitrefs.py`, `pkgdocs/gitfetch.py`);
  `aiogit` has partial-clone support but is not used.
- A tag or branch is looked up with `git ls-remote` (`gitrefs.resolve`); a full commit needs no lookup, and an
  abbreviated one is refused. The default tag's commit is in the manifest and needs none.
- A path whose blob is already in the object store is read again with no request; a commit's trees are kept, so the
  blob id of any path at a fetched commit is known locally, but its bytes need one request unless already fetched.
- `PRIMARYSOURCE_LINUXSRC_NETWORK=offline` (or `PRIMARYSOURCE_READONLY=1`) refuses before a request is made.

### Pins

Each catalogue path is pinned by the commit (`ffc253263a13...`), its **git blob id** and the **sha256** of its bytes,
all in `sources.toml`. The blob id is checked as the blob is read (it is the hash of the bytes git sent) and the sha256
before anything is parsed or written; a mismatch refuses and writes nothing. A catalogue path with empty values records
them on first fetch in `pins.json` in the owner's home, and `primarysource linuxsrc list --toml` prints them as lines to
copy into `sources.toml`. Other paths are cited by the blob id, file digest and commit in the edition.

## Commands

```
primarysource linuxsrc fetch [PATH[@REFSPEC] ...] [--force]   no PATH: the 62 at v6.6
primarysource linuxsrc index                       cut the imported files into sections again, rebuild the index (no network)
primarysource linuxsrc list [PREFIX] [--toml]      the catalogue, what is imported, or the digests to pin
primarysource linuxsrc versions                    imported editions: repo, refspecs -> commit, files, how it was read
primarysource linuxsrc status                      pin, catalogue, network setting, what is imported, licence
primarysource linuxsrc read REF | outline PATH | search WORDS | cite REF
```

MCP tools (`primarysource mcp --collection linuxsrc`): `linuxsrc_read`, `_outline`, `_search`, `_cite`, `_files`,
`_versions`, `_status`.

## Sections

A C file is cut by a brace counter over the text with comments and string literals blanked; it runs no preprocessor.
Functions, declarations, `struct`/`union`/`enum`/`typedef`, initialised tables and `#define`s (a multi-line macro is
one section) are named; two or more consecutive `#define` lines are also a block; the lines above the first item are
`head`. A function type (`typedef int name(args)`) and a pointer to a function (`(*name)(args)`) are named. At `#else` the brace depth returns to the `#if`, so both arms of a conditional do not count. A file the scan
cannot balance is still cut and carries a `warning:`.

Kernel annotation macros are not names: `int edid_fixup __read_mostly = 6;` is `§edid_fixup`, and `__releases(x)`
after a parameter list leaves the function's name. The scanner drops a listed set (`_ANNOTATIONS` in `csections.py`);
one that is not listed can still be taken for the name. A `;` inside an open
parenthesis (the body of a tracepoint macro) ends nothing.
A bare macro call (`ATTRIBUTE_GROUPS(x);`,
`module_init(x);`, `EXPORT_SYMBOL(x);`) is not a section; read it by line range.

**A repeated name.** The bare name belongs to the definition (a function body, a variable with an initialiser, a macro
call that defines one), so `§name` reads the code. Prototypes and tentative variables are `name.2`, `name.3`, numbered
after every definition, each group in file order. Two definitions, as in the arms of `#if`/`#else`, keep their file
order: the first is `name`.

**Ids can change with the scanner, not with the file.** The ids above are stored when a file is imported. After an
upgrade, `primarysource linuxsrc index` cuts the stored text again, with no request. Line-range refs
(`:100-140`) do not depend on the scanner; a section ref does, so cite by line range where the exact span must hold.
Editions imported before this change call a definition that followed a prototype `name.2`; after `index` it is `name`
and the prototype is `name.2`.

## Licence

The kernel is GPL-2.0-only (`COPYING`; `Documentation/process/license-rules.rst`), and each file carries its own SPDX
tag, recorded as read from the head (`GPL-2.0-only` or `GPL-2.0`, `GPL-2.0 WITH Linux-syscall-note` for uapi headers,
`BSD-3-Clause OR GPL-2.0` for the ACPICA headers, others possible). A file with no tag is read for licence wording (the MIT and BSD notices, the
GPL sentence) and recorded as `<id> (header wording, no SPDX tag)`; one whose head has neither says so rather than
guessing. An edition imported before this keeps what it recorded until `fetch --force` reads the file again.
Placement is **volume**: the files are fetched into the owner's home and are not baked into an image. No kernel text is in this repository; the tests use invented C.

## Where things are

`$PRIMARYSOURCE_LINUXSRC_HOME` (else `$PRIMARYSOURCE_HOME/linuxsrc`, else the per-user directory):
`repos/<repo>/refs.json` (refspec -> commit), `repos/<repo>/<commit>/edition.json`, `files/`, `index.sqlite`, and
`pins.json`.
