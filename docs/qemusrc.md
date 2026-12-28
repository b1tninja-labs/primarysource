# qemusrc: QEMU source files, cited by repository, refspec and path

`qemusrc` serves **source files** of QEMU (the display and input devices and `fw_cfg`, which a guest firmware or
driver is written against), cut into sections you can cite. `qemuspecs` serves QEMU's `docs/specs/`; this is the code. It is `linuxsrc`
(`docs/linuxsrc.md`) pointed at another repository, and it **runs linuxsrc's code**: `primarysource.qemusrc.library.Library`
subclasses `primarysource.linuxsrc.library.Library` and sets a name, a catalogue, a user agent and a licence reading;
the C section scanner (`linuxsrc/csections.py`, with every fix it has), the git object store, the editions and the index
are imported. Read `docs/linuxsrc.md` for how sections, repeated names, pins and the home folder work; this page says
only what differs.

## Ref grammar

```
qemusrc:[<repo>//]<path>[@<refspec>][§<section>][¶<n>]
qemusrc:[<repo>//]<path>[@<refspec>]:<first>-<last>
```

The only repository is `qemu` (`https://github.com/qemu/qemu.git`, the project's official mirror, also the default), so
`<repo>//` is normally left out; a `git.kernel.org` path is refused. `<refspec>` is a tag (`v11.2.0`, the default), a
branch or a full 40-digit commit, resolved to a commit when fetched and printed in every result. Examples:
`qemusrc:hw/display/ramfb.c@v11.2.0§ramfb_fw_cfg_write`, `qemusrc:hw/input/ps2.c@<commit>:100-140`.

## What is fetched

- **40 paths are pre-pinned** in `primarysource/qemusrc/data/sources.toml` at the commit of `v11.2.0`
  (`88504569ca0b866453260fbc01f7990bbbf40b47`, the peeled tag, read with `git ls-remote`), about 428 KB:
  - `hw/display/`: `ramfb.c`, `ramfb-standalone.c`, `edid-generate.c`, `edid-region.c`, `i2c-ddc.c`, `bochs-display.c`,
    `virtio-gpu.c`, `virtio-gpu-base.c`, `virtio-vga.c` (+ `virtio-vga.h`), `vhost-user-gpu.c`;
  - `include/hw/display/`: `bochs-vbe.h`, `edid.h`, `i2c-ddc.h`, `ramfb.h`, `vga.h` (the whole directory); the header named
    as `hw/display/edid.h` is at `include/hw/display/edid.h` at this tag;
  - `include/hw/virtio/`: `virtio-gpu.h`, `virtio-gpu-bswap.h`, `virtio-gpu-pci.h`, `virtio-gpu-pixman.h`,
    `virtio-input.h`; `include/standard-headers/linux/`: `virtio_gpu.h`, `virtio_input.h`, `qemu_fw_cfg.h`;
  - `hw/input/`: `virtio-input.c`, `virtio-input-hid.c`, `virtio-input-host.c`, `ps2.c`, `hid.c`;
    `include/hw/input/`: `ps2.h`, `hid.h`;
  - `contrib/vhost-user-gpu/` (`vhost-user-gpu.c`, `vugpu.h`, `virgl.c`, `virgl.h`, `vugbm.c`, `vugbm.h`) and
    `contrib/vhost-user-input/main.c`. The two `meson.build` files and the `.json.in` are not catalogued;
  - `hw/nvram/fw_cfg.c` and `include/hw/nvram/fw_cfg.h` (the firmware configuration device).
  Every requested path exists at the tag; none was dropped. Each was resolved with `git ls-tree` on the fetched tree.
- A ref naming one of them **at a tag** imports it on first use when the network setting allows. Every other path, and
  any branch or commit, is fetched only by a person running `primarysource qemusrc fetch <path>[@<refspec>]`. Nothing is
  crawled; `search`, `files` and `outline` of a file that is not imported never request anything.
- Files are read with the `git` program over the git protocol, as `linuxsrc` does: `git fetch --depth 1
  --filter=blob:none <url> <commit>`, then `git cat-file blob <oid>` for each named path, sequential, two seconds apart,
  user agent `primarysource/<version> (qemusrc, pinned git reader)`. No web page is requested, no robots.txt applies, no
  `--ignore-robots`, nothing is spoofed.
- `PRIMARYSOURCE_QEMUSRC_NETWORK=offline` (or `PRIMARYSOURCE_QEMUSRC_READONLY=1`) refuses before a request is made. The
  collection is `HOLD` in `fetchplans.py`, like `linuxsrc`: `fetchall` does not run it until the owner does.

### Pins

Each catalogue path records the commit, its **git blob id**, the **sha256** of its bytes and the **licence** its head
states, all in `sources.toml`. The blob id is checked as the blob is read and the sha256 before anything is parsed or
written; a mismatch refuses and writes nothing. The store is kept outside the repository (`$PRIMARYSOURCE_QEMUSRC_HOME`,
else `$PRIMARYSOURCE_HOME/qemusrc`, else the per-user directory); the pins here were filled by a real fetch into
`D:\reference\qemusrc`.

## Commands

```
primarysource qemusrc fetch [PATH[@REFSPEC] ...] [--force]   no PATH: the 40 at v11.2.0
primarysource qemusrc index | list [PREFIX] [--toml] | versions | status
primarysource qemusrc read REF | outline PATH | search WORDS | cite REF
```

MCP tools (`primarysource mcp --collection qemusrc`): `qemusrc_read`, `_outline`, `_search`, `_cite`, `_files`,
`_versions`, `_status`.

## Sections

The scanner is `linuxsrc`'s: a brace counter over text with comments and strings blanked, no preprocessor. Functions,
declarations, `struct`/`union`/`enum`/`typedef`, initialised tables (`static const TypeInfo x = {...}`) and `#define`s
are named. A bare macro call such as `type_init(x)`, `OBJECT_DECLARE_SIMPLE_TYPE(...)` or `DECLARE_INSTANCE_CHECKER(...)`
is not a section; read it by line range. The 40 files cut with no `warning:`.

## Licence

Each file's licence is read from its own head, never assumed. The head is checked for an SPDX tag
(recorded as written), then for the project's standard header wording, which is recognised and recorded as
`<id> (header wording, no SPDX tag)`; a file whose head states neither is `unverified: no SPDX tag and no licence wording
in the file head`, and nothing is inferred from repository-level files. At `v11.2.0` one of the 40 files,
`qemu_fw_cfg.h`, carries an SPDX tag. Findings:

| licence recorded | files |
|---|---|
| `GPL-2.0-or-later (header wording)` | 19: the `contrib/vhost-user-gpu` set and `contrib/vhost-user-input/main.c`, `bochs-display.c`, `edid-generate.c`, `ramfb.c`, `vhost-user-gpu.c`, `virtio-gpu.c`, `virtio-gpu-base.c`, the three `virtio-input*.c`, `include/hw/display/vga.h`, `virtio-gpu-bswap.h`, `virtio-gpu-pixman.h` |
| `GPL-2.0-only (header wording)` | 4: `i2c-ddc.c`, `i2c-ddc.h`, `virtio-gpu.h`, `virtio-gpu-pci.h` |
| `MIT (header wording)` | 4: `fw_cfg.c`, `hid.c`, `ps2.c`, `ps2.h` (the permission-notice wording) |
| `BSD-3-Clause (header wording)` | 2: `virtio_gpu.h`, `virtio_input.h` (which say they are BSD licensed so any implementation may use them) |
| `BSD-3-Clause` (SPDX tag) | 1: `qemu_fw_cfg.h` |
| `unverified` | 10: the files with no licence text at all: `edid-region.c`, `ramfb-standalone.c`, `virtio-vga.c`, `virtio-vga.h`, `bochs-vbe.h`, `edid.h`, `ramfb.h`, `hid.h`, `virtio-input.h`, `fw_cfg.h` |

The authoritative per-file value is the `licence` line of each `[[file]]` in `sources.toml`. Placement is **volume**:
the files are fetched into the owner's home and are not baked into an image. No QEMU text is in this repository; the
tests use invented C.

## Where things are

`$PRIMARYSOURCE_QEMUSRC_HOME` (else `$PRIMARYSOURCE_HOME/qemusrc`, else the per-user directory):
`repos/qemu__qemu/refs.json`, `repos/qemu__qemu/<commit>/edition.json`, `files/`, `index.sqlite`, and `pins.json`.
