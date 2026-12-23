# secureboot: Secure Boot support material

`secureboot` serves the text that the Secure Boot work in the sibling projects cites and no other collection holds:
the shim SBAT specification and the code that applies it, Microsoft's Secure Boot objects documentation and dbx
information, the fwupd notes on the UEFI security databases, and the EDK II headers and reference code for image
verification and authenticated variables. It answers `sbkit` (`docs/sources.md`, the wishlist rows 1, 2 and 4, and
the "web-read only" SBAT and edk2 rows), `bootkit` (`sbat.*`) and `efikit` (`store.*`, which waits on
`VariableFormat.h`). It is built on `pkgdocs` (`docs/pkgdocs.md`) the way `supplychain` is (`docs/supplychain.md`).

Install: `pip install "primarysource[secureboot,mcp]"` (the extra adds nothing). Home:
`$PRIMARYSOURCE_SECUREBOOT_HOME`, else `$PRIMARYSOURCE_HOME/secureboot`. Import: `primarysource secureboot import`
(82 requests, one per second; see section 5). Serve: `primarysource mcp --collection secureboot`. Tools:
`secureboot_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

**State: built, not imported.** The catalogue (every pin and file list) was read from the GitHub API on 2026-12-19;
no file or archive has been downloaded, and no test touches the network. Nothing in this repository holds the text of
these sources: the tests use invented Markdown and code.

## 1. Trees, pins and licences

Each tree is one repository at one full commit, a release tag. Every file is pinned by path, size and git blob sha1 in
`primarysource/secureboot/data.py` (generated, 82 files, 3,197,800 bytes). All four are fetched file by file.

| Tree | Repository | Pin | Files | Bytes | Licence (where read) |
|---|---|---|---|---|---|
| `shim` | rhboot/shim | tag `16.1` (annotated), `afc49558b34548644c1cd0ad1b6526a9470182ed` (2025-08-13) | 26 | 272,188 | BSD-2-Clause (`COPYRIGHT`) |
| `secureboot-objects` | microsoft/secureboot_objects | tag `v1.7.2`, `9137849307f5f2e121256bff1010d6b7abba03c8` (2026-11-02) | 32 | 2,612,454 | BSD-2-Clause-Patent (`License.txt`, `Readme.md`) |
| `fwupd` | fwupd/fwupd | tag `2.1.10` (annotated), `985c4cdc618377cd8aac96a3866230ed5a8602a2` (2026-11-16) | 8 | 41,054 | LGPL-2.1 (`COPYING`) |
| `edk2-secboot` | tianocore/edk2 | tag `edk2-stable202611`, `556dcfb466e9f05affeaff881d738807f8156d3c` (2026-11-17) | 16 | 272,104 | BSD-2-Clause-Patent (`License.txt`) |

What each tree holds:

- `shim`: `SBAT.md`, `SBAT.example.md`, `SbatLevel_Variable.txt`, `Delivering_Sbat_Revocations.md`, `MokVars.txt`,
  `README.md`, `COPYRIGHT`; the code that implements them (`sbat.c`, `include/sbat.h`, `include/sbat_var_defs.h`,
  `sbat_var.S`, `generate_sbat_var_defs.c`, `csv.c`, `pe.c`, `mok.c`, `include/mok.h`, `verify.c`, `include/verify.h`,
  `include/wincert.h`, `include/efiauthenticated.h`, `include/ssp_var_defs.h`, `include/guid.h`, `shim.c`, `shim.h`)
  and its tests (`test-sbat.c`, `fuzz-sbat.c`). The `sbkit` wishlist row 1 named the first eleven; the rest are the
  files that show where the check is called.
- `secureboot-objects`: the repository's documentation (`Readme.md`, `PostSignedObjects/**.md`,
  `HighConfidenceBuckets/README.md`, `scripts/information/*.md`, `Templates/*`), the dbx information
  (`PreSignedObjects/DBX/dbx_info_msft_latest.json` and its schema, `Archived/*`, the eight history files, which serve
  `sb.real.history`), `PostSignedObjects/KEK/kek_update_map.json`, and five Python scripts that show how authenticated
  variables and default keys are built (`auth_var_tool.py`, `secure_boot_default_keys.py` and three helpers).
- `fwupd`: the READMEs of the `uefi-db`, `uefi-dbx` (and `dbxtool.md`), `uefi-kek`, `uefi-mok`, `uefi-pk` and
  `uefi-sbat` plugins, and `COPYING`.
- `edk2-secboot`: `MdePkg/Include/Guid/ImageAuthentication.h`, `GlobalVariable.h`, `Uefi/UefiMultiPhase.h`,
  `MdeModulePkg/Include/Guid/VariableFormat.h`, `Include/Library/AuthVariableLib.h`,
  `SecurityPkg/Include/Guid/AuthenticatedVariableFormat.h`, `Include/Library/SecureBootVariableLib.h`, the
  `DxeImageVerificationLib` (`.c`, `.h`, `.inf`, `Measurement.c`) and `AuthVariableLib` (`AuthService.c`,
  `AuthServiceInternal.h`, `AuthVariableLib.c`, `.inf`) sources, and `License.txt`. The `tianocore` collection serves the
  prose of the same repository (GitBook specifications and `.md` and `.rst` files) and no source, so nothing here
  repeats it.

**Placement is `layer`.** Every licence above permits a copy and asks that its notice is kept (BSD: in source form the
copyright notice, the conditions and the disclaimer; LGPL-2.1: the notices and the licence text). Each tree therefore
carries its licence file as a document, and the credit (`<material>, <holder>; retrieved from github.com/<repo> at
<label> (<commit>)`) is in the `cite:` footer of every read and outline, in `secureboot_cite`, in each document's
metadata and in `secureboot_status`.

Caveats recorded in each tree's `note` (shown by `secureboot_status`): the licence was read from the licence file at
the pinned commit, not from the header of every listed source file; shim's `COPYRIGHT` says significant portions derive
from Tianocore (Intel); the fwupd licence is LGPL-2.1 and whether its source headers say "or later" was not read.
The first import should grep the SPDX and copyright lines of the imported source files (ROADMAP
`secureboot.headers`).

## 2. Refs

`secureboot:<tree>/<path without .md>[@<commit>][§<section>][#<anchor>][¶<n>]`.

- `secureboot:shim/SBAT§Background` is a section of `SBAT.md` by heading; `secureboot:shim/SbatLevel_Variable.txt`
  is a text file read in paragraphs (blocks).
- A source, data or script file keeps its suffix (`.c`, `.h`, `.S`, `.inf`, `.json`, `.csv`, `.toml`, `.py`) and is one
  section whose blocks are 40-line runs, so `secureboot:edk2-secboot/MdePkg/Include/Guid/ImageAuthentication.h¶3` names
  lines 81 to 120. Licence files (`COPYRIGHT`, `License.txt`, `COPYING`) and `.txt` files are read in paragraphs.
- `secureboot_docs('shim')` lists documents by id prefix.

## 3. How the fetch is made safe

`primarysource/secureboot/fetcher.py` is the only network code and is `supplychain`'s, with its own network settings
(`PRIMARYSOURCE_NETWORK=offline` and `PRIMARYSOURCE_READONLY` are honoured at each request):

- Hosts: `raw.githubusercontent.com` (and `codeload.github.com`, unused by these trees), https on the default port, no
  credentials; `github.com` and `api.github.com` are refused before a request. One request per second.
- Each file is requested with a ceiling of its pinned size; the body is checked against the pinned size and git blob
  sha1 (`sha1("blob <n>\0" + bytes)`, what `git hash-object` prints). A missing, shorter, longer or altered file refuses
  the whole tree and installs nothing.
- Only after every file of a tree verifies is it packed and handed to the shared importer, which pins it by its
  manifest digest (`files_sha256`) and records `verified`, `pinned_files`, the licence and the credit.

## 4. Left out, and why

- **`fwupd/dbx-firmware`** (the dated `DBXUpdate-*.bin` series and `DBUpdate*.bin`, `sbkit` wishlist row 3). Its
  `COPYING` (read at the repository's head, 2026-12-19) carries the UEFI Revocation List terms: use for internal
  reference and for design, development and test, distribution only inside an operating system product or a firmware or
  hardware product, and "copying or reproduction of the UEFI Revocation List to any other server or location for
  further reproduction or redistribution on a standalone basis is expressly prohibited". A local copy that this
  collection could serve would be such a copy, so it is not catalogued. The files are also binary. The owner's own copy
  of the series, kept under the terms above, is what `sbkit` should read directly.
- **The binary objects of `microsoft/secureboot_objects`** (575 `.bin`, 15 `.efiauth2`, 9 `.der`; `sbkit` wishlist row 2
  asks for them as test vectors). The licence permits a copy, but this collection serves text, and a binary has no
  block, section or citation. They remain a download to a fixture directory under `sbkit`'s control, at the pinned
  commit above (the tree of `v1.7.2` lists each with its blob sha1). The 16 `HighConfidenceBuckets/*.csv` parts (about
  29 MB each) are likewise not listed; their `README.md` is.
- **`MdePkg/Include/Guid/AuthenticatedVariableFormat.h`**: does not exist at the pinned tag (the header is
  `SecurityPkg/Include/Guid/AuthenticatedVariableFormat.h`, which is listed).
- **Microsoft Learn pages and KB articles** (`sbkit` wishlist row 5): not a git tree; a `msdocs` matter.
- **Shim's `Cryptlib/`, `lib/`, `gnu-efi`, `crypt_blowfish.c`, `test-data/`** (OpenSSL headers, a submodule, other
  licences and binaries): not Secure Boot text.

## 5. What a first import downloads (for the owner to approve)

Nothing is requested until `primarysource secureboot import` is run. It makes 82 requests, one per second (about
1.5 minutes), 3,197,800 bytes in all, every one to `raw.githubusercontent.com/<repo>/<commit>/<path>`:

| # | Tree | Base URL | Files | Bytes |
|---|---|---|---|---|
| D1 | `shim` | `https://raw.githubusercontent.com/rhboot/shim/afc49558b34548644c1cd0ad1b6526a9470182ed/<path>` | 26 | 272,188 |
| D2 | `secureboot-objects` | `https://raw.githubusercontent.com/microsoft/secureboot_objects/9137849307f5f2e121256bff1010d6b7abba03c8/<path>` | 32 | 2,612,454 |
| D3 | `fwupd` | `https://raw.githubusercontent.com/fwupd/fwupd/985c4cdc618377cd8aac96a3866230ed5a8602a2/<path>` | 8 | 41,054 |
| D4 | `edk2-secboot` | `https://raw.githubusercontent.com/tianocore/edk2/556dcfb466e9f05affeaff881d738807f8156d3c/<path>` | 16 | 272,104 |

`<path>` is each file's path in `data.py`; the largest files are `dbx_info_msft_latest.json` (396,460), the Archived
dbx JSON files (about 375,000 each), `kek_update_map.json` (160,002) and `AuthService.c` (88,477). The exact list,
without fetching:

    python -c "from primarysource.secureboot.catalogue import TREES; from primarysource.secureboot import fetcher as f; \
    [print(f.raw_url(i, e.path), e.size) for i in TREES.values() for e in i.files]"

One tree at a time: `primarysource secureboot import --tree shim`.

## 6. Not verified

- Nothing was imported, so there are no section or block counts, reader warnings or stored sizes yet. A JSON file
  that is one long line would be one block; the sizes of the large `.json` files are known, their line structure is not.
- The licence of each included source file (see section 1), and fwupd's "or later".
- That the SBAT documents at `16.1` equal the `main` text `sbkit` and `bootkit` recorded on 2026-12-04 and 2026-12-12
  (`SBAT.md` is 30,072 bytes at `16.1`, the size `bootkit` recorded; its sha256 was not compared, since nothing was
  downloaded).
