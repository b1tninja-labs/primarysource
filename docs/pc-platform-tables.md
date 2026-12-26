# PC platform tables and structures: what governs each, and what is served

Inventory of 2026-12-23, for a VMM that writes these tables (`hypervkit`: MP and ACPI tables, a GDT for 32-bit entry,
PCI configuration space). Section refs below were returned by a search or a read on that day; the x86 ones ran this
repository's code at `25b6610` over the owner's imported corpora. A ref shows where to read, not that the statement in
a consumer's code is right.

## 1. The first gap is the served checkout, not an importer

The MCP servers run `D:\venvs\primarysource-main` (`PYTHONPATH` in `~/.claude.json`), a detached checkout at
`e06af37` (2026-12-16), 155 commits behind `main`. It has no `smbios`, `intel`, `amd`, `x86platform`, `pciids` or
`multiboot` package, so `primarysource_collections` lists them neither as served nor as not served. `smbios`, `intel`,
`amd`, `x86platform` and `pciids` already have data under `D:\reference`; `multiboot` imports on first use.

Moving that checkout to `main` and restarting the MCP clients gives the SMBIOS specification, the MultiProcessor
Specification, the Intel and AMD architecture manuals and `pci.ids` with no new code. It is the owner's checkout and
was not changed. New extras (`pypdf`, `aiogit`) may be needed in `D:\venvs\primarysource`.

The branch `claude/cpu-arch-sources-a14041` (the `ps-cpu-arch` session) holds six commits that are not on `main`, among
them search ranking changes for `smbios`, `intel`, `amd` and `x86platform`.

## 2. By topic

"Held" means imported under `D:\reference` with this repository's code. Sizes are bytes.

| Topic | Governing document, publisher | Version | Terms | Obtained from | State |
|---|---|---|---|---|---|
| SMBIOS / DMI | DSP0134, SMBIOS Reference Specification, DMTF | 3.10.0 (published 2026-09-07) | DMTF notice: reproduction for consistent uses with attribution (`docs/smbios.md`) | `DSP0134_3.10.0.pdf`, `https://www.dmtf.org/sites/default/files/standards/documents/DSP0134_3.10.0.pdf`, 1,305,800 | held (`smbios`), not served |
| ACPI | ACPI Specification, UEFI Forum | 6.6 (May 2025) | UEFI Forum copyright; uefi.org offers reading and download, and the front page permits an implementer to keep an internal copy unmodified | HTML `https://uefi.org/specs/ACPI/6.6/`; `ACPI_Spec_6.6.pdf`, 6,955,208 | **served** (`uefi:acpi-6.6`) |
| GDT, IDT, TSS, paging (x86) | Intel 64 and IA-32 SDM; AMD64 Architecture Programmer's Manual | SDM 325462 (held copy dated 2026-11); APM 40332 rev 4.11 | Both gated: personal or informational use, no redistribution (`docs/intel.md`, `docs/amd.md`) | `sdm.pdf` 26,664,929; `apm-2.pdf` 15,813,681 | held (`intel`, `amd`), not served |
| Intel MultiProcessor tables | MultiProcessor Specification, Intel | 1.4 (May 1997) | Title page: copying for internal use only. The copy is an unofficial course mirror (MIT 6.828) | `mp-spec-1.4.pdf`, 390,852 | held (`x86platform`), not served |
| PCI configuration space, capabilities | PCI Local Bus Specification; PCI Express Base Specification, PCI-SIG | Base 7.0 released 2025-06 | Members only, per press coverage of the 7.0 release; pcisig.com could not be read by the fetch tool | none freely | **gap** |
| PCI enhanced configuration (MCFG), PCI BIOS | PCI Firmware Specification, PCI-SIG | revision 3.3 is referenced in search results; not verified | members, as above; no free copy found | none freely | **gap** |
| PCI ids and class codes | `pci.ids` (PCI ID Project); PCI Code and ID Assignment Specification, PCI-SIG | pinned snapshot | `pci.ids`: GPL-2+ or BSD-3-Clause. The PCI-SIG document is reported free to non-members by a secondary site; not confirmed | `pci.ids` 1,704,387 | `pci.ids` held, not served; PCI-SIG document a **gap** |
| `$PIR` | PCI IRQ Routing Table Specification, Microsoft | 1.0 (1996-02-27), per search results | not read | no official address confirmed; third-party copies exist | **gap** |
| BIOS data area, EBDA | No standard defines the whole area. IBM's BIOS interface reference is historical; the BIOS Boot Specification (Compaq, Phoenix, Intel) names the BDA and EBDA | BBS 1.01 (1996-01-11) | BBS: a search result shows a grant to reproduce and distribute it; read the document before relying on that. IBM reference: not found | `specsbbs101.pdf`, `https://www.scs.stanford.edu/05au-cs240c/lab/specsbbs101.pdf`, 183,180 (mirror) | **gap** |
| Plug and Play BIOS tables (`$PnP`) | Plug and Play BIOS Specification (Compaq, Phoenix, Intel) | 1.0A (1994-05) | not read | `PNPBIOSSpecification-v1.0a.pdf`, `http://www.osdever.net/documents/PNPBIOSSpecification-v1.0a.pdf`, 198,965 (mirror, plain HTTP) | **gap** |
| Multiboot information, memory map | Multiboot Specification, GNU | 0.6.96 | GNU manual (`docs/multiboot.md`) | git, about 60 KB | collection exists, not served |

Not verified: DSP0134 is still 3.10.0 today (dmtf.org answered the fetch tool with 403; 3.10.0 is what
`docs/smbios.md` and a search result give); everything about PCI-SIG's access terms; the Internet Archive's copy of
Microsoft's `$PIR` page (its index answered 429).

## 3. Where to read

| Structure | Ref |
|---|---|
| SMBIOS 32-bit entry point; 64-bit entry point; structure header; strings | `smbios` `dsp0134§5.2.1`, `§5.2.2`, `§6.1.2`, `§6.1.3` |
| SMBIOS structures by type (0, 1, 4, 9, 17 ...) | `dsp0134§7.x` (`docs/smbios.md` lists them) |
| RSDP on IA-PC (BIOS) systems | `uefi:acpi-6.6§5.2.5.1` |
| ACPI table header and signature list; MADT | `uefi:acpi-6.6§5.2.6`; `§5.2.12` |
| E820 system address map | `uefi:acpi-6.6§15.1` |
| GDTR; `LGDT`/`LIDT`; system descriptor types; IA-32e descriptor tables | `intel` `sdm§vol3.2.4.1`, `sdm§vol2.LGDT-LIDT`, `sdm§vol3.3.5`, `§vol3.3.5.2` |
| 64-bit IDT; 64-bit TSS descriptor; task management in 64-bit mode | `sdm§vol3.7.14.1`, `§vol3.10.2.3`, `§vol3.10.7` |
| 4- and 5-level paging translation | `sdm§vol3.5.5.4` |
| AMD gate and long-mode descriptors | `amd` `apm-2§vol2.4.8.4`, `§vol2.4.8.5` |
| MP floating pointer; table header; entries | `x86platform` `mp-spec-1.4§4.1`, `§4.2`, `§4.3.x`, `§4.4` |
| MP default configurations; interrupt routing with multiple APICs | `mp-spec-1.4§5`, `§D.1` |
| AMD MMIO configuration base MSR | `amd` `ppr-1ah-00h-v1§MSRC001_0058` |
| virtio's PCI capability | `virtio:virtio-1.4§4.1.4` |

`MCFG` is not among the signatures ACPI defines itself (`§5.2.6`, Table 5.5); its layout is in another body's
document. The PCH datasheets in `x86platform` give the configuration registers of particular Intel devices, which is
not the specification of the header. The GDT needed for a 32-bit entry is defined by the manuals above; what a given
boot protocol requires in it is that protocol's document (for Multiboot, the `multiboot` collection).

## 4. Proposed order

1. **Serve what is held** (no importer): move the served checkout to `main`, restart the clients. Covers SMBIOS, MP,
   GDT/IDT/TSS/paging and PCI ids. Owner's action.
2. **Merge the `cpu-arch` retrieval commits** to `main` (that session's branch).
3. **`linuxsrc` pins for the gaps with no free specification.** No new reader: add files to
   `primarysource/linuxsrc/data/sources.toml`, each with blob id, sha256 and licence, behind its existing tests.
   Candidates, **paths from memory, to be confirmed by the first fetch**: `include/uapi/linux/pci_regs.h`
   (configuration space), `arch/x86/include/asm/pci_x86.h` and `arch/x86/pci/irq.c` (`$PIR`),
   `arch/x86/include/asm/mpspec_def.h`, `arch/x86/include/asm/desc_defs.h`, `arch/x86/kernel/ebda.c`,
   `arch/x86/include/uapi/asm/bootparam.h`, `include/acpi/actbl3.h` (MCFG). This shows what one consumer expects; it
   is not the specification, and a citation should say so.
4. **EDK II `MdePkg/Include/IndustryStandard` headers** as a small git-read source (PCI configuration space, MCFG,
   SMBIOS and ACPI structures). `PciCodeId.h` there is confirmed by a search result; the other file names and the
   licence are to be read before building. Needs a reader entry: `linuxsrc` reads git.kernel.org repositories and the
   torvalds mirror.
5. **`x86platform` additions**: the BIOS Boot Specification 1.01 and the Plug and Play BIOS 1.0A, from the mirrors
   above, gated and pinned like the other mirrors.
6. **Owner-supplied PDFs, local import only**: PCI Code and ID Assignment (if pcisig.com does offer it to
   non-members), Microsoft's `$PIR` specification, and any PCI-SIG specification the owner is licensed to hold.

Not proposed: third-party copies of PCI-SIG specifications (members' documents), and Ralf Brown's Interrupt List until
its terms have been read.

Every download and every new licence acceptance in steps 3 to 6 is asked of the owner first, with file, source and
size.

## 5. Prepared on 2026-12-23

No document or source file was downloaded for any of this.

- **Step 1 done:** the served checkout was moved to `25b6610`. `multiboot` still needs `aiogit` in the server's venv.
- **Step 2 ready:** `claude/pc-tables-cpu-arch-merge` (`fe98511`) merges the `cpu-arch` branch into `main` (`dd50309`);
  4885 tests, ruff and mypy pass. Not on `main`. It includes that branch's fetch of TI's TL16C550C datasheet, whose
  site terms forbid automated extraction, and existing indexes need rebuilding for some of its changes.
- **Step 3, checked by tree metadata at Linux v6.6** (`ffc253263a13`), 18 files, 336,284 bytes, all from
  github.com/torvalds/linux; licences are read from each file's SPDX tag at fetch:
  `include/uapi/linux/pci_regs.h`, `arch/x86/include/asm/pci_x86.h`, `arch/x86/pci/irq.c`, `arch/x86/pci/direct.c`,
  `arch/x86/pci/mmconfig-shared.c`, `arch/x86/include/asm/mpspec_def.h`, `arch/x86/kernel/mpparse.c`,
  `arch/x86/include/asm/desc_defs.h`, `arch/x86/include/asm/segment.h`, `arch/x86/boot/pm.c`,
  `arch/x86/include/asm/bios_ebda.h`, `arch/x86/kernel/ebda.c`, `arch/x86/include/uapi/asm/bootparam.h`,
  `arch/x86/include/asm/e820/types.h`, `include/acpi/actbl.h`, `include/acpi/actbl2.h`, `include/linux/dmi.h`,
  `drivers/firmware/dmi_scan.c`. Which of `actbl2.h` and `actbl3.h` holds the MCFG structure is checked after the fetch.
- **Step 4, scoped** at `edk2-stable202611` (`556dcfb466e9`): a new `edk2src` collection built like `qemusrc`, since
  `tianocore` reads only prose. 31 headers under `MdePkg/Include/IndustryStandard/`, 1,404,502 bytes: `Pci.h`,
  `Pci22.h`, `Pci23.h`, `Pci30.h`, `PciCodeId.h`, `PciExpress21.h`, `30`, `31`, `40`, `50`, `60`, `70`,
  `MemoryMappedConfigurationSpaceAccessTable.h`, `SmBios.h`, `LegacyBiosMpTable.h`, `Acpi.h`, `Acpi10.h`, `20`, `30`,
  `40`, `50`, `51`, `60` to `67`, `AcpiAml.h`. `License.txt` reads as BSD-2-Clause-Patent (read through a summary).
  No header there is named for `$PIR`. Two shared changes are needed: the first-use tag pattern, and CRLF line ends.
- **Step 5, on `claude/pc-tables-bios-specs`** (`7ecc1ae`): `bios-boot-1.01` is listed as fetchable and
  `pnp-bios-1.0a` as local import (plain HTTP only). Notices unread, no sha256. Once merged, a bare
  `x86platform fetch --accept-terms` downloads the BIOS Boot Specification.

## 6. Fetched on 2026-12-23, after the owner approved it

Merged into `main` on 2026-12-25, with the 25 `linuxsrc` files `main` had added meanwhile (56 pinned in all).

- **`linuxsrc`:** the 18 files of §5, 336,284 bytes. All are GPL-2.0 family or `BSD-3-Clause OR GPL-2.0`. The MCFG
  structure is in `actbl2.h`, so `actbl3.h` was not fetched.
- **`edk2src` (new):** the 31 headers of §5, 1,404,502 bytes, all `BSD-2-Clause-Patent`.
- **`x86platform`:** `bios-boot-1.01`, 183,180 bytes, 74 sections, pinned by sha256. Its title page (January 11, 1996)
  grants the right to use, implement, reproduce and distribute it at no charge.
- **Not fetched:** `pnp-bios-1.0a` (plain HTTP; the owner downloads it), and everything in step 6.
- The `cpu-arch` work of step 2 has reached `main`, so its trial-merge branch is no longer needed.
