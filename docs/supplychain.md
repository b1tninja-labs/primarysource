# supplychain: software supply-chain specifications

`supplychain` serves the specifications that describe what software is made of and how that is attested: SPDX (3.0
model, 3.0 narrative, 2.3), the in-toto attestation framework, SLSA, DSSE, the OCI image format, the Sigstore
architecture documents and, since 2026-12-19, The Update Framework (TUF) specification. They cross-reference one another (in-toto statements carry SPDX and SLSA predicates, DSSE
wraps in-toto, a Sigstore bundle carries DSSE, OCI carries attestations), so one search across them answers what the
sibling projects keep marking "not read". It is built on `pkgdocs` (`docs/pkgdocs.md`).

Install: `pip install "primarysource[supplychain,mcp]"` (the extra adds nothing). Home:
`$PRIMARYSOURCE_SUPPLYCHAIN_HOME`, else `$PRIMARYSOURCE_HOME/supplychain`. Import: `primarysource supplychain import`
(146 requests and one archive, one per second; see section 6). Serve: `primarysource mcp --collection supplychain`.
Tools: `supplychain_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`, `_skipped`.

**State: built, not imported.** The catalogue (every pin and file list) was read from the GitHub API on 2026-12-16;
no specification file or archive has been downloaded, and no test touches the network. Nothing in this repository
holds specification text: the tests use invented Markdown.

## 1. Trees, pins and licences

Each tree is one repository at one full commit. Every file is pinned by path, size and git blob sha1 in
`primarysource/supplychain/data.py` (generated, 431 files, 1,567,997 bytes). Pins are release tags except `sigstore`,
whose repository has no tag.

| Tree | Repository | Pin | Files | Bytes | Fetch | Licence (evidence) |
|---|---|---|---|---|---|---|
| `spdx3` | spdx/spdx-3-model | tag `3.0.1`, `a745f63e8643d5ae0f0851fcfa6836085308f80b` (2024-12-12) | 285 | 280,100 | one codeload archive | Community-Spec-1.0 (`License.md`) |
| `spdx3-narr` | spdx/spdx-spec | tag `3.0.1` (annotated), `61a649da8ca27924ac1ca8d2a061cb228839b24c` (2024-12-17) | 16 | 120,316 | raw, per file | Community-Spec-1.0 and CC-BY-3.0 (`docs/front/copyright.md`) |
| `spdx2` | spdx/spdx-spec | tag `v2.3.1`, `6f2cb47d13db19b12c23885573b22ef32ec1ada5` (2026-10-05) | 28 | 321,687 | raw | CC-BY-3.0 (`chapters/index.md`) |
| `intoto` | in-toto/attestation | tag `v1.2.0`, `df02077bf97218a8860a5c534eff1f1381f56984` (2026-03-18) | 39 | 173,478 | raw | Apache-2.0 (`LICENSE`) |
| `slsa` | slsa-framework/slsa | tag `v1.2`, `19e4e2f005f871270c4f555fc47afecfb37f3efe` (2025-11-24) | 27 | 298,425 | raw | Community-Spec-1.0 and Apache-2.0 (`README.md`, `LICENSE.md`) |
| `dsse` | secure-systems-lab/dsse | tag `v1.0.2`, `440901313676fedd0e31f16125c302b0df81e006` (2024-05-28) | 6 | 32,175 | raw | Apache-2.0 (`LICENSE`) |
| `oci-image` | opencontainers/image-spec | tag `v1.1.1`, `147f9c13cedb47a0c4d9a11a222961073d585877` (2025-02-24) | 21 | 131,266 | raw | Apache-2.0 (`README.md`, `LICENSE`) |
| `sigstore` | sigstore/architecture-docs | branch `main`, `82f7d950a04ee4430ba536383efe957e806c0fd0` (2026-10-12); no tags exist | 6 | 117,459 | raw | Community-Spec-1.0 (`governance/4._License.md`) |
| `tuf` | theupdateframework/specification | tag `v1.0.37` (lightweight), `d4cb70582ba507b9265672792c0fc8a5f390b851` (2026-10-08) | 3 | 93,091 | raw | Community-Spec-1.0 (`governance/04-license.md`, `LICENSE.md`) |

What each tree holds: `spdx3` every `.md` under `model/`, `serialization/` and `docs/` (one page per class, property
and vocabulary) plus `README.md`, `License.md`, `CHANGELOG.md`; `spdx3-narr` `docs/**.md`; `spdx2` the chapters
(without the licence list and the CC-BY text) and `schemas/spdx-schema.json`; `intoto` `spec/` (v1, v0.1.0 and the
predicates), `docs/*.md`, `README.md` and `LICENSE`; `slsa` `docs/spec/v1.2/*.md` and `LICENSE.md`; `dsse` the
protocol, envelope and background pages, `envelope.proto`, `README.md`, `LICENSE`; `oci-image` the specification
pages, `schema/*.json` and `LICENSE`; `sigstore` the client, Fulcio, Rekor and Rekor v2 specifications, the
algorithm registry and the governance licence; `tuf` the specification `tuf-spec.md` (not the repository's
`historical/tuf-spec.0.9.txt`, workflows, scripts or governance prose) with `LICENSE.md` and `governance/04-license.md`.

The `tuf` licence was read on 2026-12-19 at the pinned commit: `governance/04-license.md` says specifications in the
repository are subject to the Community Specification License 1.0 (and sample code to Apache-2.0, the Community
Specification License prevailing in a conflict); `README.rst` points to `LICENSE.md`, whose blob sha1 is the one of
spdx-3-model's `License.md` (title "Community Specification License 1.0", section 1.2 the attribution condition).
The tag `v1.0.37` is the version `tufverify` and `mirrortrust` cite. The credit is `The Update Framework
Specification, version 1.0.37, the TUF Working Group (...); retrieved from
github.com/theupdateframework/specification at v1.0.37 (d4cb70582ba5)`.

There is no generator script in the repository: `data.py` is written from `gh api repos/<o>/<r>/git/ref/tags/<tag>` (the
commit) and `gh api "repos/<o>/<r>/git/trees/<commit>?recursive=1"` (path, size and sha of each kept blob), one tuple
per file sorted by path; the `tuf` block was appended that way and no earlier block was touched.

**Placement is `layer`**: every licence above allows a private copy and redistribution on conditions this collection
meets. Those conditions are the point of the per-tree credit:

- The Community Specification License 1.0 (section 1.2) makes attribution to the Working Group a condition of any
  derivative work: at minimum the material's name, version number and the source it was retrieved from. A stored,
  reduced and indexed copy is a derivative. The credit is `<material>, <holder>; retrieved from github.com/<repo> at
  <label> (<commit>)`, and it is in the `cite:` footer of every read and outline, in `supplychain_cite`, in each
  document's metadata and in `supplychain_status`.
- CC-BY-3.0 (SPDX 2.3, and the older parts of the SPDX 3.0 narrative) likewise requires attribution; `spdx2`'s
  `chapters/index.md` adds "all other rights are expressly reserved", so the text is for reading, not for re-licensing.
- The Apache-2.0 trees carry their `LICENSE` with them (it is a document in the tree) and a notice-only credit.

## 2. Checks made on 2026-12-16 against the research note

The proposal this was built from (`supplychain-proposal-2026-12-16.md`) was re-checked with `gh api` before pinning:
every tag resolves to the commit it names, the dates match, and with the selection rules of section 1 the file counts
and byte sums match its section 9 for `spdx3`, `spdx2`, `slsa`, `oci-image` and `sigstore` exactly. The
differences:

- **`spdx3-narr`'s pin.** The proposal pins the `support/3.0` branch (17 files, 114,849 bytes) on the ground that
  spdx-spec has no 3.0.1 tag. It has one (annotated, tagged 2024-12-17), so the tree is pinned there: 16 files,
  120,316 bytes, regenerated from the tag's git tree.

- **`dsse`'s licence.** The proposal reads Community Specification License 1.0 from `governance/04-license.md`. That
  file does not exist at `v1.0.2` (the tag's tree has `LICENSE`, the Apache-2.0 text, and no `governance/`); it was
  added to `master` on 2026-07-01. The pinned text is therefore recorded as Apache-2.0, `LICENSE` is added to the
  tree (6 files, 32,175 bytes, not 5 and 20,818), and the note that master has since adopted the CSL is kept in
  `supplychain_status`.
- **`intoto`'s `LICENSE`** (559 bytes, the Apache-2.0 notice, the repository's only licence statement) is added as a
  file (39 files, 173,478 bytes, not 38 and 172,919): a layer that redistributes the tree should carry it.
- A first selection by path pattern also matched `spdx2`'s `chapters/creative-commons-attribution-license-3.0-unported.md`
  and `oci-image`'s `EMERITUS.md` and `HACKING.md`; the proposal's counts exclude them and so do the pins.

Not re-checked: the robots.txt reading of section 2 of the proposal (no request was made to those hosts), the
CycloneDX, Sigstore-protobuf, OCI-distribution and Ecma figures (deferred, section 7), and the later heads of each
repository.

## 3. Refs

`supplychain:<tree>/<path without .md>[@<commit>][§<section>][#<anchor>][¶<n>]`.

- `supplychain:intoto/spec/v1/statement§Fields` is a section by heading; `...§1.2` by its ordinal id.
- `supplychain:spdx3/model/Core/Classes/Element` is one SPDX 3 class page; `supplychain:slsa/docs/spec/v1.2/provenance`
  a SLSA page. A JSON schema, a `.proto` and a licence keep their suffix or name (`oci-image/schema/defs.json`,
  `dsse/envelope.proto`, `oci-image/LICENSE`) and are one section whose blocks are 40-line runs (code) or paragraphs
  (licence).
- Jekyll front matter (SLSA) is not a section; its `title:` names the document.
- `supplychain_docs('intoto/spec')` lists documents by id prefix.

## 4. How the fetch is made safe

`primarysource/supplychain/fetcher.py` is the only network code and uses `primarysource.fetch.Fetcher`:

- Hosts: `raw.githubusercontent.com` and `codeload.github.com`, https on the default port, no credentials. `github.com`
  itself is refused before a request, because its `robots.txt` disallows the `/archive/`, `/tarball/`, `/zipball/` and
  `/raw/` paths, and GitHub's own download hosts exist for this. One request per second; the collection's network
  settings (`PRIMARYSOURCE_NETWORK=offline`, `PRIMARYSOURCE_READONLY`) are honoured at each request.
- A raw file is requested with a ceiling of its pinned size; the body is then checked against the pinned size and git
  blob sha1 (`sha1("blob <n>\0" + bytes)`, what `git hash-object` prints). An archive is read as a stream in memory,
  only the listed members kept, nothing extracted to disk, each checked the same way, a missing one refused.
- Only after all of a tree's files verify are they packed and handed to the shared importer, which pins them by their
  manifest digest and records it in the edition (`files_sha256`), with `verified` and `pinned_files` and the tree's
  licence and credit. Any failure installs nothing.
- `--archive <file> --tree <name>` accepts a repository tarball downloaded by hand (a codeload tarball of the pinned
  commit) and applies the same check.

## 5. Measured

The `tuf` tree (D9) is pinned from the GitHub API only and has not been imported; the figures below are of the first
eight trees.

Nothing was imported, so there are no section or block counts, reader warnings or stored sizes yet
(ROADMAP `supplychain.first_import`). The tests (`tests/test_supplychain.py`, 30 tests) run over invented files and a
fake transport with the socket layer disabled.

## 6. What a first import downloads (for the owner to approve)

Nothing is requested until `primarysource supplychain import` is run. It makes:

| # | What | URL | Size |
|---|---|---|---|
| D1 | `spdx3`: spdx-3-model 3.0.1 archive, 285 files kept | `https://codeload.github.com/spdx/spdx-3-model/tar.gz/a745f63e8643d5ae0f0851fcfa6836085308f80b` | one tarball, estimated 0.4 MB (the tree is 1,598,639 bytes; ceiling 8 MB) |
| D2 | `spdx3-narr`: 16 files | `https://raw.githubusercontent.com/spdx/spdx-spec/61a649da8ca27924ac1ca8d2a061cb228839b24c/<path>` | 120,316 |
| D3 | `spdx2`: 28 files | `https://raw.githubusercontent.com/spdx/spdx-spec/6f2cb47d13db19b12c23885573b22ef32ec1ada5/<path>` | 321,687 |
| D4 | `intoto`: 39 files | `https://raw.githubusercontent.com/in-toto/attestation/df02077bf97218a8860a5c534eff1f1381f56984/<path>` | 173,478 |
| D5 | `slsa`: 27 files | `https://raw.githubusercontent.com/slsa-framework/slsa/19e4e2f005f871270c4f555fc47afecfb37f3efe/<path>` | 298,425 |
| D6 | `dsse`: 6 files | `https://raw.githubusercontent.com/secure-systems-lab/dsse/440901313676fedd0e31f16125c302b0df81e006/<path>` | 32,175 |
| D7 | `oci-image`: 21 files | `https://raw.githubusercontent.com/opencontainers/image-spec/147f9c13cedb47a0c4d9a11a222961073d585877/<path>` | 131,266 |
| D8 | `sigstore`: 6 files | `https://raw.githubusercontent.com/sigstore/architecture-docs/82f7d950a04ee4430ba536383efe957e806c0fd0/<path>` | 117,459 |
| D9 | `tuf`: 3 files (`tuf-spec.md`, `LICENSE.md`, `governance/04-license.md`) | `https://raw.githubusercontent.com/theupdateframework/specification/d4cb70582ba507b9265672792c0fc8a5f390b851/<path>` | 93,091 |

D2 to D9 are 146 files, 1,287,897 bytes, at one request per second about 2.5 minutes; D1 is one request. In all 147
requests and about 1.7 MB. D9 was added on 2026-12-19; D1 to D8 were approved and imported on 2026-12-17, so only D9 is
awaiting approval. `<path>` is each file's path in `data.py`. The exact list, without fetching:

    python -c "from primarysource.supplychain.catalogue import TREES; from primarysource.supplychain import fetcher as f; \
    [print(f.archive_url(i) if i.route == 'archive' else '\n'.join(f.raw_url(i, e.path) for e in i.files)) for i in TREES.values()]"

One tree at a time: `primarysource supplychain import --tree intoto`.

## 7. Not done

- **CycloneDX** 1.7.2 and 1.6 JSON schemas (`CycloneDX/specification`): the prose is in `description` fields of a
  JSON schema, which needs a schema reader this package does not have. attestkit already pins the 1.7 file.
- **Sigstore protobuf specs** (`sigstore/protobuf-specs` v0.5.2): needs a `.proto` reader (the normative bundle text
  is in the comments). `dsse/envelope.proto` and the OCI and SPDX JSON schemas are here only as 40-line blocks.
- **OCI distribution spec** (`opencontainers/distribution-spec` v1.1.1, 6 files): nothing cites it; one more tree if wanted.
- **ECMA-424** (the CycloneDX standard, 2nd edition, a PDF on ecma-international.org, one request per 10 seconds): a
  row for the `ecma` collection, not a git tree here.
- **Sigstore bundle prose** (`sigstore/docs`): its repository's `LICENSE` is a site template's and states nothing for
  the content, so it is left out. `pqc-design.md` and `sigstore-public-deployment-spec.md` of `architecture-docs`
  are left out of `sigstore`.
- SPDX 3.1 (a release candidate, `3.1-rc1`) and later branch heads are not tracked; a new edition is a new pin.
- Links between documents are not refs, and tables are one block each (the Markdown reader's rules).
