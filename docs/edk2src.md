# edk2src: EDK II source headers, cited by repository, refspec and path

`edk2src` serves the **industry-standard headers** of EDK II: the structures and constants firmware is written against
for PCI and PCI Express, ACPI, SMBIOS and the MP table. `tianocore` serves EDK II's prose; this is the code. A header is
what EDK II defines, not what a specification says: for normative wording read the specification (`uefi`, `smbios`).

It is `linuxsrc` (`docs/linuxsrc.md`) pointed at another repository, as `qemusrc` is, and it **runs linuxsrc's code**:
`primarysource.edk2src.library.Library` subclasses `primarysource.linuxsrc.library.Library` and sets a name, a catalogue,
a user agent, the shape of a release tag and how a file is decoded. Read `docs/linuxsrc.md` for how sections, repeated
names, pins and the home folder work; this page says only what differs.

## Ref grammar

```
edk2src:[<repo>//]<path>[@<refspec>][§<section>][¶<n>]
edk2src:[<repo>//]<path>[@<refspec>]:<first>-<last>
```

The only repository is `edk2` (`https://github.com/tianocore/edk2.git`, also the default), so `<repo>//` is normally left
out; a `git.kernel.org` path is refused. `<refspec>` is a tag (`edk2-stable202611`, the default), a branch or a full
40-digit commit. Examples:

- `edk2src:MdePkg/Include/IndustryStandard/SmBios.h§typedef SMBIOS_TABLE_TYPE0`
- `edk2src:MdePkg/Include/IndustryStandard/Acpi67.h@edk2-stable202611§EFI_ACPI_6_7_ROOT_SYSTEM_DESCRIPTION_POINTER`

## What is fetched

- **31 headers are pre-pinned** in `primarysource/edk2src/data/sources.toml` at the commit of `edk2-stable202611`
  (`556dcfb466e9f05affeaff881d738807f8156d3c`), 1,404,502 bytes, all under `MdePkg/Include/IndustryStandard/`:
  - PCI: `Pci.h`, `Pci22.h`, `Pci23.h`, `Pci30.h`, `PciCodeId.h`, `PciExpress21.h`, `30`, `31`, `40`, `50`, `60`, `70`,
    `MemoryMappedConfigurationSpaceAccessTable.h`;
  - `SmBios.h`, `LegacyBiosMpTable.h`;
  - ACPI: `Acpi.h`, `Acpi10.h`, `20`, `30`, `40`, `50`, `51`, `60` to `67`, `AcpiAml.h`.
  The repository's `License.txt` is not fetched: as in `qemusrc`, a licence is read from each file's own head.
- A ref naming one of them **at a release tag** (`edk2-stableYYYYMM`, or `.NN` for a point release) imports it on first
  use when the network setting allows. Every other path, and any branch or commit, is fetched only by a person running
  `primarysource edk2src fetch <path>[@<refspec>]`. Nothing is crawled and no search fetches.
- Files are read with the `git` program over the git protocol, as `linuxsrc` does, with the user agent
  `primarysource/<version> (edk2src, pinned git reader)`.
- `PRIMARYSOURCE_EDK2SRC_NETWORK=offline` (or `PRIMARYSOURCE_EDK2SRC_READONLY=1`) refuses before a request is made. The
  collection is `HOLD` in `fetchplans.py`, like `linuxsrc`: `fetchall` does not run it until the owner does.

## Line ends and pins

The files end their lines with CRLF. They are cut, stored and read with LF, so a line and its `span:` hash carry no
`\r`. The **sha256**, the **git blob id** and the size recorded in `sources.toml` and printed in a citation are those of
the bytes in the repository, CRLF included.

## Commands

```
primarysource edk2src fetch [PATH[@REFSPEC] ...] [--force]   no PATH: the 31 at edk2-stable202611
primarysource edk2src index | list [PREFIX] [--toml] | versions | status
primarysource edk2src read REF | outline PATH | search WORDS | cite REF
```

MCP tools (`primarysource mcp --collection edk2src`): `edk2src_read`, `_outline`, `_search`, `_cite`, `_files`,
`_versions`, `_status`.

## Sections

The scanner is `linuxsrc`'s: a brace counter, no preprocessor. Most of these headers are `#define`s, blocks of them and
`typedef struct` / `union` / `enum`, named `typedef X` (the bare `X` also reads it). `Pci.h` and `Acpi.h` only include
other headers and are one `head` section each. The 31 files cut with no `warning:`.

## Licence

All 31 files state one SPDX tag, `BSD-2-Clause-Patent`. A file fetched by name with none is recorded
`unverified: no SPDX tag in the file head`. Placement is **volume**: the files are fetched into the owner's home and are
not baked into an image. No EDK II text is in this repository; the tests use invented C.

## Where things are

`$PRIMARYSOURCE_EDK2SRC_HOME` (else `$PRIMARYSOURCE_HOME/edk2src`, else the per-user directory):
`repos/tianocore__edk2/refs.json`, `repos/tianocore__edk2/<commit>/edition.json`, `files/`, `index.sqlite`, and
`pins.json`.
