# linuxhv: the Linux kernel's Hyper-V guest documentation

Recorded 2026-12-17, asked for by `hvworker`. It serves `Documentation/virt/hyperv/` of torvalds/linux at a pinned
release (the tag `v7.3`, commit `c03c1a14507dfaf8b856c2608f9ac216021fc222`, the same one `kconfig` pins), read as
reStructuredText through `pkgdocs`, like `kconfig` (`docs/kconfig.md`).

```
primarysource linuxhv import                 # one request, a few KB; pinned by the manifest digest
primarysource linuxhv search "ring buffer"
primarysource mcp --collection linuxhv       # linuxhv_search, linuxhv_read, linuxhv_outline, linuxhv_cite, linuxhv_docs, linuxhv_status
```

**First use imports.** With nothing installed, the first call (`linuxhv_search`, `linuxhv_read`, ...) imports the pinned
edition (one request, a few KB). No acceptance variable is needed: the files are GPL-2.0-only documentation kept in the
owner's home. `PRIMARYSOURCE_LINUXHV_NETWORK=offline` turns it off. It is `Spec.auto_import`, set for this collection only.

Fetched from `kernel.googlesource.com/.../+archive/<commit>/Documentation/virt/hyperv.tar.gz`. Pin: manifest digest of
the selected files `55a90e1b2d2efb86cd3625ad52f79a14e635a4d23a8e165c1edb001bff764ace` (an import that matched it on
2026-12-17: 7 documents, 47 sections, 223 blocks, 0 reader warnings).

| doc | title |
|---|---|
| `overview` | Overview |
| `vmbus` | VMBus (channels, channel messages, interrupts, device creation and deletion) |
| `clocks` | Clocks and Timers |
| `vpci` | PCI pass-thru devices |
| `hibernation` | Hibernating Guest VMs |
| `coco` | Confidential Computing VMs |
| `index` | Hyper-V Enlightenments |

Refs: `linuxhv:vmbus§1` or `linuxhv:vmbus@c03c1a14507d§1` (a section by number, anchor or heading); `¶n` the nth block.

## Licence and what it means here

GPL-2.0-only: the kernel's `COPYING` says "GPL-2.0 WITH Linux-syscall-note" and `Documentation/process/license-rules.rst`
gives the kernel as "GPL version 2 only" (as read for `kconfig`; the files here carry no SPDX tag, so each records
`GPL-2.0-only (COPYING, no file tag)`). Placement is **layer**, as for `kconfig`. These are documents of what the Linux
*guest* does with Hyper-V: **not a specification** of the hypervisor (that is the TLFS: `msdocs` family `tlfs` and
`hvspec`). Using them as a reference to write one's own code is reading documentation; copying their text into
another work carries the GPL.

## Not done, and why

- **`drivers/hv` source is not imported.** No collection here serves kernel source: the existing kernel collections
  (`kconfig`, and `man`, `info`) are documentation text, `sysvabi` and `elf` are specifications, and `pkgdocs` has a C
  header reader (`readers/cheader.py`) but no collection that uses it for kernel files. Importing GPL-2.0 driver source
  would be a new collection with its own placement decision. The pointer for a human reader is `drivers/hv/` and
  `include/hyperv/` and `include/linux/hyperv.h` in the same repository; the paths were not listed or read here.
- `Documentation/virt/hyperv/` has no TLFS reference file: the kernel's own `hyperv-tlfs.h` header is under
  `include/hyperv/`, not in this folder, and was not fetched.

## Tests

`tests/test_pkgdocs_collections.py::test_linuxhv_names_the_hyperv_folder_and_records_the_default_licence`,
`tests/test_pkgdocs_collections.py::test_linuxhv_is_imported_on_first_use_and_not_when_the_network_is_off` and the
parameterised pin, licence and packaging checks over `SPECS` there.
