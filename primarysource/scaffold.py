"""The MCP scaffold: how a collection's tools are registered, and how `primarysource mcp` serves collections.

Three rules from PLAN.md §5, enforced here so no collection has to remember them:

- **Errors** (§5.10). `guard` turns a `LibError` into the SDK's `ToolError`, which reaches the client as an
  `isError` result. Its text is the `error:`, `hint:` and `action:` lines of `LibError.as_text`. The SDK puts
  `Error executing tool <name>:` in front of every tool error's text, so the lines start after a newline: each
  field is then at the start of its own line, where a reader or a regex finds it.
- **Text only** (§5.9). Every tool is registered with `structured_output=False`, so a result is never sent twice
  (as text and again as `structuredContent`) and no tool advertises an output schema.
- **Prefixed names** (§5.12). `compose` builds the server `primarysource mcp` runs, from one or more collections'
  own servers, naming every tool and prompt `<collection>_<name>` (a name that already carries the prefix keeps
  it). `bare=True` keeps each collection's own names, for the old single-collection commands. A name, resource
  URI or HTTP route that two collections both want is refused at startup, never silently shadowed.

This module imports only the standard library and the core at import time; `mcp` is imported when a server is
built, so the core and every collection import without the `[mcp]` extra (§5.13).
"""

from __future__ import annotations

import functools
import inspect
from collections.abc import Awaitable, Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, cast

from primarysource import serve
from primarysource.errors import LibError
from primarysource.refs import case_variants, loose_spelling


def tool_error(exc: LibError) -> Exception:
    """The SDK `ToolError` for `exc`: the fixed error lines, each at the start of a line of the result text."""
    from mcp.server.mcpserver.exceptions import ToolError

    error: Exception = ToolError("\n" + exc.as_text())
    error.lib_error = exc  # type: ignore[attr-defined]  # for a caller outside MCP, such as `cli.run_tool`
    return error


def unexpected(exc: BaseException) -> LibError:
    """The `LibError` for an exception a tool did not expect (an `ImportError` from a source tree that moved, an
    `OSError`, a `MemoryError`). Its `str()` can be empty, and the SDK would then send `Error executing tool x:`
    and nothing else, so the message always names the exception type, and the action says what to try."""
    detail = str(exc).strip()
    kind = type(exc).__name__
    message = f"{kind}: {detail}" if detail else f"{kind} (the exception carried no message)"
    if isinstance(exc, ImportError):
        action = "python -m pip install -e <checkout> in the server's environment, then restart the server"
    else:
        action = "restart the server; if it fails again, run the same command from the CLI for the traceback"
    return LibError(f"unexpected failure, not a bad argument: {message}", action=action)


def _unexpected_tool_error(exc: Exception) -> Exception:
    """`unexpected(exc)` as a `ToolError`; a `ToolError` the tool raised itself already says what it means."""
    from mcp.server.mcpserver.exceptions import ToolError

    return exc if isinstance(exc, ToolError) else tool_error(unexpected(exc))


def _ref_parameter(fn: Callable[..., Any]) -> str:
    """The name of `fn`'s ref argument if it is a read or cite tool (`read`, `c2sp_cite`), else ""."""
    name = getattr(fn, "__name__", "")
    if name.rsplit("_", 1)[-1] not in ("read", "cite"):
        return ""
    first = next(iter(inspect.signature(fn).parameters), "")
    return first if first in ("ref", "doc") else ""


def accept_loose[F: Callable[..., Any]](fn: F) -> F:
    """Let a read or cite tool take the spellings a person types (`refs.loose_spelling`, a document id in the wrong
    case). The collection's own parser and lookup decide: `fn` gets the text as written first, and only when it
    refuses that with a `LibError` is it asked again with a rewritten one. So a string that already means something
    keeps that meaning, and the result, with its refs, is the collection's own. A string no rewrite makes
    acceptable raises the first refusal, hint included; one that two case variants answer differently is refused
    as ambiguous. Other tools, and async ones, are returned as they are."""
    parameter = _ref_parameter(fn)
    if not parameter or inspect.iscoroutinefunction(fn):
        return fn

    @functools.wraps(fn)
    def loose_call(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except LibError as exc:
            refused = exc
        # a read or cite that still takes `doc`, the older name of its `ref`, may have been given that one
        given = "doc" if not args and not kwargs.get(parameter) and kwargs.get("doc") else parameter
        text = args[0] if args else kwargs.get(given)
        if not isinstance(text, str):
            raise refused

        def attempt(candidate: str) -> Any:
            if args:
                return fn(candidate, *args[1:], **kwargs)
            return fn(**{**kwargs, given: candidate})

        loose = loose_spelling(text)
        if loose != text:
            try:
                return attempt(loose)
            except LibError:
                pass
        answers: list[Any] = []
        for candidate in dict.fromkeys(case_variants(loose)):
            if candidate in (text, loose):
                continue
            try:
                answers.append(attempt(candidate))
            except LibError:
                continue
        if not answers:
            raise refused
        if any(answer != answers[0] for answer in answers[1:]):
            raise LibError(f"{text!r} is ambiguous", "write the document id in its exact case")
        return answers[0]

    return cast(F, loose_call)


def guard[F: Callable[..., Any]](fn: F) -> F:
    """Wrap a tool so a `LibError` becomes `tool_error(exc)`. Sync and async tools both keep their signature,
    which the SDK reads to build the input schema.
    A read or cite tool also takes loose ref spellings (`accept_loose`)."""
    if getattr(fn, "__primarysource_guarded__", False):
        return fn
    if inspect.iscoroutinefunction(fn):
        async_fn = cast(Callable[..., Awaitable[Any]], fn)

        @functools.wraps(fn)
        async def guarded_async(*args: Any, **kwargs: Any) -> Any:
            try:
                return await async_fn(*args, **kwargs)
            except LibError as exc:
                raise tool_error(exc) from None
            except Exception as exc:
                raise _unexpected_tool_error(exc) from exc

        wrapped: Any = guarded_async
    else:
        fn = accept_loose(fn)

        @functools.wraps(fn)
        def guarded(*args: Any, **kwargs: Any) -> Any:
            try:
                return fn(*args, **kwargs)
            except LibError as exc:
                raise tool_error(exc) from None
            except Exception as exc:
                raise _unexpected_tool_error(exc) from exc

        wrapped = guarded
    wrapped.__primarysource_guarded__ = True
    return cast(F, wrapped)


def add_tools(server: Any, tools: Iterable[Callable[..., Any]], *, prefix: str = "", annotations: Any = None) -> None:
    """Register `tools` on an `MCPServer` the way every collection must: guarded, text only, and named
    `prefix + fn.__name__` unless the function's name already starts with `prefix`."""
    for fn in tools:
        name = fn.__name__ if fn.__name__.startswith(prefix) else prefix + fn.__name__
        server.add_tool(guard(fn), name=name, annotations=annotations, structured_output=False)


class ToolFilterError(LibError):
    """`only_tools` names a tool nobody offers; unlike a clash, dropping a collection cannot cure it."""


class ClashError(LibError):
    """Two collections (`owners`, in serving order) want the same name."""

    def __init__(self, message: str, hint: str, owners: tuple[str, str]) -> None:
        super().__init__(message, hint)
        self.owners = owners


@dataclass(frozen=True, slots=True)
class Served:
    """One collection to serve: its registry name and title, and the `MCPServer` its own module built."""

    name: str
    title: str
    server: Any


def public_name(collection: str, name: str, *, bare: bool = False) -> str:
    """The name `primarysource mcp` gives a collection's tool or prompt: `<collection>_<name>`, or `name` as it
    is when it already starts with that prefix or when `bare` keeps the collection's own names."""
    prefix = f"{collection}_"
    return name if bare or name.startswith(prefix) else prefix + name


def _clash(kind: str, key: str, first: str, second: str, bare: bool) -> LibError:
    if first == second:
        return LibError(f"collection {first!r} defines the {kind} {key!r} twice", "")
    if bare:
        hint = "drop --bare-names, which suits one collection only, or serve them from separate processes"
    else:
        hint = "serve them from separate processes, or rename one of them in its collection"
    return ClashError(f"the {kind} {key!r} is wanted by both {first!r} and {second!r}", hint, (first, second))


def _instructions(served: Sequence[Served], bare: bool) -> str:
    if bare and len(served) == 1:
        return str(served[0].server.instructions or "")
    parts = []
    for item in served:
        text = str(item.server.instructions or "").strip()
        head = f"[{item.name}] {item.title}." + ("" if bare else f" Tools are named {item.name}_<tool>.")
        parts.append(f"{head} {text}" if text else head)
    return "\n\n".join(parts)


def compose(served: Sequence[Served], *, bare: bool = False, only_tools: Collection[str] | None = None) -> Any:
    """One `MCPServer` serving every tool, prompt, resource and HTTP route of `served`, renamed by `public_name`.

    `/healthz` is the exception: a collection's own is not carried, because it may report on that collection's data,
    and the composed server answers with `serve.health_route`, which reports liveness only.

    Each tool is behind `guard` and text only, whatever the collection registered: one that already is (as
    `add_tools` leaves it) is copied under its new name, any other is rebuilt from its function, which costs
    generating its schema again. Each collection keeps its own state (database, home directory,
    loaded corpus): its functions are reused, not copied. A collection's completion handler is carried over: a
    request for a renamed prompt reaches it under the prompt's own name, and one for a resource template reaches
    the collection that owns the template. A clash raises `LibError` before anything runs.

    `only_tools` keeps only the tools whose unprefixed name (the collection's own, without `<collection>_`) is in
    it; prompts and resources are not filtered. A name that matches no tool, or a filter that leaves none, is a
    `LibError` listing the names there are.
    """
    if not served:
        raise LibError("no collection to serve", "primarysource mcp --collection <name>")
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.tools import Tool

    tools: dict[str, tuple[str, Any]] = {}
    prompts: dict[str, tuple[str, Any]] = {}
    prompt_names: dict[str, str] = {}  # public prompt name -> the name its collection gave it
    completers: dict[str, Any] = {}  # collection -> its own `completion/complete` handler
    resources: dict[str, tuple[str, Any]] = {}
    templates: dict[str, tuple[str, Any]] = {}
    routes: dict[str, tuple[str, Any]] = {}

    def claim(table: dict[str, tuple[str, Any]], kind: str, key: str, owner: str, value: Any) -> None:
        if key in table:
            raise _clash(kind, key, table[key][0], owner, bare)
        table[key] = (owner, value)

    offered: set[str] = set()
    for item in served:
        source = item.server
        for tool in source._tool_manager.list_tools():
            plain = tool.name.removeprefix(f"{item.name}_")
            offered.add(plain)
            if only_tools is not None and plain not in only_tools:
                continue
            name = public_name(item.name, tool.name, bare=bare)
            if getattr(tool.fn, "__primarysource_guarded__", False) and tool.output_schema is None:
                served_tool = tool.model_copy(update={"name": name})
            else:
                served_tool = Tool.from_function(
                    guard(tool.fn),
                    name=name,
                    title=tool.title,
                    description=tool.description,
                    annotations=tool.annotations,
                    icons=tool.icons,
                    meta=tool.meta,
                    structured_output=False,
                )
            claim(tools, "tool", name, item.name, served_tool)
        for prompt in source._prompt_manager.list_prompts():
            name = public_name(item.name, prompt.name, bare=bare)
            claim(prompts, "prompt", name, item.name, prompt.model_copy(update={"name": name}))
            prompt_names[name] = prompt.name
        for resource in source._resource_manager.list_resources():
            claim(resources, "resource", str(resource.uri), item.name, resource)
        for template in source._resource_manager.list_templates():
            claim(templates, "resource template", template.uri_template, item.name, template)
        for route in source._custom_starlette_routes:
            if route.path == serve.HEALTH_PATH:
                continue
            claim(routes, "HTTP route", f"{route.path} {sorted(route.methods or ())}", item.name, route)
        entry = source._lowlevel_server.get_request_handler("completion/complete")
        if entry is not None:
            completers[item.name] = entry.handler

    if only_tools is not None:
        unknown = sorted(n for n in only_tools if n not in offered)
        if unknown or not tools:
            raise ToolFilterError(
                f"--only-tools names no tool called {', '.join(unknown) or '(none)'}",
                f"the tools are: {', '.join(sorted(offered))}",
            )
    name = served[0].server.name if len(served) == 1 else "primarysource"
    server = MCPServer(
        name,
        version=str(served[0].server.version or "") if len(served) == 1 else _version(),
        instructions=_instructions(served, bare),
        tools=[tool for _, tool in tools.values()],
    )
    for _, prompt in prompts.values():
        server.add_prompt(prompt)
    for _, resource in resources.values():
        server.add_resource(resource)
    for _, template in templates.values():
        server._resource_manager._templates[template.uri_template] = template
    server._custom_starlette_routes.extend(route for _, route in routes.values())
    server._custom_starlette_routes.append(serve.health_route(server))
    if completers:
        _carry_completions(server, completers, prompts, prompt_names, templates)
    return server


def compose_dropping(
    served: list[Served],
    protected: Collection[str],
    skipped: dict[str, str],
    *,
    bare: bool = False,
    only_tools: Collection[str] | None = None,
) -> Any:
    """`compose`, but a clash (`--bare-names`) drops a collection that is not in `protected` instead of failing:
    the later claimant, or for another failure the last one. A dropped one leaves `served` and is explained in
    `skipped`. An unknown `only_tools` name is still an error."""
    while True:
        try:
            return compose(served, bare=bare, **({"only_tools": only_tools} if only_tools else {}))
        except ToolFilterError:
            raise
        except LibError as exc:
            owners = getattr(exc, "owners", None)
            drop = next(
                (s for s in reversed(served) if s.name not in protected and (owners is None or s.name in owners)),
                None,
            )
            if drop is None:
                raise
            served.remove(drop)
            skipped[drop.name] = f"cannot be served beside the others: {exc.message}"
            if not served:
                raise


def merge(live: Any, fresh: Any) -> int:
    """Add to the running server `live` the tools, prompts, resources and templates of `fresh` that it lacks, and
    `fresh`'s completion handler. Nothing of `live` is replaced or removed. HTTP routes are not carried: a running
    HTTP app has already read them. Returns the number of tools added."""
    added = 0
    for tool in fresh._tool_manager.list_tools():
        if live._tool_manager.get_tool(tool.name) is None:
            live._tool_manager._tools[tool.name] = tool
            added += 1
    known = {prompt.name for prompt in live._prompt_manager.list_prompts()}
    for prompt in fresh._prompt_manager.list_prompts():
        if prompt.name not in known:
            live.add_prompt(prompt)
    uris = {str(resource.uri) for resource in live._resource_manager.list_resources()}
    for resource in fresh._resource_manager.list_resources():
        if str(resource.uri) not in uris:
            live.add_resource(resource)
    for template in fresh._resource_manager.list_templates():
        live._resource_manager._templates.setdefault(template.uri_template, template)
    entry = fresh._lowlevel_server.get_request_handler("completion/complete")
    if entry is not None:
        live._lowlevel_server.add_request_handler("completion/complete", entry.params_type, entry.handler)
    return added


def _carry_completions(
    server: Any,
    completers: dict[str, Any],
    prompts: dict[str, tuple[str, Any]],
    prompt_names: dict[str, str],
    templates: dict[str, tuple[str, Any]],
) -> None:
    """Register one `completion/complete` handler on `server` that hands each request to the collection owning
    the prompt or resource template it names, with the prompt's public name turned back into the collection's.
    A request for something no collection completes gets no values, as the SDK answers when a handler returns
    nothing."""
    from mcp.types import CompleteRequestParams, CompleteResult, Completion, PromptReference

    async def complete(ctx: Any, params: CompleteRequestParams) -> CompleteResult:
        ref = params.ref
        if isinstance(ref, PromptReference):
            owner = prompts.get(ref.name, ("", None))[0]
            if owner in completers:
                original = ref.model_copy(update={"name": prompt_names[ref.name]})
                params = params.model_copy(update={"ref": original})
        else:
            owner = templates.get(ref.uri, ("", None))[0]
        handler = completers.get(owner)
        if handler is None:
            return CompleteResult(completion=Completion(values=[]))
        result: CompleteResult = await handler(ctx, params)
        return result

    server._lowlevel_server.add_request_handler("completion/complete", CompleteRequestParams, complete)


def _version() -> str:
    from primarysource import __version__

    return __version__
