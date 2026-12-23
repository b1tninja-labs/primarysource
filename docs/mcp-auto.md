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
