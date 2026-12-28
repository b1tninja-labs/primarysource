# The terms-acknowledgement gate

Recorded 2026-11-15. The gate is used by the `gm`, `can`, `sae`, `ieee802`, `sdkheaders` and `unicode` collections (`unicode`
through `CorpusSpec.terms`, which gates its import, every read and the index rebuild; `docs/unicode.md`), and the variable
also gates `elf`, `dwarf`, `msos` and `msdocs` fetches (`msdocs` only for the Authenticode document, whose licence asks
for permission) (those collections' docs), `dmtf`'s import, `datasets`' terms and the unlicensed trees of `sysvabi`
(section 7) and the downloads of `uefi`, `bluetooth`, `itur` and `openspecs` (section 8).
It is meant for `autosar` later. The code is `primarysource/terms.py`; the tests are `tests/test_terms.py` and the
gate tests in `tests/test_gm.py` and `tests/test_can.py`.

## 1. What it is, and what it is not

A collection that holds a publisher's files serves their text. Whether the owner may do that is the owner's reading
of the publisher's terms. This package cannot check it and does not try:

- **The gate records the owner's assertion. It does not check anyone's licence.** It does not read the publisher's
  terms, does not know whether the owner's copy was lawfully obtained and does not decide what the terms allow.
- Setting the variable is a statement by the person who sets it, not by this package or by whoever installed it.
  No agent, script or test may set a real collection's variable for the owner's files. The tests set it with
  `monkeypatch`, on invented PDFs only.
- No publisher's terms text is shipped here. The collections do not quote the terms; they point the owner at them.

## 2. The variable

Per collection: `PRIMARYSOURCE_<NAME>_ACCEPT_TERMS` (`PRIMARYSOURCE_GM_ACCEPT_TERMS`,
`PRIMARYSOURCE_CAN_ACCEPT_TERMS`). One line stands in for all of them: the general `PRIMARYSOURCE_ACCEPT_TERMS`,
set to a yes, answers every collection whose own variable is unset or blank — the owner's "just do it" of
2026-12-27. The per-collection variable still rules first, so a `0` on one collection's variable vetoes the global
for that publisher alone; a per-collection `1` overrides a declined global. The general variable is read by
`terms.accepted` only; the refusal, the record and the elicitation all name the collection's own variable, and
`install.json` records only the per-collection ones, so what was accepted stays checkable per publisher.

The same assertion can be made for one run on the command line: `primarysource <collection> <command> ...
--accept-terms` (`primarysource can import --accept-terms`, `primarysource elf fetch --accept-terms`). It is
what the variable would say for that collection and no other, it lasts until the command ends, and it writes
nothing, so a later read, or the MCP server, still needs the variable (or the owner's answer to the server's
question). Without a collection named first there is nothing for the flag to apply to; the variable remains the
way to accept for good.

| Value | Meaning |
|---|---|
| `1`, `true`, `yes` (any case) | The owner has read the publisher's terms for the files in this collection's home and accepts them |
| unset, blank, `0`, `false`, `no`, `off` | Not accepted |
| anything else | An error: `PRIMARYSOURCE_GM_ACCEPT_TERMS='maybe' is not a yes or a no`, as `settings.py` does for the network variable. A typo is never read as a quiet "no" |

## 3. What it gates

- **Import.** `primarysource <name> import`, `import_file` and `import_folder` refuse without it. The CLI checks
  before the home folder or its lock exists, so a refused command creates nothing.
- **Every read.** `read`, `outline`, `search`, `cite`, `docs`, the `index` rebuild and the five MCP tools refuse
  without it. (`ieee802_docs` is the exception: it lists no document text.)
- **A recorded acknowledgement.** An import with the variable set writes into the collection's `install.json`:

  ```json
  "terms_acknowledgement": {
    "variable": "PRIMARYSOURCE_GM_ACCEPT_TERMS",
    "documents": {"17OBDG01-hybrid": "2026-11-15T14:03:22+00:00"}
  }
  ```

  The time is UTC (`datetime.UTC`). Records merge across imports: a document already recorded keeps its first
  timestamp, a new one gets the time of its own import.
- **Serving needs both.** Serving a document needs the variable *and* a recorded acknowledgement for that document.
  An `install.json` or index built outside the gated import, with the variable set, is still refused: the error
  names the document and the import that records one. A search needs a record for every document in the index, so
  one unrecorded document blocks the search of the others rather than being answered silently. An index therefore
  never exists without a recorded assertion.

The refusal is a `LibError`: the message names the variable and the home folder; the hint says to read the
publisher's terms and, if the owner accepts them, to set the variable. A terms URL appears in the hint only when the
collection passes one that was read and checked. `Terms(url=None)` is the default, and both `gm` and `can` pass
`None`: GM's and Bosch's terms pages were not verified, so the error does not point at one.

**`msdocs` is the exception to all of this.** Its variable gates only the fetch of the one document whose own licence asks
for permission, the Authenticode file (`docs/msdocs.md` §10). It records no acknowledgement and gates no read.

## 3b. Where the variables live: the checkout's `.env`

The variables are the owner's assertion, so no agent sets them. In practice they are set once, by the owner, in
the main checkout's `.env` (`D:/code/primarysource/.env`, gitignored), next to `PRIMARYSOURCE_HOME` and the
account credentials (`ISO_EMAIL`/`ISO_PASSWORD`, `IEC_EMAIL`/`IEC_PASSWORD`, `IEEE_EMAIL`/`IEEE_PASSWORD`, the
last two added 2026-12-14 from the owner's HAR capture, migrated out of the HAR itself so the HAR can be deleted).
`primarysource/envfile.py` reads that file — a worktree falls back to the main checkout's `.env` — and the CLI
loads it at start (`load_env`), so a stdio MCP server started by a client has the same values.

As of 2026-12-14 the `.env` sets: `PRIMARYSOURCE_IEEE802_ACCEPT_TERMS=1` (accepted 2026-12-05),
`PRIMARYSOURCE_SAE_ACCEPT_TERMS=1`, `PRIMARYSOURCE_DMTF_ACCEPT_TERMS=1` (2026-12-10),
`PRIMARYSOURCE_DATASETS_ACCEPT_TERMS=1` (NIST), `PRIMARYSOURCE_SYSVABI_ACCEPT_TERMS=1` (2026-12-06), and the
`PRIMARYSOURCE_HOME` / `PRIMARYSOURCE_VIN_HOME` variables. **An agent that meets a terms refusal for a collection
whose variable is not yet in the `.env` should ask the owner, not set it** (§1). `scripts/_which_gated.py` lists
every gated collection and which variables the `.env` sets.

## 4. Why `iso` is not behind it

The `iso` collection exists, has users, and is described in `docs/iso.md` on a different footing: the owner bought
the PDFs and ISO's own pages describe them as single-user copies. Adding the gate would change behaviour for those
users, because their next `iso search` would refuse until they set a new variable, and their existing `install.json`
has no acknowledgement record, so serving would also refuse. That is a decision for the owner, not a side effect of
adding two collections.

How `iso` could opt in later: give `primarysource/iso/` a `terms.Terms("iso", "ISO")` and call
`terms.require_served` at the top of `library.load`, `library.search` and `library.docs`, and
`terms.require_accepted` and `terms.record_acceptance` in `importer.import_file`. Existing installs would then need
one re-import to record the acknowledgement, and `docs/iso.md` would say so. `iso` could also be rebuilt on
`primarysource/localpdf/` (the gm and can volume) with its designation logic as the spec's naming function; that is
a larger change and is not proposed here.

## 5. Candidate: `autosar`

AUTOSAR's published standards (for example the SOME/IP protocol specification) are public downloads from
autosar.org. AUTOSAR's own copyright and licence terms were not read for this work, so nothing is recorded about what
they allow, and no code exists. If an `autosar` collection is built it would use this gate
(`PRIMARYSOURCE_AUTOSAR_ACCEPT_TERMS`) and, if the owner fetches the files themselves, the local-PDF volume's import.
`ROADMAP.md` carries it as `col.autosar`, status `[ ]`.

## 6. Optional elicitation (2026-12-15)

The variable stays the way to accept, and it needs no prompt. Where the MCP client supports elicitation, the servers built by `localpdf.server.build_server`
(`can`, `sae`, `dmtf`) also serve `<prefix>accept_terms` (`can_accept_terms`): it asks the owner once, through the
client, whether they accept the publisher's terms, and a yes (`terms.ask`) accepts them for the rest of that server process
(`terms.grant`). It is never written to `install.json`, the environment or a file, and a no, a cancel, a client without
elicitation or any error answers "not accepted" and leaves the refusal as it was. So it is optional twice over: nothing needs
it, and nothing breaks without it. It is a separate tool, not a prompt inside `read`, because every collection's `read` and
`cite` tool is a plain synchronous function that takes a loose ref (`tests/test_refs_loose_tools.py`).

- **Not wired yet.** `gm`, `ieee802`, `sysvabi`, `datasets`, and the fetch gate of `tcg` and `card` (a CLI command with no MCP client to ask).
- **A no is not prompted over.** With `..._ACCEPT_TERMS=0` the prompt is never shown (`--accept-terms` still accepts for its one run), and `accept_terms` is not annotated read-only.
- **What the fetch gate does not cover.** It stops this package's own request. A file the owner supplies (`--file`, or `drop/`) is
  imported without the variable, as for every `restricted` source: supplying it is taken as the owner having downloaded it,
  which nothing checks.
- **What it does not replace.** Serving still needs a recorded acknowledgement for each document (section 3), written by the
  gated import, which is a CLI command. A yes records nothing, so a collection whose import was never run with the variable
  set still refuses.
- Tests: `tests/test_terms.py` (a yes, a no, a client without elicitation, and the tool being served), on a fake context and on the SDK's in-memory client.
- **Protocol mode.** Elicitation is a request the server sends to the client, so it needs a stateful session: it works over
  stdio and the SDK's `legacy` mode (what `tests/test_terms.py::test_a_real_client_is_asked_through_the_server_and_a_yes_serves_the_session`
  runs). In the SDK's stateless `2026-07-28` mode there is no back-channel, the ask fails, and the tool answers "not accepted".

## 7. A fetch gate for some trees of a pkgdocs collection (2026-12-16)

A collection built on `pkgdocs` can name the trees whose text states no licence, or one that needs accepting
(`Spec.gated_trees`, with `Spec.publisher` for the error). Fetching one of them needs the owner's
`PRIMARYSOURCE_<NAME>_ACCEPT_TERMS`; the other trees of the same collection are fetched without it, the way every
other `import` works. `sysvabi` is the first: `gabi` (all rights reserved), `x86-64` and `i386` (no licence stated for
their text) are gated; `riscv` (CC-BY-4.0) and `arm` (CC-BY-SA-4.0) are not.

- `primarysource sysvabi import` with the variable unset fetches `riscv` and `arm`, fetches nothing else and says on
  stderr which trees it left out and which variable to set. With it set, it fetches all five.
- `import --tree x86-64` (or `gabi`, `i386`) without it is refused before any request, with the same error as the
  other gated collections.
- This is a fetch gate only, like `elf` and `dwarf`: it records nothing in `install.json` and does not gate reads, so a
  copy fetched before the gate existed keeps working.
- `openssh` (2026-12-19) gates every tree the same way: the `PROTOCOL*` files state no licence (`docs/openssh.md` section 3).
- `uefi`, `bluetooth`, `itur`, `msdocs` and `openspecs` were listed here as not gated; section 8 gates `uefi`, `bluetooth`, `itur` and
  `openspecs`. `msdocs` is gated for its Authenticode document only (`docs/msdocs.md` §10), by its own code.

## 8. A fetch gate on a collection's download commands (2026-12-16)

`terms.FETCH_GATES` names the collections whose publishers' terms withhold the right to redistribute their files and
the commands of each that download them. `primarysource <collection> <command>` checks the table before the
collection's own command line runs, so a refused download makes no request and creates nothing. The variable is
`PRIMARYSOURCE_<NAME>_ACCEPT_TERMS`, as everywhere else in this document.

| collection | commands that need it | not gated |
|---|---|---|
| `uefi` | `fetch`, `sync` | `index`, `docs`, `outline`, `read`, `search`, `cite` |
| `bluetooth` | `catalogue`, `fetch` (not `--dry-run`) | `list`, `index` |
| `itur` | `fetch` | `list`, `index`, `verify` |
| `openspecs` | `fetch`, `sync` | `index`, `clean`, `repair`, `docs`, `outline`, `read`, `search`, `cite` |

- It is a fetch gate only, like `elf` and `dwarf` and `sysvabi`: nothing is recorded in `install.json` and reads are not
  gated, so what is already imported keeps being served. Without the variable, an owner who wants a fresh copy is told
  which variable to set; with it, the download proceeds as before.
- No agent sets the variable (section 1). The `.env` of the owner gets these four lines only from the owner:
  `PRIMARYSOURCE_UEFI_ACCEPT_TERMS`, `PRIMARYSOURCE_BLUETOOTH_ACCEPT_TERMS`, `PRIMARYSOURCE_ITUR_ACCEPT_TERMS` and
  `PRIMARYSOURCE_OPENSPECS_ACCEPT_TERMS`.
- A collection joins the table by adding a `FetchGate`; one whose own code already calls `Terms(...)` (`gm`, `can`,
  `sae`, `ieee802`, `dmtf`, `tcg`, `elf`, `dwarf`, `msos`) or `Spec.gated_trees` (`sysvabi`) does not need to.

