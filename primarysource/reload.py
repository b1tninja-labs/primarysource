"""The two tools `mcp --collection auto` adds: `primarysource_collections` and `primarysource_reload`.

`auto` picks its collections when the server starts. `primarysource_reload` asks the same question again and adds
the tools of each collection that has data now to the running server, then announces `tools/list_changed`. It only
adds: nothing is removed, restarted or re-imported, and no Python module is reloaded, so it finds new data and not
new code (`revision` says when the code is old). `--exclude-collection`, `--only-tools`, `--bare-names` and
`--read-only` apply as they did at start.

The announcement is made both ways MCP has: published to `subscriptions/listen` streams (protocol 2026-07-28 and
later) and sent as a notification on the session (handshake protocols). Each is dropped by the SDK where it does
not apply. Whether a client then lists the tools again is the client's affair.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from primarysource import autoserve, revision, scaffold


@dataclass(slots=True)
class Live:
    """A running `auto` server and what it was started with. `make(name)` builds one collection's own server."""

    server: Any
    served: list[scaffold.Served]
    skipped: dict[str, str]
    make: Callable[[str], scaffold.Served | None]
    named: frozenset[str]
    exclude: tuple[str, ...] = ()
    bare: bool = False
    keep: frozenset[str] = field(default_factory=frozenset)
    started: str | None = None

    def names(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.served)

    def report(self) -> str:
        """The text of `primarysource_collections`."""
        text = autoserve.report(autoserve.Detection(self.names(), self.skipped))
        return text + "\n" + "\n".join(revision.lines(self.started, revision.head())) + "\n"

    def gather(self) -> tuple[list[scaffold.Served], dict[str, str], Any]:
        """Look again, without touching the running server: the collections to serve now (the ones already served
        first), why each other is not, and a composed server holding all of them, or None when nothing is new."""
        importlib.invalidate_caches()  # an extra installed since the start is otherwise not found
        detection = autoserve.detect(exclude=self.exclude)
        skipped = dict(detection.skipped)
        had = self.names()
        served = list(self.served)
        for name in detection.served:
            if name in had:
                continue
            try:
                item = self.make(name)
            except Exception as exc:  # noqa: BLE001 - one collection must not stop the others
                skipped[name] = f"cannot start: {getattr(exc, 'message', None) or exc}"
                continue
            if item is not None:
                served.append(item)
        fresh = None
        if len(served) > len(had):
            protected = self.named | frozenset(had)
            fresh = scaffold.compose_dropping(served, protected, skipped, bare=self.bare, only_tools=self.keep)
        for item in served:
            skipped.pop(item.name, None)
        return served, skipped, fresh

    def apply(self, served: list[scaffold.Served], skipped: dict[str, str], fresh: Any) -> tuple[list[str], int]:
        """Take what `gather` found into the running server. Returns the collections and the number of tools added.
        Runs on the event loop without awaiting, so a `tools/list` sees either none of a reload or all of it."""
        added = [item.name for item in served if item.name not in self.names()]
        tools = scaffold.merge(self.server, fresh) if fresh is not None else 0
        self.served, self.skipped = served, skipped
        return added, tools


def install(live: Live) -> None:
    """Register `primarysource_collections` and `primarysource_reload` on the live server. Both are kept by
    `--only-tools`."""
    import anyio
    import anyio.to_thread
    from mcp.server.mcpserver import Context
    from mcp.types import ToolAnnotations

    lock = anyio.Lock()

    def primarysource_collections() -> str:
        """Which collections this server serves, why each other registered collection is not served, and whether
        the server's code is older than its checkout."""
        return live.report()

    async def primarysource_reload(ctx: Any) -> str:
        """Look for data again and add the tools of each collection that has some now, after an import or a fetch.
        Removes nothing, restarts nothing and does not load new code."""
        async with lock:
            served, skipped, fresh = await anyio.to_thread.run_sync(live.gather)
            added, tools = live.apply(served, skipped, fresh)
        if tools:
            await ctx.notify_tools_changed()
            await ctx.session.send_tool_list_changed()
        head = f"added ({len(added)}): {', '.join(added) or 'no collection'}; {tools} new tools"
        if tools:
            head += "\nsent tools/list_changed; if the client does not show the new tools, reconnect the MCP server"
        return f"{head}\n\n{live.report()}"

    scaffold.add_tools(
        live.server,
        (primarysource_collections,),
        annotations=ToolAnnotations(
            read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False
        ),
    )
    # The SDK finds the context parameter by its annotation, and `mcp` is not importable at module level. Set on the
    # guarded function: `functools.wraps` does not carry a hand-set annotation across on every Python.
    reload_tool = scaffold.guard(primarysource_reload)
    reload_tool.__annotations__ = {"ctx": Context, "return": str}
    scaffold.add_tools(
        live.server,
        (reload_tool,),
        annotations=ToolAnnotations(
            read_only_hint=False, idempotent_hint=True, destructive_hint=False, open_world_hint=False
        ),
    )


def advertise_tool_changes(server: Any) -> None:
    """Have `initialize` declare `tools.listChanged`, which a handshake client may require before it acts on the
    notification. The SDK's stdio runner passes no notification options, so the default is changed here. Not for
    HTTP: the stateless server has no channel to push on, and 2026-07-28 clients get the flag from the SDK."""
    from mcp.server.lowlevel.server import NotificationOptions

    lowlevel = server._lowlevel_server
    original = lowlevel.create_initialization_options

    def with_tool_changes(notification_options: Any = None, *args: Any, **kwargs: Any) -> Any:
        return original(notification_options or NotificationOptions(tools_changed=True), *args, **kwargs)

    lowlevel.create_initialization_options = with_tool_changes
