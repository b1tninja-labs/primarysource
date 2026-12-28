# Sources you fetch yourself: `primarysource manual`

Some publishers' terms or robots rules do not let a script collect their files for you, and some say nothing
about it. For those, no collection, test or agent fetches anything. `primarysource manual` is the owner's own
tool: you run it, after reading the publisher's terms, and it keeps the file beside a record of what arrived.

## 1. The two ways in

| Mode | When | What you run |
|---|---|---|
| `fetch` | The host's robots.txt and the publisher's terms leave a plain fetch open | `primarysource manual fetch NAME` |
| `by-hand` | A script is barred or the terms are unread | `primarysource manual add NAME FILE` after saving it in a browser, or `primarysource manual fetch NAME --url ADDRESS` |

`primarysource manual list` shows every source, its mode and whether anything is stored; `manual show NAME` gives
the publisher's page, the reason it is manual, and the exact next command.

## 2. What the fetch does

1. Refuses unless `PRIMARYSOURCE_MANUAL_<NAME>_ACCEPT_TERMS` is set to a yes (`docs/terms-gate.md`). The variable
   is your assertion that you read the terms. No agent, script or test may set it for you.
2. Reads the host's robots.txt first and refuses a path it disallows, with the rule's host and path in the error.
   Matching follows RFC 9309: the longest rule wins, Allow wins a tie, `*` and a final `$` are patterns, the group
   named for `primarysource-importer` beats `*`, and no robots.txt (a 4xx) leaves everything open. A 5xx or no
   answer is an error, not permission.
3. Honours `Crawl-delay` when it is longer than the default one request per second, sends the importer's
   User-Agent, fetches over https from the files' own host only, follows no redirect (robots.txt was read for the
   address you gave, so a redirect is an error that asks for the final address), refuses a dot segment in the path,
   matches the path and query as percent-encoded octets, and stops at 64 MiB a file. Every file is checked against
   robots.txt before the first is fetched. A `fetch` source takes `--url` addresses on its own hosts only.
4. Writes `<home>/manual/<name>/<file>` through a temporary file, and records size, sha256, URL and time in
   `manifest.json` there. A second fetch that returns different bytes says so.

`<home>` is `$PRIMARYSOURCE_MANUAL_HOME`, else `$PRIMARYSOURCE_HOME/manual`, else the per-user data directory. The
network switches (`PRIMARYSOURCE_NETWORK=offline`, `PRIMARYSOURCE_READONLY`) apply. The PDF is never put in the
repository.

A by-hand source is fetched only from an address you give with `--url`; this tool never guesses one. That is your
call, since the fetch is the same request your browser would make: robots.txt is still checked and still refuses,
and the terms variable is still required, but the publisher's own terms (UPnP's bar automatic devices, for one)
are yours to weigh. The tool does not claim they allow it.

## 3. What `add` does

Copies the file you saved into the same folder under its own name and records its size and sha256 with the note
`by hand`. It checks nothing about what the file is: `primarysource identify FILE` says which collection knows a PDF.

## 4. Sources listed now (2026-12-16)

Reasons are from the terms research in `docs/source-gaps.md` and are not legal advice; a source stays `by-hand`
until its terms have been read and found to allow a script.

| Name | Mode | Why |
|---|---|---|
| `ecma424` | fetch | robots.txt asks only for a crawl delay; the terms were not read, so the variable is yours to weigh |
| `upnp_arch` | by-hand | terms of use bar a robot or automatic device; the legal notice prohibits copying |
| `pcsc` | by-hand | the legal page withholds reproduction without written consent |
| `sec` | by-hand | no licence text on the site; terms inside the PDFs unread |
| `c706` | by-hand | the front matter withholds storage in a retrieval system without permission; the `c706` collection is the better home for it (`primarysource c706 fetch c706 --url <address> --yes`, then `primarysource c706 import`), since the front-matter question is the owner's decision under `PRIMARYSOURCE_C706_ACCEPT_TERMS` |
| `linux_abi` | by-hand | no licence file; GitLab's robots.txt disallows raw file paths |

None has a collection that reads it yet; the report says so. Adding a source is a `Source` entry in
`primarysource/manual.py` with the page, the reason, and for `fetch` the file URLs. The supply-chain set in
`supplychain-proposal-2026-12-16.md` (SPDX, in-toto, SLSA, DSSE, OCI, Sigstore) is not entered: it is about 140 files
and needs a pinned manifest first.
