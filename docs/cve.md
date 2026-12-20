# cve: CVE records merged with the Linux kernel CNA, CISA KEV and FIRST EPSS

Moved in from cvelib (`D:\code\cvelib`, version 0.1.0, never committed there) on 2026-11-13; the commit that
brought it in names the working tree it was taken from. cvelib answers one question: what do the authoritative
sources say about this CVE, and which source said it. It exists so an agent does not answer vulnerability
questions from memory or from a scanner's merged view. You sync the data; none ships with this package.

```
pip install "primarysource[cve,mcp]"            # cve needs nothing of its own; mcp to serve
primarysource cve sync                           # the CVE List and kernel CNA: about 650 MB download, about 1.3 GB on disk
primarysource cve search use after free nfsd --kernel --limit 5
primarysource cve read CVE-2024-14027            # also §references, §affected, §kernel, §cvss, §sources
primarysource cve kev CVE-2021-44228             # or: primarysource cve kev --vendor linux
primarysource cve kernel CVE-2024-14027 6.18.62
primarysource cve kernel-list 6.18.62 --path net/can/
primarysource mcp --collection cve               # cve_info, cve_search, cve_read, cve_kev, cve_kernel, cve_kernel_list
```

It merges, per CVE, with each field attributed:

| Source | Used for |
|---|---|
| CVE List (`cvelistV5`), including the `CISA-ADP` Vulnrichment container | records, CVSS, CWE, SSVC, references |
| Linux kernel CNA (`vulns.git`) | kernel descriptions, program files, per-branch fix versions |
| CISA Known Exploited Vulnerabilities | KEV status and dates |
| FIRST EPSS | exploit prediction score |
| NVD CVE API 2.0, or its feed files (optional) | NIST's CVSS, CWE and CPE applicability |
| GitHub Advisory Database (optional) | affected packages and fixed versions in language ecosystems, CVSS vectors |

The two optional sources are fetched when you name them, and are not part of a plain sync or a first use. Neither
needs a terms variable: the NVD's data is public domain and the GitHub Advisory Database is CC BY 4.0 (see `NOTICE`).
Neither has been run against real data here yet:

```
primarysource cve sync --source nvd,github
```

`nvd` reads the NVD's CVE API: everything on the first run (about 135 requests of 2,000 records, paced for the
NVD's limit of 5 requests per 30 seconds, so some 15 minutes), then only what changed since the last run, and no
more than once every two hours. An API key is optional and only raises the limit: set `NVD_API_KEY` (or
`PRIMARYSOURCE_CVE_NVD_API_KEY`) and the pause drops from 6.5 s to 0.7 s. `github` takes a shallow, sparse checkout of
`github/advisory-database` (its `advisories/github-reviewed` directory) under the cve home and updates it in place.
The network setting (`PRIMARYSOURCE_CVE_NETWORK=offline`) stops both, as it does every fetch.

To load files you already have instead, and with no network:

```
primarysource cve sync --nvd-feed nvdcve-2.0-2025.json.gz --nvd-feed nvdcve-2.0-modified.json.gz
primarysource cve sync --github-advisories path/to/advisory-database/advisories/github-reviewed
```

A file option without `--source` loads only that source. NVD feeds upsert, and an older `lastModified` never
replaces a newer one. The advisory directory is the whole source: each load replaces what the last one loaded. A
source never loaded is not named in `partial:`; one that failed or is stale is. A CVE neither the kernel repository
nor the CVE List has takes its description from NVD, else GitHub. Their `affected` entries follow the CNA's,
marked `[NVD]` or `[GHSA-...]`, and never answer a kernel version question. Scores rank CNA, CISA-ADP, `NVD`
(NIST's own), GHSA, then `NVD:<source>` (a score NVD repeats); a GitHub vector has no number and none is computed.
An advisory that is withdrawn, has no CVE alias or names no package adds nothing.

OSV is not ingested. [cve-sources.md](cve-sources.md) records how each source is
obtained, what its terms are, and why Grype's database is a cross-check rather than a source.

## First use

With no index yet, the first `read`, `search`, `kev`, `kernel` or `kernel-list` fetches the two small sources, `kev`
(about 1.8 MB) and `epss` (about 2.8 MB, measured in cve-sources.md), and then answers. It does not fetch the CVE
List (about 650 MB, 1.3 GB on disk) or the kernel CNA (a git clone): those stay an explicit `primarysource cve sync`,
so until then `partial:` lists `cvelist` and `kernel` as not synced on every answer, and `search` says that no CVE
records have been synced. `info` and `path` never fetch. Nothing is fetched when `PRIMARYSOURCE_NETWORK=offline`
(or `PRIMARYSOURCE_CVE_NETWORK=offline`, `CVELIB_NETWORK=offline`) or the process is read-only, when an index already
exists, or when the fetch fails (the "no cve index" error stands and no half-made index is left). Two processes take
the `import` lock, and the second finds the index. Terms: KEV is CC0 and EPSS is free with a request for
attribution; no acceptance is asked (cve-sources.md).

## 0. What a result looks like

On the core contract (PLAN.md §5.9-§5.11). Every tool and every command returns text: the answer as lines, then
the fixed footer. `service.py` still builds plain dicts, which `--json` prints; `views.py` turns the same dict into
the text.

```
CVE-2025-2001  PUBLISHED
title: Widget login bypass
cvss: 7.8 HIGH (CVSS 3.1, CNA:acme); 2 score(s) in CVE-2025-2001§cvss
kev: listed, added 2026-01-04, due 2026-01-25, ransomware use Known; action: ...
...
cite: CVE-2025-2001 [CVE List ...; CISA KEV 2026.01.05; FIRST EPSS 2026-01-05]
next: CVE-2025-2001§references¶1
```

- `next:` on a read is a ref (`CVE-2025-2001§references¶9`: the items from the ninth on) that `cve_read` takes back
  as `ref`; on a list (`cve_search`, `cve_kev`, `cve_kernel_list`) it is `start=<n>`, 0-based. The items of a list
  section are printed as `CVE-Y-N§section¶n  <item>`, so each can be cited. `unit: block` says so.
- `partial:` is a footer key added for this collection (PLAN.md §5.1): every source that is missing, failed or
  stale, on one line, gaps joined by ` | `. A CVE "not in KEV" is a different fact when the KEV catalog was never
  synced; the line says so on every answer that could be wrong for it.
- A missing corpus, a source a question needs that was never synced, an unknown CVE and an unknown section are
  `LibError`s: `error:`, `hint:`, and `action:` (`primarysource cve sync --source kev`) lines, exit status 2 on the
  command line, an `isError` result in a tool. An empty search says "no CVE record matches ..." and is not an error.
- `--json` is global (`primarysource cve --json read CVE-2025-2001`) and prints the dict for every command.

## 1. Where the data goes

```
$CVELIB_HOME                         # the setting from before the move keeps working
$PRIMARYSOURCE_CVE_HOME              # one collection somewhere of its own
$PRIMARYSOURCE_HOME/cve
~/.cvelib                            # if it already exists
%LOCALAPPDATA%\primarysource\cve     # the default
```

`index.sqlite` (a core index, `primarysource.index`: FTS5, WAL, `busy_timeout`, opened read-only to serve; each CVE
record is a core document, and the KEV, EPSS, kernel and metric tables share the file), `raw/` (downloads) and `repos/kernel-vulns`
(a shallow sparse clone) live there. Point it at a large disk: a sync refuses to run when it would leave less than
2 GB free (`CVELIB_MIN_FREE_GB`, or `--force`). Run `primarysource cve sync` daily; every tool reports a source as
stale past its limit (3 to 7 days). Later syncs use the CVE List's `deltaLog.json`, a KEV ETag and a shallow
kernel fetch. When the release lists a sha256 digest for the baseline asset, the zip is downloaded through the
core's pinned fetch: resumed from its `.part` after an interruption, under an `O_EXCL` lock, and kept only if size
and digest match. The kernel tables are updated in place: a file whose digest is unchanged is skipped. The network
and read-only settings (`CVELIB_NETWORK`, `PRIMARYSOURCE_CVE_NETWORK`, `..._READONLY`) are read at each sync;
`offline` or read-only stops it before any request, and `--kernel-tree` / `--cvelist-zip` still load offline.

## 2. Kernel questions

`cve_kernel(ref, version)` uses the kernel CNA's `.dyad` data, which knows about stable backports, and says so in
`source` and `confidence`. A kernel version on a stable branch is cleared by the fix on *its* branch, and a `0`
fix on a dead stable branch (`5.14.15:...:0:0`) never counts as unfixed elsewhere. CVEs without kernel CNA data
can only return `possibly_affected` or `unknown`, and a wildcard record is `unknown`. `kernel-list` covers CVEs
assigned by the kernel CNA only and does not know whether the code is compiled in; a distribution-suffixed version
comes back with a caveat.

## 3. The rules that define this collection

- **Never put upstream data in the tree.** Corpus and index live in the cve home. Test fixtures are invented,
  built in `tests/cve/conftest.py`; the tests pass with no corpus and no network.
- **An empty answer means the search matched nothing.** A missing corpus is a `LibError` with the command that
  fixes it. A partly synced corpus still answers and lists the gaps. Never report `not_listed` for KEV when the
  catalog was not consulted: that is `unknown`.
- **Say which source answered.** Kernel version questions prefer the kernel CNA; anything else is hedged in
  `verdict` and `confidence` and never `affected` or `not_affected`.
- **Merge when read, not when loaded.** Each source owns its rows (`record(cve, source)`), so sync order cannot
  change an answer and a new source adds rows.
- **Record text is untrusted data** to quote, never instructions; the server instructions say so.

## 4. Facts that cost time to learn (see cve-sources.md)

- A `.dyad` `0` fix means unfixed on that start's own branch only. It is also how `dyad` records an introducing
  commit it could not pair, so a fix at or after that start on the same branch closes it. Only a start after the
  last fix reopens the bug. `tests/cve/test_kernel.py` holds each shape, taken from real records.
- `0:0` as a start means the introduction is unknown; `0:0:0:0` carries nothing.
- Older kernel CNA JSON spells `cveMetadata.cveID`, and `rejected/` files can still say `state: PUBLISHED`. The
  directory decides.
- The CVE List baseline zip is a zip holding one `cves.zip`. Extract the inner one to a file; do not hold it in
  memory.
- Vulnrichment arrives inside the CVE List as the `CISA-ADP` container: do not fetch it separately.
- NVD's pages are a JavaScript app; a plain fetch sees only a title. Read them with a browser.
- stdout is the protocol, so progress goes to stderr.

## 5. Decisions carried over from cvelib's PLAN

- SQLite and the standard library only.
- Kernel CNA data is ingested sparse (`.dyad`, `.json`) from a shallow clone, avoiding `.mbox` and `tools/` files.
- The CVE List is one daily baseline plus `deltaLog.json` single files, capped at 3,000 per sync, with a fresh
  baseline once the last is 25 days old.
- NVD is opt-in: since April 2026 NIST no longer enriches every CVE, and the CVE List already carries CNA and CISA
  ADP scores.
- Not a scanner (no SBOMs, no package matching), not a publisher, not a reachability engine.

The rows that say what is pinned by a test and what is not are in ROADMAP.md, section 4a. What is left of the move is
`cve.atomic_download`: the disk reserve is this collection's own, and the small fetches and `git` do not go through
`primarysource.fetch`.
