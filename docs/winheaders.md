# winheaders: Windows SDK and WDK headers, and where the WebAuthn API header belongs

Recorded 2026-12-20. Asked for by two sessions that lacked the text: `hyperward` (MS-RDPEWA passkey passthrough needs the
Windows WebAuthn API: `webauthn.h`) and `hvworker` (a user-mode VMM reading Windows kernel and Hyper-V interfaces from
decompilation alone). Measured before designing: **the collection already exists**, `sdkheaders`
(`docs/sdkheaders.md`, 2026-12-13). It parses an installed SDK's headers into declarations by name, behind the terms
gate. So this note does not add a second collection. It decides placement, records terms, and lists what was added to
`sdkheaders`. Nothing was downloaded or contacted while writing it.

## 1. Classification

| Question | Answer, and what it rests on |
|---|---|
| Is WebAuthn the standard served? | Yes. `w3c` serves `webauthn-1`, `webauthn-2` and `webauthn-3` (Recommendation, 2026-08-25; `w3c_docs` says a newer level, `webauthn-4`, exists and is not what `webauthn-3` points to). `fido` serves CTAP 2.1, 2.2, 2.3 (current) and the 2.3.1 working draft. Read through `w3c_docs` and `fido_docs` on 2026-12-20. |
| Where does Microsoft's `webauthn.h` belong? | **`sdkheaders`**, as a header of a pinned Windows SDK (or of `microsoft/webauthn`, mirrored at its branch tip, §7). It is a C API declaration, an implementation of the W3C and FIDO text, not a specification of either. `webauthn.h`, `webauthnplugin.h` and `pluginauthenticator.h` (the plugin-authenticator COM interfaces) all sit in `Include\<ver>\um` of the owner's installed SDK 10.0.26100.0 (measured: 76,998 / 24,673 / 15,227 bytes). |
| Cross-references | One line each in `docs/w3c.md` and `docs/fido.md` pointing at `sdkheaders:webauthn.h` (added). The reader does not link automatically: a header's constants (`WEBAUTHN_*`) are named by Microsoft and cross-reference nothing in the standards. |
| Considered and rejected | (a) A new `winhdr` collection: duplicates `sdkheaders`, which already has the parser, store, index, MCP tools and the gate. (b) Putting the header in `msdocs`: that collection is Learn prose read as markdown; a header is C and wants declaration refs. (c) Putting it in `w3c`/`fido`: those collections hold standards by a body that publishes them, and a vendor header would blur "what the standard says" with "what one platform exposes". (d) Answering from memory: forbidden by `AGENTS.md`. |

The questions hyperward asked (does the API take a caller-supplied client data hash or only `clientDataJSON`, does it
return raw authData and attestation bytes, how are cancellation and the user-verifying-platform-authenticator check
called) are **answered by reading the header**, not by this note. They are one import away: see §5.

### msdocs: the three Learn topics

`msdocs search WebAuthn` finds one hit, `certutil§-deletehellocontainer`; the WebAuthn API page, the Azure Virtual
Desktop WebAuthn redirection page and the Remote Desktop Session Host device-redirection policy page are not in the
catalogue. They belong in `msdocs`: they are Learn prose, the collection's existing kind, with its existing terms (§3
of `docs/msdocs.md`: a private local copy, no text in the repository). Cost: a new page family in
`primarysource/msdocs/catalogue.py` (a list of ids and addresses, as `platform_pages.py` does for `whp`), tests with
invented text, one request per page two seconds apart, and the owner's yes for the fetch. **The exact page addresses
were not looked up** (that is a request); the next session that has the owner's yes should list them from Learn's own
table of contents first. `openspecs` already serves MS-RDPEWA's own text.

## 2. Sources and terms

| Source | What it holds | Pin | Terms, as read | Status |
|---|---|---|---|---|
| The owner's installed Windows SDK (`C:\Program Files (x86)\Windows Kits\10\Include\10.0.26100.0`, measured present; no `km`, so no WDK) | every `um`, `shared`, `ucrt` header, incl. the three WebAuthn ones above | the version folder; per-file and manifest sha256 recorded by `import` | `Licenses\10.0.26100.0\sdk_license.rtf`, read 2026-12-20 (text identical to the `10.0.28000.0` licence in the same folder): the SDK may be installed and used "to design, develop and test your programs that run on a Microsoft operating system"; the "Distributable Code" is limited to object code listed in REDIST.TXT files, so **headers are not redistributable**; the restrictions include "publish the software for others to copy" and making more copies than the agreement specifies. | **No network.** Needs only `PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS`, which only the owner sets. |
| `microsoft/webauthn` on GitHub (`webauthn.h` at a chosen commit) | the header and its version history | **commit `ef82c157125a0490e05f6ea82a7adb1b8e1bad08`** (master, 2026-06-18), manifest sha256 `7489ec5e255163a5c0d6493e23b6e305d5113c678a9e77b1b63da1835b825a99` over `webauthn.h` and `LICENSE` | **MIT**, "Copyright (c) Microsoft Corporation" (its `LICENSE` at that commit, read 2026-12-20): use, copy, modify, publish, distribute allowed with the notice kept. | that commit and digest record the first run; the mirror now follows the tip (§7.4). The raw-HTTP `ms-webauthn` row in `remote.py` stays unpinned and unused. |
| NuGet `Microsoft.Windows.SDK.CPP` | the SDK headers as a package (a zip) | none: no version chosen | **not read.** The package's `.nuspec` names its licence; read it from the downloaded package. Do not assume it equals the SDK licence above. | `nuget-sdk-cpp`, unpinned. |
| NuGet `Microsoft.Windows.WDK.x64` | WDK headers (`km`, `shared`, `um`) | none | **not read**; the WDK has its own licence. None of the WDK is installed here. | `nuget-wdk`, unpinned. |

Placement for every row: **volume**, a local corpus never shipped, no header text in this repository or an image, tests
use invented headers. Editions to pin: for the SDK, the installed `10.0.26100.0` (the only one with headers on this
machine); `microsoft/webauthn` is followed at its tip (`--commit` holds one revision to compare with the
SDK's `WEBAUTHN_API_CURRENT_VERSION`); for a WDK, the one matching 26100. Whether a NuGet or GitHub copy may be kept is the licence
text's answer, which has to be read from the fetched file before the second fetch of anything.

## 3. Refs

Unchanged from `sdkheaders` (the task suggested `winsdk:`; the existing prefix is kept so that nothing breaks):

`sdkheaders:webauthn.h§WEBAUTHN_CREDENTIAL_ATTESTATION`, `sdkheaders:webauthn.h@10.0.26100.0§WebAuthNAuthenticatorMakeCredential`,
a bare symbol (`WEBAUTHN_CLIENT_DATA`), a line range (`webauthn.h:120-140`), `§Name~2` for the other side of an `#if`.
Search covers declaration text and the comment above it.

**New in this change** (a read, under the header's own lines, as `fields:`, `returns:`, `parameters:` notes):

- a struct or union lists its fields: type, name, array bounds, bit width, annotations; a nested aggregate is
  flattened into its fields as `Name.field`; a field that cannot be split is listed as `(unparsed)`;
- a function or function typedef gives its return type and parameters, with SAL annotations (`_In_`, `_Outptr_...`)
  set aside, a variadic `...` kept, and `void` read as none;
- the footer's `confidence:` says these notes are this package's reading, and the `span:` hash covers header text only;
- `not interpreted:` names the annotation and linkage macros (`WINAPI`, `*_API`, `DECLSPEC_*`) and the macro names in
  array bounds or bit widths whose value was not computed.

The file hash and manifest digest were already recorded per import (`files.sha256`, `install.json` `manifest_sha256`).

## 4. What the parser does not resolve

Not a compiler, unchanged: nothing is preprocessed and both sides of an `#if` are read (each declaration shows its
`under:` conditions); a macro-built declaration is missed or misnamed; C++ is read only as far as it looks like C; no
struct size, offset or packing is computed (a `#pragma pack` is not applied); an array bound written as a macro is shown
as written and named under `not interpreted:`; a function-pointer field is kept as its declarator text; a documentation
comment is the comment lines directly above the declaration (one blank line allowed) and is shown with it, not parsed
into prose.

## 5. Fetcher and what is needed from the owner

`primarysource sdkheaders sources` lists the sources and pins and contacts nobody. `primarysource sdkheaders fetch ID`
requests `robots.txt` and then **HEAD only**, printing the URL, the status and the size, and downloads nothing.
`--yes` downloads, one request a second, https and the source's own hosts only, a redirect elsewhere refused. An
unpinned source also needs `--first`, which records its size and sha256 in `pins.json` in the collection's home;
later fetches must match or are discarded. A refusal (403, login, robots) stops the command; no other route is tried.
`import-archive FILE --label V --prefix DIR` reads headers out of a `.nupkg` or `.zip` without unpacking it, refusing a
member whose path climbs out (`..`, absolute, drive).

Not done: the URL of each source still has a `<commit>` or `<version>` placeholder, so `fetch` refuses them. Choosing
them needs the owner's yes for the listing request. Not run: a full import of the real SDK (the gate).

**What the owner does, in order of cost:**

1. **Nothing is fetched and nothing needs fetching for `webauthn.h`:** set `PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS=1`
   yourself and run `primarysource sdkheaders import "C:\Program Files (x86)\Windows Kits\10\Include\10.0.26100.0" --only webauthn*.h --only pluginauthenticator.h`
   (three files, about 117 KB, no request).
2. `microsoft/webauthn` is mirrored (`mirror ms-webauthn-git --yes`, §7.4). `nuget-sdk-cpp` and `nuget-wdk` still have
   no version; once their addresses are final each sizes itself with a HEAD request on your yes. The packages are large.
3. To see the new tools in other sessions, the primarysource MCP server must run this branch: install it
   (`pip install -e .` from this worktree, or merge the branch and reinstall) and restart the server. The tool names
   are `sdkheaders_read`, `_search`, `_outline`, `_cite`, `_docs` and the new `_xref`; the structure notes appear in `_read`.

## 6. Measured on the installed SDK, 2026-12-20 (parse in memory, nothing stored, the gate untouched)

`um` and `shared` of 10.0.26100.0: 1,756 headers, 427,877 declarations, 14 s, no exception, no field or parameter
left `(unparsed)`. A structure under `#if` now lists the fields of both sides, each with its conditions; a nested
anonymous aggregate is flattened as `<union>.<struct>.Name`; a COM interface lists its pure virtual methods; an IDL
`[default]` on its own is not a field. The extras `sdkheaders-sdk`, `sdkheaders-wdk` and `sdkheaders-webauthn` name the
sources (standard library only).

## 7. The git mirror of microsoft/webauthn (built 2026-12-20, not yet run)

(Run since: §7.1 to §7.3 record the runs; §7.4 is the current behaviour.)

`primarysource sdkheaders mirror ms-webauthn-git [--commit SHA] [--path FILE]... [--yes] [--import]`, the extra
`pip install "primarysource[sdkheaders-webauthn]"` (`aiogit`, MIT). Without `--yes` it prints the plan and contacts
nobody. With `--yes`: one `ls-remote` of `https://github.com/microsoft/webauthn.git` turns the branch (`master`: a
HEAD request on `raw.githubusercontent.com` answered 404 for `main` and 200 for `master/webauthn.h`, 56,077 bytes,
2026-12-20) into a full commit, unless `--commit` is given; then the two `aiogit` requests the Multiboot collection uses
(the commit with no blobs, then every file, or only those named with `--path`). Every object is checked against its own id and the commit against
the one asked for; a redirect to another host is refused. The git protocol has no HEAD, so the size is bounded, not
previewed: 4 MiB in all, 2 MiB a file. Files land in `<home>/git/ms-webauthn-git/<commit>/`, the manifest sha256 in
`gitpins.json`, and a later fetch of the same commit must match it. `import <folder> --label ms-webauthn-git-<commit12>`
then reads them like any header. Like the other git collections, this does not read `robots.txt`: smart-HTTP is the
protocol's own endpoint, not a crawl. The repository's licence is MIT (read from the first mirror, §7.1).

### 7.1 First run, 2026-12-20 (owner's yes: github.com/microsoft/webauthn, `webauthn.h` and `LICENSE`)

`ls-remote` gave `master` = `ef82c157125a0490e05f6ea82a7adb1b8e1bad08`; a trees-only fetch listed the root (`.gitignore`,
`LICENSE`, `README.md`, `SECURITY.md`, `pluginauthenticator.h`, `pluginauthenticator.idl`, `webauthn.h`,
`webauthnplugin.h`); the two approved files came to 56,077 and 1,162 bytes. The other three headers were not fetched
(not approved). Compared in memory with the installed SDK's `webauthn.h`: both define `WEBAUTHN_API_CURRENT_VERSION` as
`WEBAUTHN_API_VERSION_9`; the SDK copy declares 63 symbols the GitHub copy does not (23 functions, 13 structs, 13
typedefs, 12 macros, 2 enums), the ones listed are `EXPERIMENTAL_*` plugin-authenticator and CTAP-CBOR declarations, and
the GitHub copy has none the SDK lacks. So the SDK header is the superset; the GitHub copy is the stable subset with a
licence and a commit id. The files were written under a scratch home, not the owner's collection home; they were put
there later (§7.3).

### 7.2 The plugin headers, same commit (owner's yes, 2026-12-20) and a correction to §7.1

`webauthnplugin.h` (22,681 bytes, 69 declarations) and `pluginauthenticator.h` (8,593 bytes, 36) at `ef82c157`; manifest
sha256 `a478bc919da91cfdebb13c42eb042933fb4c9e5b2aba90eb296a25ec9a52435e` over those two paths (the digest is per path
set: `gitpins.json` keys are `<id>@<commit>:<paths>`). Compared by symbol name with the installed 26100 copies: the
GitHub commit has the plugin API **without the `EXPERIMENTAL_` prefix** (`WebAuthNPluginAddAuthenticator2`,
`WEBAUTHN_PLUGIN_USER_VERIFICATION_REQUEST_2`, ...), where the 26100 SDK has `EXPERIMENTAL_WebAuthNPluginAddAuthenticator2`
and so on, and the GitHub `pluginauthenticator.h` has 36 declarations to the SDK's 56 (the SDK's extra 20 are the
`EXPERIMENTAL_IPluginAuthenticator` interface). So §7.1's "the SDK header is the superset" holds for `webauthn.h` only
by name: the 63 `EXPERIMENTAL_*` symbols it has beyond the GitHub copy were renamed and moved into the GitHub
`webauthnplugin.h`. **The GitHub commit is the newer of the two for the plugin API; the installed SDK 10.0.26100.0 is
the older, `EXPERIMENTAL_` form.** Which one a given Windows build exports is a question about that build's DLL, not
about either header.

### 7.3 The whole repository (the owner's instruction, 2026-12-20: "mirror the entire repo, then access it via the mirror")

§7.1 and §7.2 read named files, which was narrower than asked. `ms-webauthn-git` now has no `paths`: `mirror ms-webauthn-git
--yes` reads **every file** of the pinned commit (the commit and its trees with no blobs, then all blobs in one request;
at most 400 files, 4 MiB in all, 2 MiB a file, depth 8), and `--path` is only for narrowing. Run 2026-12-20 against
`https://github.com/microsoft/webauthn.git` at `ef82c157125a0490e05f6ea82a7adb1b8e1bad08`: 8 files, 101,632 bytes
(`.gitignore` 5,582; `LICENSE` 1,162; `README.md` 1,728; `SECURITY.md` 2,757; `pluginauthenticator.h` 8,593;
`pluginauthenticator.idl` 3,052; `webauthn.h` 56,077; `webauthnplugin.h` 22,681); manifest sha256
`e57fce0edb5b2554a7fa431f1c7b5a5340f986514c4f6adddcf704c80bc2bc71`, which the catalogue carried until §7.4.
The mirror is at `D:\reference\sdkheaders\git\ms-webauthn-git\<commit>\`
(placed there from the verified scratch copy, no second request). Reading goes through it:
`primarysource sdkheaders import "<that folder>" --label ms-webauthn-git-ef82c157125a` (the terms variable is the owner's;
it is not set on this machine). The three headers import; the `.idl` and the Markdown stay in the mirror as files.

### 7.4 Following the tip: no pin to manage (the owner's instruction, 2026-12-20)

`primarysource sdkheaders mirror ms-webauthn-git --yes [--import]` always works from the **newest** commit of the
branch: one `ls-remote`, and if that revision is already in `git/ms-webauthn-git/<commit>/` nothing else is requested
(`already mirrored`); otherwise the whole repository is fetched into a folder of its own, so older revisions stay.
`current.json` beside them names the revision mirrored last (with `--commit`, that one), its date and the one before it, and the command prints
`was <previous>` when the tip moved. Nothing has to be named or imported by hand: `--import` reads the mirrored revision as
version `ms-webauthn-git-<commit12>` and `docs` shows `at revision <full commit>` on it, so every read says which
revision it came from. The per-revision digest in `gitpins.json` is an internal check (a revision mirrored twice, or
`--commit` for a held one, must give the same bytes); the catalogue no longer carries one, and the owner never types it.
`--commit SHA` mirrors one named revision for that run; a run without it follows the tip again. A held
folder is checked against its digest before it is reused, and replaced if it no longer matches. A `--path` run has its own
folder. A file name that could leave the folder, or two names differing only in case, stops the mirror. The `--import` step is still behind the
terms variable, which is the owner's.

## 8. Index and search work, 2026-12-20 (second session; parse and index in memory, the gate untouched)

Measured on `um` and `shared` of the installed 10.0.26100.0 with the collection's own functions into **in-memory**
SQLite databases. Nothing was written to disk, no header text left the process, and `PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS`
was not set by this session.

| Measure | Value |
|---|---|
| Headers / bytes | 1,798 (`header_files`, the folders' subfolders included; the first probe counted 1,756) / 119 MB |
| Declarations | 430,580: 299,193 macros, 33,172 functions, 25,251 typedefs, 23,834 structs, 22,252 variables, 9,599 GUIDs, 8,594 COM interfaces, 8,296 enums, 389 unions; 66,734 enumerators |
| Parse | 7.7 s; reading the fields, parameters and methods of 90,000 declarations: 10.5 s, no exception; 212,865 fields, 109,834 parameters, 48,662 interface methods |
| Whole store in memory (files, decls, names, members, uses) | 29 s, 477 MB (the header text is 119 MB of it) |
| Rows | names 524,687; members 371,361; uses 622,143 |
| Search index (FTS5, core `index.py`) | 226 MB without the identifier words, **275 MB with them (+22%)**; 20 s to build |

What is **new** (code in `primarysource/sdkheaders/`, tests in `tests/test_sdkheaders_search.py`):

- **Identifier words.** `pbClientDataJSON`, `dwVersion` and `WEBAUTHN_CLIENT_DATA` are split into words (a leading
  `pb`/`dw`/`cb`/`pwsz`... is dropped when something follows it). A section's title carries the words of its name; a
  last block, `words: ...`, carries the words of its name and of every field, parameter and method. It is in the
  index only: `read` and `cite` never show it, and a search snippet may. `client data json` now finds
  `WEBAUTHN_CLIENT_DATA` first; before, a camel-case field name was one opaque token.
- **Field, parameter and method names are looked up exactly.** `search cbSize` lists each declaration with a field,
  parameter or method of that name and its type, after any declaration of that name and before the text hits. A
  name that is only a field is not a ref: `read sdkheaders:cbSize` still says it is not declared.
- **`sdkheaders xref NAME`** (and the MCP tool `sdkheaders_xref`): where the name is declared, how many fields,
  parameters and methods carry it, and which declarations mention it in a type or (for a macro) in a body, grouped
  by header. A declaration's other names (`PWEBAUTHN_...` pointer typedefs, the `_TAG`) are searched too. It reads
  type text; it does not preprocess.
- **`#pragma pack` is reported, not applied.** A struct, union or typedef under `#pragma pack(push, N)` or between
  `<pshpackN.h>` and `<poppack.h>` shows `packing: ...` with the line of the directive, and the footer says it is not
  applied. No structure size or field offset is computed anywhere: that needs the type sizes of every `typedef`
  chain, the target's data model, alignment attributes and `#if` evaluation, which is a compiler's work.
- **An older import still reads.** A database written before the `members` and `uses` tables exists searches without
  them, `xref` says to import again, and the next import creates them.

Still unresolved: both sides of every `#if` are read; macro-generated declarations are missed (69% of what is
declared is a macro, and a macro that builds a declaration is not expanded); C++ is read as far as it looks like C;
`uses` is a textual reading of types, so a use through a macro or a `decltype` is missed; an array bound written as a
macro is not evaluated (so no size); a bitfield layout is not computed; the index repeats the header text (the file
table and the index body are two copies, about 120 MB each here), and the core `index.py` offers no content-less
mode, so reducing that is a change to the shared core, not made here.
A real import with the index, and so a search over the real index, still waits for the owner's variable. The three
`webauthn` headers were not looked at beyond the parse.

The projecthub question (a shell for header parsing) is answered in `docs/sdkheaders-shell.md`.
