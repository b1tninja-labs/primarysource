# primarysource plan

Written 2026-11-12. The evidence behind this plan is six read-only inventories of the existing libraries and of the
Docker MCP Toolkit, made the same day; they are summarised here, not repeated.

## 1. Why this exists

Six libraries give agents citable context:
- `rfclib`: the RFC series.
- `itulib`: ITU-T recommendations.
- `zimlore`: Kiwix ZIM archives.
- `nistlib`: NIST publications.
- `usblib`: USB-IF specifications.
- `cvelib`: CVE records merged with the kernel CNA, KEV and EPSS. It is in `D:\code\cvelib`, with no commits yet,
  and was added on 2026-11-12 (see §8).

Measured:

- `rfclib`, `itulib`, `zimlore` and `cvelib` each wrote their own ref grammar, token-budgeted pager, citation
  builder and error-with-a-hint type. All four define `CHARS_PER_TOKEN = 4` separately.
- `nistlib` and `usblib` are one skeleton copied twice. With package names normalised, 10 of their 11 shared
  modules differ by 0 to 17 lines, and the splitter (`ingest/extract.py`) has already drifted 223 lines apart.
  Both re-read and tokenise the whole corpus on every query (1.97 s measured on nistlib). Neither has a ref string
  or paging.
- All six serve MCP over stdio only, so every client starts its own process. Eight `rfclib` processes on one
  SQLite file preceded a corrupted database (cause not established). rfclib PR #1 (branch
  `claude/shared-mcp-http-5bcf0e`, not merged) is the first exit from stdio-only.

`primarysource` is the part none of them should own alone.

## 2. What it is

Two things at once:

1. **The one package for every collection** (§5.8): model, ref grammar, pager, citation skeleton, index,
   readers, MCP scaffolding and base classes in the core, with each library moved in as a collection
   subpackage behind an optional extra. A collection is a source registry plus the corpus-specific parsers,
   citation string and status vocabulary.
2. **A tool in its own right**: point it at a folder of documents and search, read and cite them from a CLI or
   over MCP, with no library written for that folder.

## 3. Layers, and where each comes from

| Layer | State | Best existing source |
|---|---|---|
| Errors with a hint | built | zimlore `errors.py` (two audiences: `hint` for the CLI, `tool_hint` for MCP, `user_command` when a human must act), itulib `mcp._fail`, cvelib `errors.py` |
| Document, section, declared unit, span hash | built | rfclib `blocks`, zimlore `Document`, rfclib `query.span_hash` |
| Token budget and pager | built | rfclib `views.py`, itulib `index.page`, zimlore `service.read`, cvelib `service._page` |
| Ref grammar | built | rfclib `_REF`, itulib `parse_ref`, zimlore `refs.py`, cvelib `service._REF` (`CVE-YYYY-N§section¶n`) |
| Result text with fixed footer | built | rfclib's text results; fields from itulib and zimlore's JSON |
| Home resolution, atomic write | built | rfclib `config.py`, `fsutil.py` |
| Bulk lock | planned | rfclib `fsutil.bulk_lock` |
| Settings: network mode and read-only mode | planned | rfclib `config.py`: `RFCLIB_NETWORK` (auto, on-demand, offline) with `require_network`; `RFCLIB_READONLY` in rfclib PR #1 |
| Pinned, digest-verified fetch and manifest | planned | itulib `sources.py` + `corpus.py` (digests pinned in code), zimlore `catalog.py` (`.part` resume under an `O_EXCL` lock, verified, then `os.replace`), cvelib `sync.py` (ETag, `.part`, disk reserve). nistlib and usblib record a digest on first fetch and pin none |
| Readers | planned | section 4 |
| Segmenters | planned | usblib numbered-heading splitter, itulib bookmark walker, rfclib `txtseg`, zimlore HTML headings |
| FTS5 index (BM25), schema version, read-only query open, write transaction, atomic rebuild | planned | rfclib `search.py`/`lexical.py`, itulib `fts_query` and relaxed matching, cvelib `store.py`. Read-only open: cvelib `store.py` (`mode=ro`, WAL, `busy_timeout`) and rfclib PR #1 (`open_db(read_only=True)`). Write transaction: rfclib PR #1 (`BEGIN IMMEDIATE` in `index_doc`, which fixed a chunk-id race between concurrent writers). Schema version: itulib's `SCHEMA` refuses a mismatched index; cvelib writes a version and never reads it; rfclib's migrations are ad hoc. Atomic rebuild exists nowhere |
| Embeddings and hybrid ranking | **not in the core** (§5.7) | stays rfclib's own `[semantic]` extra (`embed.py`, `hybrid.py`) |
| Citation skeleton, status, subjects | planned | rfclib `cite.py`, `doc_relations`, `subjects.py`; nistlib `status.py` |
| CLI | planned | |
| MCP server, stdio and http from one switch | planned | rfclib PR #1: `rfclib mcp --transport http` (stateless streamable HTTP, JSON responses, `/mcp` on port 8765), `--host` with a DNS-rebinding allow-list for a non-loopback host, `/healthz`, `--read-only`. The lazy `MCPServer` import, exit 2 without the extra, and the stdio runner are nearly identical in itulib, zimlore and cvelib |
| Packaging for serving | planned | rfclib PR #1: two-stage Dockerfile (uid 10001, `/data` volume, HEALTHCHECK on `/healthz`), GHCR push, MCP Registry `server.json` with a PyPI package and an OCI package |
| Test kit | planned | a fixture-corpus builder (rfclib `conftest`, cvelib `conftest`, zimlore `zimfixture.py`), the licence tripwire (itulib and zimlore `test_license.py`), the ROADMAP row gate (`zimlore/tests/test_roadmap_rows.py`) |

## 4. Readers

All readers stream; none extracts an archive to disk.

| Format | Met in | Start from |
|---|---|---|
| Plain text with page furniture | RFC `.txt` | rfclib `txtseg.py` |
| RFCXML | RFC | rfclib `rfcxml.py` |
| HTML | RFC html, ZIM articles, catalogue pages | zimlore `markdown.py` |
| PDF | ITU, USB-IF, NIST | itulib (`pypdf`), nistlib/usblib (`pdftotext`) |
| OSCAL XML | NIST | nistlib `oscal.py` (stays in nistlib; the generic XML walk moves) |
| ZIP of PDFs | USB-IF | usblib `acquire.py` |
| JSON | RFC errata | stays in rfclib |

RTF and DOCX were not met in any inventory. They are reader slots, not commitments.

**PDF backends.** `pypdf` first: pure Python, gives bookmarks, no system package. `pdftotext` is an optional
backend for layout-heavy documents. The owner has said needs were found elsewhere for `pypdfium2` and PyMuPDF;
they are later backends, added when a document needs more than `pypdf` gives (tables, layout, rendering), each as
its own extra. Before PyMuPDF is added, read its licence: it is not Apache-2.0, and this package is. (Not verified here.)
Backends give different text, so the backend name and version are part of an index's source hash.

## 5. Decisions already made

1. **Tool results are text**, with `cite:`, `status:`, `unit:`, `span:`, `next:`, `relaxed:`, `defaulted:`, `confidence:`, `partial:`, `warning:` footer lines
   in that order (`primarysource/render.py`). `status:` is, for a collection that reads a git repository at a ref the reader names (`qemuspecs`, `pkgdocs.runtime`), the repository, the ref and the full commit the result was read at (a branch says it is a moving ref resolved when imported); otherwise it is the document's status on a `cite` of a document that is not final (superseded, draft, withdrawn), with a `warning:` saying so; a final document adds neither. `defaulted: true` says the reply used the collection's default edition because the caller named none (itu, whose tools default to X.690). `partial:` names the sources a multi-source answer could not consult or
   found stale (one line, gaps joined by ` | `), so an absence is read with its limit; the cve collection uses it
   and a collection with one source never does. The passage dominates the tokens and JSON escapes every newline in it; `rfclib`,
   the only published library, already returns text. Structured content can be added later without breaking text
   readers. Measured on 2026-11-13; the figures are in item 9.
2. **`¶n` keeps its per-library unit, and the unit is declared** (`primarysource/model.py::Unit`). RFCs have real
   paragraphs; an extracted PDF clause has only sentences. The section is the durable address.
3. **Own repository.** `rfclib`'s repository is private and `itulib`'s is public; a public library cannot depend
   on a private one. With §5.8 this repository becomes the home of every collection, so it must be public, and
   rfclib's code becomes public when it moves in. That is already true of its published PyPI sdist.
4. **A collection is the unit of storage and naming**: one database and one tool-name prefix. Since §5.8, one
   server process or container may serve several collections.
5. **Serving shape**: one long-lived HTTP server per library under `docker compose` on loopback. The Docker MCP
   Toolkit's gateway starts a container per server per client session (or per call), so it does not give one
   shared process; it can front these servers later.
6. **Corpus placement**: RFC text may go in an image layer (terms the project quotes); NIST text may, for
   NIST-authored works with NIST's credit line, once nistlib records authorship; ITU, USB-IF and ZIM content go on
   volumes.
7. **Keyword search only.** The core's index is FTS5 ranked by BM25, with column weights and a rank hook per
   collection. The core has no embeddings or vector store, and no shared server depends on one. This was the
   owner's instruction on 2026-11-12. rfclib's hybrid ranking stays rfclib's own optional extra, and its CI
   already checks that it degrades to keyword search without that extra.
8. **One package, collections as optional extras** (owner's decision, 2026-11-12, chosen over one repository
   holding separate distributions). The libraries move into this package and stop being separate projects:

   | Collection | Subpackage | Extra | Tool prefix |
   |---|---|---|---|
   | RFC series | `primarysource.rfc` | `[rfc]` | `rfc_` (the `rfclib mcp` command keeps the bare names, item 12) |
   | ITU-T | `primarysource.itu` | `[itu]` (`pypdf`) | `itu_` |
   | NIST | `primarysource.nist` | `[nist]` | `nist_` |
   | USB-IF | `primarysource.usb` | `[usb]` | `usb_` |
   | Kiwix ZIM | `primarysource.zim` | `[zim]` (`libzim`) | `zim_` |
   | CVE | `primarysource.cve` | `[cve]` | `cve_` |

   Shared extras: `[mcp]` for the server and `[all]` for everything. Rules that follow from this:
   - **The core never imports a collection.** A collection registers itself (name, tool prefix, unit, ref
     pattern, builders), and the CLI and the MCP server serve whichever collections are named or installed:
     `primarysource mcp --collection nist --collection usb`. A collection whose extra is missing fails with a
     `LibError` that names `pip install "primarysource[<name>]"`, never with an `ImportError`. The registry is
     `primarysource/registry.py`. It reads the built-in table and the `primarysource.collections` entry-point
     group the same way, so a collection whose licence or release cadence must differ can ship as its own
     package that depends on `primarysource` and registers itself. A built-in always wins a name clash.
   - **One process can serve several collections**, each with its own database and its own tool prefix. §5.4
     still holds: a collection is the unit of storage and naming. Serving more than one is now a flag instead of
     another container.
   - **An extra adds dependencies only.** Every collection's code ships in every wheel, so the package has one
     version and one licence: Apache-2.0 since 2026-11-13 (PORTFOLIO.md §9 item 15). The libraries that move in
     are the owner's original work and are relicensed by moving in; `NOTICE` says so.
   - **Each move brings the library's tests with it, and its commit names the source commit.** History stays
     in the old repository and is not imported. A `git subtree add` would publish a private repository's
     whole history, including files that never move here, inside this public one. rfclib moved on 2026-11-12
     from rfclib PR #1's head, `b6d0cf1`, which includes the HTTP transport. The old repository is archived
     once the move is complete, with a README that points here. `rfclib` stays published on PyPI as a thin distribution that depends on `primarysource[rfc]`
     and keeps the `rfclib` command, so that nobody's configuration breaks.
   - **Subpackage with its own semantics, or plain collection.** A publisher gets a subpackage with its own
     code only where status, edition or errata semantics need it: RFC, ITU and NIST. Every other source is a
     plain collection, declared by a manifest (licence, placement as image layer or volume, pinned source and
     digest) and read by the core's readers. Planned plain collections:
     - `posix`: IEEE 1003.1-2024, the same text as The Open Group Base Specifications Issue 8. Free HTML,
       downloaded by the user, digest-pinned, on a volume.
     - `ieee802`: from IEEE's free-access programme, as PDFs.
     IEEE 754, 1588 and 1284 are paid and out of reach. The research is in the side-session notes,
     `roadmap-F-reference/ieeelib.md`.
   - **Tracked metadata moves; corpus text never does.** Catalogues, `sources.toml` and digests are package
     data. Fetched text lives under the home directory, per collection (`$PRIMARYSOURCE_HOME/<collection>/`).
     The old `<LIB>_HOME`/`<LIB>_DATA` variables are read as fallbacks for one release.

Items 9 to 13 were decided on 2026-11-13 by the agent the owner told to "research and decide". Each settles a
question that §7 had left open, and the owner can overrule any of them by writing the change into this section.

9. **Text results, confirmed by measurement.**
   - Method: the same passages in three shapes:
     - `render()` text with its footer;
     - compact JSON (`separators=(",", ":")`, `ensure_ascii=False`), as itulib, zimlore and cvelib send it;
     - `json.dumps` defaults.
   - Samples, each capped at one 2000-token page and read from the owner's local corpora:
     - 400 RFC sections from wrapped `.txt`;
     - 400 RFCXML sections as `[§x¶n]` paragraphs;
     - 300 code and artwork blocks;
     - 400 ITU clauses.
   - Tokens were counted with `tiktoken`'s `o200k_base`. It stands in for Claude's tokenizer, which needs an API
     key, so the percentages carry over better than the absolute counts.
   - Results:

     | Sample | Compact JSON | Default JSON | Median extra tokens per read (compact, default) |
     |---|---|---|---|
     | RFC `.txt` sections | +3.0% | +6.9% | +7, +22 |
     | RFCXML paragraphs | +4.0% | +13.7% | +18, +68 |
     | Code and artwork | +7.0% | +11.0% | +8, +16 |
     | ITU clauses | +2.2% | +9.6% | +3, +18 |

   - The gap is small: escaping costs a few percent, not the large share the original argument implied. Text wins
     on three counts:
     - It is never the more expensive shape.
     - Code and artwork, the passages an agent copies verbatim, suffer most from escaping.
     - The MCP SDK, if a tool returns structured output, sends the JSON twice: once as text content and once as
       `structuredContent` (`mcp` 2.3, `func_metadata.convert_result`).
   - So tools register with `structured_output=False` and return `render()` text. A list result (search hits,
     outline rows) is text too, one hit per line, with the same footer.
10. **One error contract.**
    - A failure raises `LibError(message, hint)`. The MCP scaffold turns it into the SDK's `ToolError`, which
      becomes an `isError: true` result whose text is fixed lines in a fixed order:
      - `error: <message>`;
      - `hint: <what to call next>`;
      - `action: <command a human must run>`, only when a human must act.
    - In the CLI the same error prints `hint` as a command and exits 2.
    - Reasons for `isError`:
      - It is the protocol's own failure signal, and clients count and display it.
      - An `error` object returned as an ordinary result reads as success to everything except the model.
      - The SDK already logs a `ToolError`'s message at info level and an unexpected exception with its
        traceback (`mcpserver/server.py::_handle_call_tool`).
    - zimlore's two audiences survive as `hint` (tool names, for MCP) and `action` (for a human). Its
      `tool_hint`/`hint` split becomes those two fields.
    - **An empty result is never an error.** A search that matches nothing returns text saying so. Missing,
      stale and partial corpora remain errors that name the fix.
11. **One cursor convention.** The footer's `next:` value is always exactly what to pass back:
    - for a read, a ref string that `read` accepts;
    - for a list (search, outline, browse, grep), `start=<n>`, a 0-based offset given to the same tool's `start`
      argument.
    itulib's 1-based ¶ `start` for reads and zimlore's integer read cursor move to ref strings when they adopt the
    pager.
12. **Prefixed tool names everywhere, with bare names kept for the old commands.**
    - `primarysource mcp` always names a collection's tools `<prefix>_<tool>` (`rfc_search`, `nist_read`),
      because one process may serve several collections and two `search` tools cannot share it.
    - The thin `rfclib` distribution's `rfclib mcp` serves the `rfc` collection alone and keeps the bare names
      (`search`, `read`, ...). Clients already namespace them (`mcp__rfclib__search`), and existing configurations
      keep working. The same compatibility applies to nistlib's and usblib's old commands for one release.
    - No published interface is renamed.
13. **Optional extras and the self-sufficiency rule.** The owner delegated this ("if it makes sense to have
    [extras] you're free to organize the repos/projects that way", `PORTFOLIO.md` §9 item 14). An extra is allowed
    when three conditions all hold:
    - (a) the core and every other collection import, run and pass their tests without it;
    - (b) a shared server that answers from an existing index needs nothing beyond the standard library and
      `[mcp]`;
    - (c) the need it fills is named, with the project that could own it.

    Applied to each dependency:
    - **`mcp`**: allowed as the serving extra. It implements the wire protocol. Owning a second implementation is
      a project of its own and is not justified while one SDK serves every collection.
    - **`pypdf`**: allowed as an ingest-time extra for `itu`, `ieee`, `bbf` and `ecma`, and never imported when
      serving. The need is recorded as a candidate support library, a PDF text and outline reader, citing
      ISO 32000. It is not registered yet. `pdfcraft` in the workspace is unrelated (a Rust graphics project).
      Until that reader exists, the backend name and version go into each index's source hash (§4).
    - **`libzim`**: allowed for the `zim` collection alone. It is GPL-3.0-or-later, as `zimlore/PLAN.md` §5
      already records. Owning a ZIM reader against the openZIM format description is the replacement path, not
      started.

## 6. Adoption order

Since §5.8, "adoption" means moving the library in as a collection subpackage, not depending on this package
from outside. The order below stands.

0. **Before any adoption**:
   - commit this repository (done 2026-11-12);
   - merge rfclib PR #1, so that the HTTP transport, read-only open and write transaction are lifted from code
     that already serves rather than written twice.
1. `nistlib` and `usblib` together, because they are unpublished, have the least to lose and the most to gain:
   - the shared skeleton in place of the copy;
   - an FTS5 index in place of the per-query scan;
   - a ref string, token paging and one home.
2. `cvelib`, before its first commit if its author agrees. It already has the hardened open and the FTS5 shape,
   and it is the source for `cl.index_readonly_open`. **Done 2026-11-13:** moved in as `primarysource.cve` from its
   uncommitted tree, then put on the core contract (ROADMAP `cl.adopt_cvelib`, section 4a).
3. `itulib`:
   - pager, ref grammar and error type;
   - read-only open and atomic rebuild;
   - an atomic fetch (its `corpus.py` writes a PDF in place);
   - a digest check that runs when the file changes, not on every open.
4. `zimlore`: pager, ref grammar, error type and transport only. Its search stays libzim, and its download code
   moves *into* the core as the pinned fetch.
5. `rfclib` last, once `primarysource` is on PyPI: it is the published one, and its checkout has work in progress.

Each library's rows for its own step are in its ROADMAP:
- `nistlibrary/ROADMAP.md` §4;
- `usblibrary/ROADMAP.md` §4;
- `itulibrary/ROADMAP.md` §6;
- `zimlore/ROADMAP.md` §10.

rfclib has no matrix, so its items are in `PORTFOLIO.md` §9 item 13:
- lift `fsutil`, the settings, `open_db`'s read-only path and the `views` pager;
- replace the ad hoc migrations with `PRAGMA user_version`;
- add a `relaxed` flag to keyword search.

## 7. Open

- The name passed the PyPI check on 2026-11-12 (`projecthub shells names --index`: free on both signals, no live
  one-keystroke neighbour in 936,266 names). GitHub and off-PyPI brand collisions were not checked.
- Not in `PORTFOLIO.md`. Proposed: an untiered reference-library entry, like `rfclib`, `itulib` and `zimlore`.
  `nistlib`, `usblib` and `cvelib` are not registered either. `PORTFOLIO.md` §9 item 13 puts the registration
  to the maintainer.
- **Decided 2026-11-13; see §5 items 9 to 13:**
  - result shape: text, measured;
  - error contract: `isError` with `error:`, `hint:` and `action:` lines;
  - cursor: `next:` is exactly what to pass back;
  - tool names: prefixed in `primarysource mcp`, bare in `rfclib mcp`;
  - extras under the self-sufficiency rule.
  Implementing them is the `cl.mcp_error_contract`, `cl.next_is_a_ref` and `cl.tool_prefix` rows.
- **Licence: decided 2026-11-13.** primarysource is Apache-2.0 (PORTFOLIO.md §9 item 15, confirmed by the
  owner), like ctspy, asn1core and pgpenv. nistlib and usblib were already Apache-2.0. rfclib, itulib and zimlore
  are the owner's own work and come in under Apache-2.0 too; `rfclib` on PyPI keeps its MIT releases.
- First commit made on 2026-11-12. There is no GitHub remote yet. The repository must be public, or
  public-compatible, because itulib is public and will depend on it.

## 8. Review, 2026-11-12

A second read-only pass measured all six libraries against this plan. Its report is in the side-session notes
for the rfclib shared-server work. The pass also checked rfclib PR #1. It corrected the following:

- `cvelib` was missing.
- §1 said seven of the nistlib/usblib modules matched. The count is ten of eleven.
- `cl.index_readonly_open` said "in no library today". cvelib opens `mode=ro` already, and rfclib PR #1 adds
  the same.
- Embeddings were planned as an optional extra. They are now outside the core (§5.7).
- `cl.mcp_http` pointed at work in progress. It now names rfclib PR #1.

It also added:
- the settings, write-transaction, schema-version, packaging and test-kit layers;
- `cvelib` in the adoption order;
- the open contract questions in §7.

The code and tests were not touched, and the plan's other decisions stand.
