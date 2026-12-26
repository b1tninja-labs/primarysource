# `msdocs`: Microsoft's PE/COFF, Authenticode and Windows on Arm documents

Recorded 2026-12-04, asked for by the owner while building `pekit` (a PE/COFF reader): the PE Format page and the
Authenticode PE document were in no local corpus and had to be read from the web, and the Windows-on-Arm hybrid binaries
(Arm64EC, Arm64X, CHPE) needed their documentation next to them. `openspecs` holds only `[MS-*]` documents and neither
of these is one, so this is a separate collection; nothing is duplicated.

```
primarysource msdocs fetch                  # every catalogued document, 2 s apart; stored ones are skipped
primarysource msdocs fetch --family hyperv-wmi    # one family: `msdocs fetch --help` lists them all
primarysource msdocs fetch pe-format --force --repin
primarysource msdocs info                   # each document's date and status; the topics not found
primarysource msdocs info authenticode-pe   # address, dates, sha256, terms
primarysource msdocs search "attribute certificate table"
primarysource msdocs read "msdocs:pe-format§appendix-a"
primarysource mcp --collection msdocs       # msdocs_read, msdocs_search, msdocs_outline, msdocs_cite, msdocs_info
```

The extra `[msdocs]` is empty (standard library only); `mcp` serves. Home: `$PRIMARYSOURCE_MSDOCS_HOME`, else
`$PRIMARYSOURCE_HOME/msdocs` (`D:\reference\msdocs` here).

## 1. How it works

- A fixed catalogue (`primarysource/msdocs/catalogue.py`): each document has an id, an address and a kind. Nothing is
  discovered from a site.
- **Learn pages are read as markdown.** `learn.microsoft.com` answers `Accept: text/markdown` with the page's markdown
  source (front matter with `ms.date`, `updated_at`, `canonicalUrl`). The shared fetcher could not send that header, so
  `fetch.urllib_transport` gained an optional `headers` argument (the User-Agent cannot be replaced). The markdown goes
  through `readers/markdown.py`; a section's id is its heading's slug, which is Learn's own page anchor, so
  `msdocs:pe-format§appendix-a-calculating-authenticode-pe-image-hash` names `#appendix-a-calculating-authenticode-pe-image-hash`.
  A unique beginning also resolves (`§appendix-a`).
- **The Word document** is read from `word/document.xml` with `readers/zipstream.py` and `readers/xml.py` (nothing is
  unpacked to disk): headings from the Heading1 to Heading4 styles, `PlainText` runs as one fenced block (ASN.1, C),
  term and definition pairs as one block, list items with their printed numbers, tables as pipe tables. The table of
  contents and Figure 1 (a picture) are dropped.
- Each fetched file is pinned by sha256 on first fetch; a later fetch whose bytes differ is `changed` and refused until
  `--repin`, because Learn pages are edited in place. Learn publishes no status: a live page is `current` as of its
  retrieval date, and the 2008 document is `historical`. The date of a page is its `ms.date`, else `updated_at`
  (`date_source` says which); the retrieval date is UTC.
- A heading keeps what is part of a name (underscores, code spans), so `§__vectorcall` resolves; a fence nested in a
  list stays one block; an answer without Learn's front matter is refused and not pinned; `reparse` refuses a stored
  file that no longer matches its pin.
- Refs and results follow the other collections (`¶n` counts blocks; `cite:`, `span:`, `next:` footer lines).

## 2. Documents (retrieved 2026-12-05 UTC; sha256 is of the bytes fetched)

| id | page | date | sha256 (first 16) |
|---|---|---|---|
| `pe-format` | learn.microsoft.com/en-us/windows/win32/debug/pe-format | ms.date 2026-09-10 | 563f2dd952e16ca8 |
| `authenticode-pe` | download.microsoft.com/download/9/c/5/9c5b2167-8017-4bae-9fde-d599bac8184a/Authenticode_PE.docx | v1.0, 2008-03-21 (history: 2008-07-29, two URLs) | 8f918de101954972 |
| `arm64ec` | .../windows/arm/arm64ec | ms.date 2026-03-24 | 60a88f2aad808cb2 |
| `arm64ec-build` | .../windows/arm/arm64ec-build | updated_at 2025-11-07 | fd78f69167d7c22b |
| `arm64ec-abi` | .../windows/arm/arm64ec-abi | ms.date 2025-11-06 | 54a6e032786d0114 |
| `arm64x-pe` | .../windows/arm/arm64x-pe | updated_at 2025-11-07 | 5e4566f6bea650ff |
| `arm64x-build` | .../windows/arm/arm64x-build | updated_at 2025-11-07 | 6bf436a97c7c4b5c |
| `arm-x86-emulation` | .../windows/arm/apps-on-arm-x86-emulation | ms.date 2025-11-06 | 4c42748e7b8840ad |
| `arm64ec-abi-conventions` | .../cpp/build/arm64ec-windows-abi-conventions | updated_at 2025-11-05 | 11128e8ad8de8492 |
| `arm64-abi-conventions` | .../cpp/build/arm64-windows-abi-conventions | updated_at 2025-11-05 | b9c483e73b74ead4 |
| `arm-migration-issues` | .../cpp/build/common-visual-cpp-arm-migration-issues | updated_at 2025-11-05 | df196c4b61e941a1 |
| `load-config-32` | .../windows/win32/api/winnt/ns-winnt-image_load_config_directory32 | updated_at 2025-05-19 | a1e131ba5789dd0f |
| `load-config-64` | .../windows/win32/api/winnt/ns-winnt-image_load_config_directory64 | updated_at 2025-05-19 | 5dd3eccf72bf28bd |

(Prefix `https://learn.microsoft.com/en-us/` for the `...` rows. The three `cpp/build` pages redirect to `?view=msvc-180`.)
`msdocs info <doc>` prints the full sha256 and the address as recorded.

## 3. Terms, as read 2026-12-04

- **Learn pages.** Microsoft Learn Terms of Use (<https://learn.microsoft.com/en-us/legal/termsofuse>, ms.date
  2025-05-12): the Services are "for your personal and non-commercial use"; one may not "modify, copy, distribute,
  transmit, publicly display ... reproduce, publish" them without prior written consent. Documents may be used for
  informational, non-commercial or personal use, unmodified, and "will not be copied or posted on any network
  computer". Consequence: a private local copy and index for the owner's own work; **no text in the repository, a
  wheel or an image**; the tests use invented text. `robots.txt` (read 2026-12-04) disallows only answers, search,
  attachments and similar paths and sets no `Crawl-delay`; requests are 2 s apart.
- **The Authenticode PE document.** Its own LICENSE AGREEMENT (in the file): the specification is provided to aid
  development of certificate-signing tools, reproduction and derivative works need permission, and Microsoft will grant
  a royalty-free patent license on reasonable and non-discriminatory terms for "software tools to generate digital
  signatures and in EFI firmware to verify the signatures, each exclusively in Portable Executable and Common Object
  File Format images". It is indexed locally only. The copyright is 2008 Microsoft Corporation.
- **microsoft/pdb-rs** (GitHub): MIT licence (its `LICENSE`, read 2026-12-13). Fetched at a commit; see §8.
- **microsoft-pdb** (GitHub): MIT licence (its `LICENSE`), archived (last push 2023-04-27). Source code, not fetched.
- **The Learn pages' sources** on GitHub carry their own licence: `MicrosoftDocs/windows-dev-docs` (the Arm pages) has a
  CC BY 4.0 `LICENSE` (read 2026-12-13). The collection fetches from the website, so the Terms of Use above are what it
  follows; the GitHub text was not compared with the live pages.

## 4. Searched for and not held here

`msdocs info` prints this list. Rechecked 2026-12-13 (the first version called the PDB and CodeView documents and the
`ntimage.h` declarations missing):

| Topic | Result |
|---|---|
| CHPE / x86-on-Arm hybrid binary layout | **no document**; `IMAGE_CHPE_METADATA_X86` is declared in `ntimage.h` (`microsoft/wdkmetadata`) |
| `IMAGE_ARM64EC_METADATA` | **no document**; declared in the same `ntimage.h`, field names only; not in `winnt.h` of SDK 10.0.26100.0 |
| Dynamic value relocation table records (and Arm64X) | **no document**; declarations in the SDK's `winnt.h` and in `ntimage.h` |
| A Hyper-V PXE or network boot page | **not found** under that name (Learn searches of 2026-12-05); the facts are in `hyperv-generation`, `hyperv-set-vmfirmware` and `hyperv-add-vmnetworkadapter` |
| A page called "Common Arm64EC porting issues" | **not found** under that name; closest `arm64ec-abi`, `arm64ec-abi-conventions`, `arm-migration-issues` |

What Microsoft documents for Windows on Arm: the Arm64EC concept, interoperability and how to identify Arm64EC binaries
(`arm64ec`), the register mapping and thunk and helper conventions (`arm64ec-abi`, `arm64ec-abi-conventions`), Arm64X as a
file that carries both sets of code and entry points and the pure forwarder DLL (`arm64x-pe`, `arm64x-build`), the machine
values `0xA641` and `0xA64E` (`pe-format`, Machine Types), the load-configuration field list (`load-config-64`).

## 5. Not done

- Nothing here has been checked against a binary. This machine does hold some (scan of 2026-12-13 over `C:\Windows`
  and both Program Files): 52 ARM64X-type and 6 Arm64EC images with a non-zero CHPE metadata pointer, for example
  `Windows Kits\10\Redist\D3D\arm64\d3dcompiler_47.dll` (ARM64X), and ARM64EC members in the SDK's `arm64` import
  libraries. No x86 CHPE image was found.
- `ntimage.h`, `winnt.h` and `microsoft-pdb` are not fetched.
- Figure 1 of the Authenticode document is a picture and is not kept.

## 6. Management Infrastructure and Hyper-V WMI pages (added 2026-12-06)

Asked for by the CimSharp project (`docs/cim-sources.md` has the licensing reading and the page counts). Three families
on top of the PE and Arm documents: `mi-api` (the `mi.h` reference, 231 pages), `mi-guide` (the MI guide, 14 pages) and
`hyperv-wmi` (the Hyper-V WMI v2 provider classes, 20 pages). The ids are the Learn address tails
(`msdocs:nf-mi_session_getinstance`, `msdocs:ns-mi_value`, `msdocs:ne-mi_result`, `msdocs:msvm-computersystem`).
`msdocs info <doc>` gives the address and pin. The page lists live in `primarysource/msdocs/wmi_pages.py` and the guide
and Hyper-V lists in `catalogue.py`; `tests/test_msdocs.py` pins the core pages, the exact Hyper-V list and counts
that may only grow.


## 7. Certificate stores, CNG, Schannel and trust pages (added 2026-12-12)

Asked for by tlskit's platform backends. Four families: `certstore` (the `wincrypt.h` store and chain functions and
structures), `cng` (the `bcrypt.h` and `ncrypt.h` functions and the key storage and identifier pages), `schannel`
(the SSPI functions, the Schannel structures and how-to pages) and `trust` (the AD CS certificate trust pages, the
system store locations, the Trusted Root Program requirements and release notes). The reference pages' ids are the
address tails (`msdocs:nf-ncrypt-ncryptsignhash`, `msdocs:ns-schannel-sch_credentials`,
`msdocs:initializesecuritycontext--schannel`). The lists are `primarysource/msdocs/platform_pages.py`.

```
primarysource msdocs fetch --family certstore --family cng --family schannel --family trust
```

What they say about the Windows ROOT store (quote the ref, not this summary):

- **Not every trusted root need be in it.** `policy-csp-admx-icm` (current) says that, unless the policy turns it
  off, a computer presented with a certificate from an untrusted root asks Windows Update whether Microsoft has added
  that CA. `automatic-root-certificates-update` (historical, Windows Server 2008 R2) says the same, and
  `nf-wincrypt-certgetcertificatechain` has a flag, `CERT_CHAIN_DISABLE_AUTH_ROOT_AUTO_UPDATE`, that stops the
  automatic update of third-party roots (a flag of one call, so for one chain: an inference). That enumerating the
  store downloads nothing, so it is a snapshot, is an inference.
- **Untrusted certificates are kept apart.** The disallowed list is its own CTL (`certificate-trust`,
  `configure-trusted-roots-disallowed-certificates`), there is a Disallowed store that takes precedence over the
  others (`troubleshoot-imds-certificates`), and chain building reports `CERT_TRUST_IS_EXPLICIT_DISTRUST`
  (`ns-wincrypt-cert_trust_status`). `nf-wincrypt-certenumcertificatesinstore` says nothing about excluding them. From
  that silence it follows, as an inference, that a caller taking anchors out of the store must exclude them itself, or
  ask Windows to verify the chain (`CertGetCertificateChain`, `CertVerifyCertificateChainPolicy`; the second was not
  read for this).
- **Some distrust is by date or by purpose.** The deployment notices (`trusted-root-release-2025-08`) distrust only
  certificates issued after a date for some roots, per purpose, which a bare list of anchors cannot express.
  `ne-certenroll-certenroll_propertyid` lists the property ids; for the ones that look like distrust (104, 122, 126 and
  127) it gives a value and no description, and no other page found says what they hold.
- `nf-wincrypt-certopensystemstorew` says the function reaches current user certificates only, and
  `local-machine-and-current-user-certificate-stores` says current user stores, except Personal, inherit the local
  machine's. The pages differ in scope and can both be true; that `CertOpenSystemStoreW` of `ROOT` then includes the
  machine's roots is an inference that neither states, so test it. Read both before choosing `CertOpenSystemStoreW` or
  `CertOpenStore` with a system store location.
- OpenSSL's `truststore:OSSL_STORE-winstore` (its provider for the ROOT store) says certificates cannot all be
  enumerated through it (only searched by name) and that the store's added constraining properties are not honoured.

## 8. PDB, MSF and CodeView (added 2026-12-13)

The `docs/` directory of <https://github.com/microsoft/pdb-rs> at commit `2081a0dd` (2026-08-24): 79 markdown pages,
families `pdb` (the MSF container and the PDB streams) and `codeview` (symbol, type and item records, line data). The
repository calls them **non-authoritative**, a synthesis of public sources, so every citation and search hit says
`[non-authoritative]`. It also leaves out compiler PDBs, Portable PDBs and old-toolset CodeView, and does not cover
every symbol kind: an absent record is not evidence that it does not exist.

```
primarysource msdocs fetch --family pdb --family codeview
```

Ids come from the path: `docs/pdb/msf.md` is `msdocs:pdb-msf`, `docs/codeview/types/lf_pointer.md` is
`msdocs:codeview-lf_pointer`, and a page at the top of `docs/` is `msdocs:pdbrs-<name>`. A citation gives the commit and
the page's address at that commit. The pages are in `primarysource/msdocs/pdbrs_pages.py`; to move to a newer commit,
change it there and fetch with `--repin`.


## 9. Where the documents disagree with files (checked 2026-12-14 and 2026-12-19)

Read against images, PDBs from Visual Studio 18 (MSVC 14.50.35717), arm64 import libraries and `winnt.h` of SDK
10.0.26100.0, with parsers written for the check and a second check of the longer list by a different parser. Each of these
documents carries the line as a `warning:` on `read`, `outline`, `cite` and `info` (`catalogue.DISAGREES`). A page with
several sections (`pe-format`, `codeview-symbols`) warns on a `read` or `cite` only about the sections it returns.

| Document | What the files show |
|---|---|
| `pe-format` | the load configuration table calls offset 0 Characteristics; it holds Size; images of Arm64EC and Arm64X hold machine 0x8664 and 0xAA64 (0xA641 is in import libraries); ARM64EC import members carry three strings and name type 4, and a third archive member named /<ECSYMBOLS>/; debug types 12, 13 and 14 are in use but not listed, and extended DLL characteristics 0x80 is not described; ARM64 .pdata entries are 8 bytes, a format the page does not give |
| `codeview-symbols` | S_GDATA32 and S_LDATA32 are given as 0x1007 and 0x1008; files hold 0x110C and 0x110D; record padding is zero bytes, not F1 F2 F3 |
| `codeview-s_end` | scopes opened by S_INLINESITE (0x114D) end with 0x114E, not S_END |
| `codeview-s_procs` | p_end is the stream offset of the closing record (counting the 4-byte signature), not relative to the procedure record |
| `codeview-s_local` | flags is declared uint32_t; in files it is 16 bits and the name follows at once; DEFRANGE_REGISTER carries an 8-byte address range (offset, section, length) before its gaps |
| `codeview-s_inlinesite` | S_INLINESITE (0x114D) carries binary annotations too, not only S_INLINESITE2 |
| `codeview-s_frameproc` | bit 12 of flags is set in most records, though bits 9 to 31 are said to be zero |
| `codeview-s_compile` | reserved bits 17 and 19 of the flags are set by some compilers |
| `codeview-types` | the summary lists LF_ARRAY as 0x1502; it is 0x1503, as the LF_ARRAY page says |
| `codeview-lf_arglist` | an argument list can have many referrers, not exactly one |
| `codeview-lf_fieldlist` | F1 to F3 padding bytes sit between and after the members; the page does not mention them |
| `codeview-lf_udt_src_line` | in compiler PDBs file_name is an IPI LF_STRING_ID index, not a /names offset |
| `codeview-lf_buildinfo` | a 16-bit count comes before the item ids; the declared structure leaves it out |
| `codeview-primitive_types` | bit 3 is set in used indexes (0x08, 0x7A, 0x7B), though it is said to be always zero |
| `codeview-number` | the example 04 80 fe ff ff ff is labelled LF_LONG but 0x8004 is LF_ULONG |
| `pdb-msf` | the worked example puts big_stream_pages_map at 0x3C; it is at 0x34, as the structure says |
| `pdb-dbi_stream` | every PDB sampled holds version 19990903; none holds the 20091201 the page calls current |
| `pdb-dbi_modules` | old_module_index is 0 in every module, not the module's index the page asks for |
| `pdb-globals` | the global symbol index also holds S_PROCREF (0x1125) and thread records, which the list leaves out; the public symbol address map is sorted by (segment, offset), not by name; the page says both |
| `pdb-tpi_stream` | other than UDT names, records hash as CRC-32 (initial state 0, no final complement) over the whole record; LF_UDT_SRC_LINE and LF_UDT_MOD_SRC_LINE hash their 4-byte UDT index with the name hash; the page is silent |
| `pdb-pdbi_stream` | present_mask_size counts 32-bit words, ceil(hash_size/32), so it is not at least num_hashes*4 |
| `pdb-names_stream` | strings_size need not be a multiple of 4 |

Claims that did not hold up are not listed: `pdb-dbi_sources` (num_modules and num_sources match the files), the
name hash of ordinary UDTs, and an extended DLL characteristic of 0x80000000. This is a sample of a few PDBs and images,
not an audit, so a layout from these pages still wants checking against a real file.

## TPM Base Services (`tbs`, added 2026-12-15)

Asked for by `tpmkit` (a TPM 2.0 library), whose Windows route is TBS: 19 Learn pages, fetched with
`primarysource msdocs fetch --family tbs`. The `tbs.h` functions `Tbsi_Context_Create`, `Tbsip_Submit_Command`,
`Tbsip_Context_Close`, `Tbsip_Cancel_Commands`, `Tbsi_Get_TCG_Log`, `Tbsi_Get_TCG_Log_Ex`, `Tbsi_GetDeviceInfo`,
`Tbsi_Physical_Presence_Command`, `Tbsi_Get_OwnerAuth` and `Tbsi_Revoke_Attestation`; the structures `TBS_CONTEXT_PARAMS`,
`TBS_CONTEXT_PARAMS2` and `TPM_DEVICE_INFO`; and the header index, portal, about, functions, structures and return-code
pages. Ids are the Learn address tails (`nf-tbs-tbsip_submit_command`, `tbs-return-codes`). `Tbsi_Create_Windows_Key`,
`Tbsi_Is_Tpm_Present` and `Tbsi_Trigger_Ctrl` and the `tbs-architecture` and `tbs-using-tbs` addresses are 404 on that
date and are not catalogued. Terms are the Learn terms above.

## Certificate enrollment (`enroll`, added 2026-12-16)

Asked for by `pkikit` (a private PKI and CA plan): 29 Learn pages, fetched with `primarysource msdocs fetch --family enroll`.
The AD CS pages (overview, CA role, CA Web Enrollment, CEP, CES, key-based renewal, NDES and its policy module and service
account), the `certreq` and `certutil` commands, the Certificate Services overview and architecture, the `certenroll.h`
header index, twelve `certenroll` interfaces (`IX509Enrollment`, the PKCS #10, PKCS #7 and CMC request interfaces,
`IX509EnrollmentPolicyServer` and others) and `ICertRequest`, `ICertRequest2` and `ICertRequest3` of `certcli.h`. Ids are the
Learn address tails (`nn-certenroll-ix509enrollment`) or a short name (`adcs-ces`, `certreq`). On that date
`windows/win32/seccrypto/certificate-enrollment-api`, `.../certificate-enrollment`, `adcs/certificate-enrollment-web-services`
and `windows-commands/certreq` were 404; `certreq` is `certreq_1`. Terms are the Learn terms above. The wire protocols
behind CEP, CES and the DCOM interface are `[MS-XCEP]`, `[MS-WSTEP]`, `[MS-WCCE]` and `[MS-ICPR]` in `openspecs`.

## Hypervisor TLFS, Windows Hypervisor Platform and Hyper-V sockets (`tlfs`, `whp` and the Hyper-V sockets page, added 2026-12-17)

Asked for by `hvworker` (a user-mode VM monitor on the Windows Hypervisor Platform). Two families and the sockets page, 193 pages, all
answered on 2026-12-17:

```
primarysource msdocs fetch --family tlfs --family whp --family hyperv-guest     # about 7 minutes at 2 s a page
primarysource msdocs search "WHvRunVirtualProcessor exit reason"
```

- **`tlfs`** (88 pages): `virtualization/hyper-v-on-windows/tlfs/`, the Hypervisor Top Level Functional Specification as
  Learn now hosts it. Its landing page says no new TLFS PDFs will be published and "consider this document as the main
  reference"; the last PDFs are in the `hvspec` collection (`docs/hvspec.md`). Ids: `tlfs` (landing page),
  `tlfs-<path>` with `/` as `-` (`tlfs-feature-discovery`, `tlfs-datatypes-overview`, `tlfs-hypercalls-overview`,
  `tlfs-hypercalls-hvcallpostmessage`, one page per hypercall). The list is the table of contents plus every page those
  link to under the same folder (`primarysource/msdocs/hyperv_pages.py`). The landing page says the specification is
  "provided under the Microsoft Open Specification Promise"; the fetch still follows the Learn terms in section 3.
- **`whp`** (104 pages): `virtualization/api/hypervisor-platform/` (overview, headers, samples, the data-type pages
  and one page per function, with the exit-context pages) and `virtualization/api/hypervisor-instruction-emulator/`,
  from `virtualization/api/toc.json`. Ids `whp-<last path part>`: `whp-whvcreatepartition`, `whp-whvrunvirtualprocessor`,
  `whp-whvpartitionpropertydatatypes`, `whp-whvexitcontextdatatypes`, `whp-whvcreatenotificationport`,
  `whp-whvpostvirtualprocessorsynicmessage`, `whp-whvsignalvirtualprocessorsynicevent`, `whp-memoryaccess`,
  `whp-whvemulatorcreateemulator`. The emulator pages `WHvEmulatorTryIoEmulation` and `WHvEmulatorTryMmioEmulation`
  share one Learn page, `whp-whvemulatortryemulation`.
- **Hyper-V sockets** (1 page): `hyperv-integration-service` of the `hyperv-guest` family (section 11, catalogued first;
  one address is one entry), `windows-server/virtualization/hyper-v/make-integration-service`. The older address
  `virtualization/hyper-v-on-windows/user-guide/make-integration-service` answers with the same page and names the
  windows-server address as canonical.

**First use fetches.** `tlfs`, `whp` and `hyperv-guest` are fetched automatically (`primarysource/msdocs/autofetch.py`): a read,
outline, cite or info of a page that is not imported yet, or a search with `doc=<page>`, downloads that one page (2 s)
through the same fetcher. No acceptance variable is needed (the Learn terms allow a private copy). A search with no
`doc` covers only what is imported; run the `fetch --family` command above to load all 193 pages.
`PRIMARYSOURCE_MSDOCS_NETWORK=offline` turns the first-use fetch off. Tests:
`tests/test_msdocs.py::test_a_page_of_an_automatic_family_is_fetched_the_first_time_it_is_read` and three more.

A background note to this work said msdocs had no WHP, VMBus, TLFS or Hyper-V sockets page. The WHP, TLFS and sockets
pages do exist on Learn and are now catalogued; **no Learn page on VMBus was found** (the table of contents of
`virtualization/` and `virtualization/api/` names none). `tests/test_msdocs.py::test_the_hypervisor_tlfs_whp_and_sockets_pages_are_catalogued_from_learn`
pins the ids and addresses (no network).

## 10. Fetching: first use, the full command and the terms gate (added 2026-12-16)

The catalogue is a set of families (`pe`, `arm`, `mi-api`, `schannel`, `tlfs`, `pdb`, `codeview`, ...; `msdocs info` lists
them). Three ways to get documents:

- **First use.** The families in `autofetch.FAMILIES` (`tlfs`, `whp`, `hyperv-guest`, and `pdb`, `codeview` from
  `microsoft/pdb-rs`) download a page the first time it is read, outlined, cited or named in a search. No variable is
  needed: the Learn terms allow a private copy (§3) and `pdb-rs` is MIT. `PRIMARYSOURCE_MSDOCS_NETWORK=offline` turns it off.
- **`primarysource msdocs fetch`** takes everything the owner may fetch, in one command; `--family F` or document ids take
  part of it, and `--dry-run` says what would be fetched.
- **A licence that asks for permission.** The Authenticode document's own LICENSE AGREEMENT requires permission for
  reproduction (§3), so fetching it needs `PRIMARYSOURCE_MSDOCS_ACCEPT_TERMS=1`, the owner's assertion that they have read
  it and accept it (`docs/terms-gate.md`: the package does not check it, and no agent or test sets it for the owner's own
  home). It gates fetching only: reading what is already in the home needs nothing.

Without the variable a plain `fetch`, or `fetch --family pe`, fetches the rest and reports the Authenticode document as
**held**: one line naming it and the variable, exit 0. Naming the document itself is a refusal, exit 1. `info authenticode-pe` says its fetch
needs the variable. The MCP tools can download a page of an automatic family the first time it is read, so they are not
announced as read-only. Put the variable in the checkout's `.env` (`docs/terms-gate.md` §3b).

## 11. Hyper-V guest channel, enhanced session and exFAT pages (added 2026-12-16)

Asked for by rdpkit (Hyper-V transport), pxekit (Hyper-V network boot) and fatkit. Addresses were read from Learn on
2026-12-16, each loading with `Accept: text/markdown`:

- `hyperv-guest` (new family): `hyperv-integration-service` (Hyper-V sockets, `AF_HYPERV`, registering a service GUID;
  `windows-server/virtualization/hyper-v/make-integration-service`) and `hyperv-enhanced-session` (Enhanced Session
  Mode; `.../enhanced-session-mode`).
- `exfat` (new family): `exfat-specification` (`windows/win32/fileio/exfat-specification`).
- `hyperv-wmi` gains `msvm-guestcommunicationservice` (now 21 pages); `hyperv` gains `hyperv-set-vmbios` (the
  Generation 1 boot order, which pxekit's notes cite).

The addresses under `virtualization/hyper-v-on-windows/user-guide/` that the notes had guessed redirect to the
`windows-server/virtualization/hyper-v/` ones above, and `.../develop/` is a 404; `info` lists this under not found.
`New-VMSwitch` and `New-NetFirewallRule` are not added because the notes do not cite them.

```
primarysource msdocs fetch --family hyperv-guest --family exfat
```

## 12. Hyper-V architecture, integration services and AddKvpItems (added 2026-12-19)

Read from hvworker's notes. `hyperv-architecture` (`windows-server/virtualization/hyper-v/architecture`, family `hyperv`; its glossary names the VM worker process), `hyperv-integration-services` (`.../manage/manage-hyper-v-integration-services`, family `hyperv-guest`) and `addkvpitems-msvm-virtualsystemmanagementservice` (family `hyperv-wmi`, now 22 pages). The addresses were loaded once with `Accept: text/markdown` and answered 200 without a redirect; none has been through the converter. `msdocs fetch --family hyperv-guest` fetches the second.

## 13. Symbol stores, symbol servers and the public symbol server (`symstore`, added 2026-12-20)

Asked for by symkit (a caching symbol-server proxy, `D:\code\symkit`), whose protocol notes could cite no document of the
store layout. 36 Learn pages under `windows-hardware/drivers/debugger/` plus the public symbol server's licence terms
(`legal/windows-sdk/microsoft-symbol-server-license-terms`), all loaded with `Accept: text/markdown` on 2026-12-20 and
imported with the ordinary fetcher; the ids are the address tails (`msdocs:symbol-store-folder-tree`). The family is in
`autofetch.FAMILIES`, so a page downloads the first time it is read. The list is `primarysource/msdocs/symstore_pages.py`.

```
primarysource msdocs fetch --family symstore
```

Where to read what (sections are Learn's anchor slugs; `outline` lists them):

- Public server address, `srv*cache*https://msdl.microsoft.com/download/symbols`, TLS 1.2 or later, `.symfix`:
  `microsoft-public-symbols`. It summarises the licence terms (debugging and testing use, no unauthorised use) and links them.
- Two-tier layout and `index2.txt`, the `000Admin` folder (`convertstore.exe`), the single-tier tree: `symbol-store-folder-tree`.
  `configuring-the-registry` (UriTiers) says the presence of `index2.txt` in the root marks a 2-tier store and gives both
  path forms, with `file.ptr` and a compressed `widget.dl_` as the candidate names.
- `file.ptr`, `refs.ptr`, a lookup directory from time stamp and image size or signature and age: `symbol-storage-format`
  (`file.ptr` also in `configuring-the-registry`); `symstore` states the lookup rule; `handling-file-pointers` covers
  pointers added with `/p`; `file-system-references-and-symbol-files` is about 8.3 short file names. `000admin` holds one
  file per transaction plus `server.txt` and `history.txt`: `symstore-transactions`.
- Compression: `symstore-command-line-options` (`/compress [CAB|ZIP]`), `advanced-symsrv-use` (a compressed file stays
  compressed in mid-level stores and is expanded in the bottom store; HTTP and compressed stores always use a downstream store).
- Proxying and caching: `symproxy`, `installing-symproxy`, `configuring-iis-for-symproxy`, `configuring-the-registry`,
  `caching-acquired-symbol-files`, `dealing-with-unavailable-symbol-stores`, `setting-up-exclusion-lists`,
  `firewalls-and-proxy-servers`, `http-symbol-stores`.
- Symbol path syntax (`srv*`, `symsrv*`, `cache*`): `symbol-path`, `using-a-symbol-server`, `environment-variables`.

### Terms of the public symbol server (read 2026-12-20, `microsoft-symbol-server-license-terms`, last updated June 2022)

A licence agreement between the user and Microsoft, accepted by using the server, including through third-party tools.
Paraphrased: the Symbol Items (symbols, binaries and executables served) may be downloaded in any number of copies,
including deployment inside an internal corporate network, solely for performance, security or functional debugging and
testing of the user's own software as used with Microsoft software, or as Microsoft otherwise authorises. Section 5
forbids reverse engineering beyond that debugging purpose, removing Microsoft's notices, unlawful use, and "share,
publish, rent, or lease" of the Symbol Items or offering them as stand-alone offerings to others. The server may collect
usage data (section 2), updates may be installed automatically, Microsoft is not obliged to provide support, and only
direct damages are recoverable, up to US$5. Consequence for a caching proxy: section 1 expressly covers deployment
inside an internal corporate network for those purposes; serving Microsoft's files beyond that is where section 5(d)
applies and needs Microsoft's authorisation (a reading of the text, not legal advice). TLS 1.2 or later and the address
for reporting problems are on `microsoft-public-symbols`, not in the licence.

### Searched for and not found (also in `msdocs info`)

`pingme.txt` (no match in any of the pages), the rule for compressed file names ending in `_`, a prose statement of the
PDB signature-plus-age directory name, and guessed addresses `symbol-server-and-symbol-stores`, `symsrv-ini`,
`using-symstore` (404). `pingme.txt` and the compressed-name rule stay `unconfirmed` against Microsoft's pages for symkit.

## 14. Hyper-V boot and Packet Monitor pages (`hyperv`, `pktmon`)

`hyperv` is six pages: `hyperv-generation` (Generation 1 versus 2), `hyperv-create-vm`, `hyperv-set-vmfirmware` (boot
order), `hyperv-add-vmnetworkadapter` (`-IsLegacy`, the Generation 1 PXE adapter), `hyperv-set-vmbios` and
`hyperv-architecture`. `pktmon` is five: `pktmon` (the overview), `pktmon-command`, `pktmon-start`,
`pktmon-filter-add` and `pktmon-etl2pcap`. They were asked for to settle how a Hyper-V virtual machine boots from the
network; the question has no page of its own (§4). They fetch with `msdocs fetch --family hyperv --family pktmon`.
