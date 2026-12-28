# Serving every collection with `mcp --collection auto`

Measured on 2026-12-05 against the real corpus in `D:/reference`, by driving the server over stdio with the `mcp`
Python SDK client (initialize, `tools/list`, `tools/call`). The driver script lives outside the repository.

## What to put in `~/.claude.json`

Point the server at the **main checkout**, never a worktree (the server prints a warning to stderr if it is started
from one, and a worktree has neither the owner's `.env` nor the shared collections):

```json
{
  "mcpServers": {
    "primarysource": {
      "type": "stdio",
      "command": "python",
      "args": ["-m", "primarysource.cli", "mcp", "--collection", "auto"],
      "cwd": "D:/code/primarysource",
      "env": {
        "PRIMARYSOURCE_HOME": "D:/reference",
        "RFCLIB_HOME": "D:/reference/rfc",
        "PYTHONIOENCODING": "utf-8"
      }
    }
  }
}
```

If `python` on the client's `PATH` is not the interpreter that has `primarysource[...]` installed, give its full
path in `command`. Startup takes 9 to 16 seconds (see below); if the client's connect timeout is shorter, raise it
(Claude Code: the `MCP_TIMEOUT` environment variable, in milliseconds).

## Findings

| Check | Result |
|---|---|
| Startup to `initialize` reply | 9 to 16 s (16.3 s cold, 9.1 to 11.1 s warm), on the 31 registered collections |
| Where the time goes | `autoserve.detect` loads every registered collection to find its home (about 2.3 s); building the 18 servers is about 4.5 s, of which the first (`bluetooth`, which imports `mcp`) is 1.4 s |
| stderr | one line, the worktree warning, and only when started from a worktree; nothing from the main checkout |
| `tools/list` | 108 tools for 18 served collections, plus `primarysource_collections` |
| Served | bluetooth, c2sp, can, chm, draft, ecma, fido, gm, iana, iso, itu, nist, openspecs, posix, rfc, sae, usb, w3c |
| Not served (no data under `D:/reference`) | bbf, cavp, cve, debpolicy, gitdocs, ieee802, kconfig, pep, pms, rpmdocs, usbids, zim |
| iana tools | `iana_cite`, `iana_list`, `iana_lookup(registry, value)`, `iana_read(ref, max_tokens)`, `iana_search(text, file, limit, start)` |
| `iana_lookup('dhcp-option', '93')` | `bootp-dhcp-parameters§options¶94`, Client System Architecture, RFC4578 |
| `iana_lookup('pxe-arch', '7')` | `dhcpv6-parameters§processor-architecture¶8`, value `0x00 0x07`, x64 UEFI |
| `iana_search('x64 UEFI')` | the `0x00 0x07` record first, then `0x00 0x10` (x64 uefi boot from http); 0.1 to 0.6 s |
| `iana_cite('dhcp-option#93')` | `cite:` line with the file's update date, and a `span:` hash |
| `primarysource_collections` | lists served and not-served collections with the reason for each, and the server's commit |
| `primarysource_reload` | added later, not part of this measurement: see below |
| `--exclude-collection itu --exclude-collection rfc` | 85 tools (108 minus the 14 itu and 9 rfc tools) |
| `--only-tools search,read,cite` | 54 tools: only tools with those unprefixed names, plus `primarysource_collections` |
| `--exclude-collection nosuch` | exits at startup with `error:` and a `hint:` listing the collections (the client sees "Connection closed"; the reason is on stderr) |

The parameter is `registry`, not `alias`, and `iana_search` takes `text`, not `query`; the tool schemas say so, and a
wrong name returns an ordinary tool error rather than crashing the server.

## Picking up new data and new code

A server decides what it serves when it starts. Two things change after that.

**New data** (a first import or fetch): call `primarysource_reload`. It scans the home folders again, adds the tools of
each collection that has data now, and announces `tools/list_changed`. It reports what it added and what is still not
served. It only adds:

- Nothing is removed or restarted. A collection whose data went away keeps its tools.
- `--exclude-collection`, `--only-tools`, `--bare-names` and `--read-only` apply as they did at start. With
  `--bare-names`, a newcomer whose tool names clash is left out and the report says so.
- It does not read `.env` again. A changed variable needs a reconnect.
- The server's `instructions` were sent at connect and keep their old text. A collection's prompts and resources are
  added but not announced; its HTTP routes, if it has any, wait for a reconnect.
- A server started without `auto` has no such tool.

**New code** (the checkout moved to another commit): reconnect the MCP server. `primarysource_collections` names the
commit the process started from and says `STALE` once the checkout's HEAD differs; `primarysource_reload` does not
load code. Uncommitted edits are not noticed. A package that is not in a git checkout of its own, or a machine without
git, reports the commit as unknown.

**The notification.** With the `mcp` library 2.3.0: over stdio, a handshake client is told `tools.listChanged` at
`initialize` and receives `notifications/tools/list_changed`; a 2026-07-28 client receives it on its
`subscriptions/listen` stream. `tests/test_reload.py::test_a_client_over_stdio_is_told_the_tool_list_changed` drives
both with the SDK's own client. Over `--transport http` the server is stateless, so only the `subscriptions/listen`
route exists, and no test drives it. **Whether the Claude desktop app (or Claude Code) lists the tools again on this
notification has not been tested.** If the new tools do not appear, reconnect the server.

## A collection whose extra is missing

`build_server` already catches any exception from an auto-detected collection and reports it in
`primarysource_collections` as `cannot start: ...`, while a collection named with `--collection` still fails
loudly. This was not pinned by a test; `tests/test_autoserve.py` now has one that makes a collection raise
`ImportError` (the shape of a missing `pypdf`) and checks that the others are served and the report names it.

## Notes, not bugs

- A `span:` hash is the hash of the text that tool returns, so `iana_lookup`, `iana_cite('dhcp-option#93')` and
  `iana_cite('...¶94')` give three different hashes for the same record. Compare spans only between the same tool
  and ref spelling.
- The `§` and `¶` characters print as `?` on a Windows console that is not UTF-8; the bytes on the wire are correct
  UTF-8. Set `PYTHONIOENCODING=utf-8` as above.

## A small tool list: `--generic`

`auto` lists five tools for every collection. With all the data in `D:/reference` that was 604 tools, 368 KB of
`tools/list` (about 90k tokens) and 91 KB of instructions, of which Claude Code keeps the first 4096 characters.
`--generic` is opt-in and serves a fixed list instead; without it nothing changes.

```json
"args": ["-m", "primarysource.cli", "mcp", "--collection", "auto", "--generic", "--read-only"]
```

| Tool | What it does |
|---|---|
| `collections(query=None)` | the served collections; with `query`, those matching, with a ref example and status |
| `search(query, collection=None, limit, start)` | one collection, or all of them, hits interleaved |
| `read(ref)`, `outline(ref)`, `cite(ref)` | the collection comes from `<collection>:` in the ref, or `collection=` |
| `docs(collection)`, `info(collection, doc)` | a collection's documents (`status` where it has no `docs`) |
| `describe(collection, tool=None)`, `call(collection, tool, arguments)` | every other operation |

Measured on 2026-12-27 on the same data, with `--read-only`: 13 tools, 6.6 KB of `tools/list`, 1.6 KB of
instructions. The four beyond the nine above are `ahci_`, `can_`, `nvme_` and `sae_accept_terms`.

**Why `describe` and `call`, not one tool per operation.** The operations that are not search, read, outline, cite,
docs or info (registry lookups, `grep`, `compare`, `status`, `skipped`, `zim_*`, `arm_data_info`, ...) are 136
tools and 79 KB of `tools/list`. The pair costs under 1 KB, and the model reads a schema when it needs one.

**What stays a tool of its own.** `call` and the shared tools are annotated read-only, so they reach a collection
tool only when that tool is annotated read-only, or its collection is read-only and so cannot fetch or write. A tool
that accepts terms is never reached through them. Without `--read-only` the five `msdocs_` tools, which fetch on
first use, are listed under their own names with their own annotations, and `search` without `collection` says it
skipped `msdocs`.

**Refs.** Every ref a result gives starts with its collection (`nist:sp800-53r5§3.2`), and `read` takes it as it
is. A bare `RFC9110`, `X.690`, `CVE-...` or `draft-...` ref is also understood.

**Search across collections.** Each collection's own search runs on its own thread for up to three hits. The list
takes each collection's best hit first, then each one's second; within a round, hits that hold more of the query's
rarer words, from collections the query is about, come first. Scores of different indexes are not compared. After 20
seconds the answer is given with what there is: a collection that failed, was refused or had not finished is named
with the reason. A search left running goes on in the background, so the data is loaded for the next call, and that
collection is skipped until it ends. Naming a collection has no deadline.

The twelve collections the query is most about are searched first, six at a time.

**Results on that data** (2026-12-27, 17 questions, none naming a collection): the expected collection was first in
13 and within the first four in all 17. Calls took 11 to 26 seconds, and most reached 84 to 86 search tools.

**Limits.**

- How much is covered depends on the machine. With other work loading every core, the first searches after a start
  reached as few as 7 to 40 collections and the expected one was sometimes missing. The `skipped` lines say which:
  name the collection, or ask again.
- `zim` and `bbf` are often not finished in time; search them by name.
- A ranking by words is not a ranking by meaning: a short common query ("HTTP 404 status") can put another
  collection's passage first.
- `cve` has no `cite` tool.
- `cavp` and `oid` have no keyword search; use `describe` and `call`.
- There is no `primarysource_reload`: new data needs a restart.
- `--bare-names` and `--only-tools` are refused with `--generic`.
- Refs in the text of a passage, or in an outline's lines, are as the collection writes them; only hit lines and
  `next:` are rewritten.
