"""The `primarysource` command.

    primarysource collections                       list what is registered
    primarysource identify <pdf or folder> ...      which collection knows each PDF, and how to import it
    primarysource status [<collection> ...] [--json] [--upstream]
                                                    which local indexes are current, stale or missing, and the
                                                    command that rebuilds each; exit 0 current, 1 stale, 2 unchecked
    primarysource validate <collection> [--list] [--verbose] [--save-baseline]
                                                    rerun the collection's scripts/<collection>_*.py
    primarysource search <collection> <query> [--<argument> <value> ...]
    primarysource read <collection> <ref> [--<argument> <value> ...]
    primarysource cite <collection> <ref> [--<argument> <value> ...]
                                                    the collection's own tool of that name; each option is one
                                                    of its arguments (`--limit 3`, `--max-tokens 500`)
    primarysource mcp --collection rfc [--collection nist ...] [--bare-names]
                      [--exclude-collection NAME ...] [--only-tools search,read,cite] [--generic]
                      [--transport http] [--host H] [--port P] [--allowed-host H] [--read-only]
    primarysource rfc <command> ...                 the collection's own commands (sync, index, status, ...)
    primarysource fetch [<collection> ...] [--all] [--list] [--dry-run] [--again] [--accept-terms]
                                                    run several collections' own download commands in turn
                                                    (primarysource/fetchall.py)
    primarysource <collection> <command> ... --accept-terms
                                                    for this run only, accept the terms of that collection's
                                                    publisher, as PRIMARYSOURCE_<COLLECTION>_ACCEPT_TERMS=1 does

A collection's own `read <ref>` and `cite <ref>` take the loose spellings `primarysource read|cite` takes
(`scaffold.accept_loose`), when the ref is the one argument right after the verb.

`mcp` serves every named collection from one process, each with its own database and its tools named
`<collection>_<tool>` (PLAN.md §5.12). `--bare-names` keeps a collection's own tool names instead; it is how the
old single-collection commands (`rfclib mcp`) stay compatible, and two collections with the same bare names are
refused at startup. `--collection auto` serves every collection with data; `--exclude-collection NAME`
(repeatable) takes one out, and `--only-tools search,read,cite` keeps only the tools with those unprefixed names,
so a client is not flooded. With `auto`,
`primarysource_reload` picks up new data. Neither option changes anything when absent. `--generic` serves a small
fixed set of tools over all of them instead (`generic`, docs/mcp-auto.md).

stdout and stderr are made UTF-8 for every command except `mcp` (refs carry § and ¶, which a Windows code page
prints as noise); an explicit PYTHONIOENCODING is honoured. See `primarysource/console.py`.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import inspect
import io
import os
import sys
import types
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Union, get_args, get_origin

from primarysource import autoserve, registry, reload, revision, scaffold, serve, terms
from primarysource.console import utf8_console
from primarysource.envfile import load_env
from primarysource.errors import LibError
from primarysource.home import collection_home


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource", description="Search, read and cite primary sources.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collections", help="list the registered collections")
    ident = commands.add_parser("identify", help="say which collection knows each PDF, and how to import it")
    ident.add_argument("paths", nargs="+", type=Path, help="PDFs, or folders of PDFs")
    status = commands.add_parser("status", help="report which local indexes are current; read-only and offline")
    status.add_argument("collections", nargs="*", help="collections to check (default: all registered)")
    status.add_argument("--json", action="store_true", help="machine-readable output")
    status.add_argument(
        "--upstream",
        action="store_true",
        help="openspecs: also fetch Learn's tables of contents (network, 1 request a second) and diff the catalogue",
    )
    commands.add_parser("validate", help="rerun a collection's validation scripts and report agreement")
    commands.add_parser("manual", help="sources you fetch yourself: list, show, fetch (politely) or add a saved file")
    for verb, what in (("search", "query"), ("read", "ref"), ("cite", "ref")):
        tool = commands.add_parser(verb, help=f"run a collection's own {verb} tool and print its result")
        tool.add_argument("collection", help="a collection name, as `primarysource collections` lists them")
        tool.add_argument(what, nargs="+", help=f"the {what}; several words are joined by spaces")
    mcp = commands.add_parser("mcp", help="run the MCP server for one or more collections")
    mcp.add_argument(
        "--collection",
        action="append",
        required=True,
        help="a collection to serve, e.g. rfc (repeatable); `auto` adds every collection that has local data",
    )
    mcp.add_argument(
        "--bare-names",
        action="store_true",
        help="keep each collection's own tool names (search, read) instead of <collection>_<tool>",
    )
    mcp.add_argument(
        "--exclude-collection",
        action="append",
        default=[],
        metavar="NAME",
        help="with `--collection auto`: do not serve NAME even if it has data (repeatable); "
        "`primarysource_collections` lists it as excluded. A collection named with --collection is still served",
    )
    mcp.add_argument(
        "--only-tools",
        action="append",
        default=[],
        metavar="NAMES",
        help="keep only the tools whose unprefixed name is listed, e.g. search,read,cite,lookup "
        "(comma separated, repeatable); `primarysource_collections` and `primarysource_reload` are always kept",
    )
    mcp.add_argument(
        "--generic",
        action="store_true",
        help="serve a small fixed set of tools (collections, search, read, cite, ...) for all the collections "
        "instead of five tools for each (docs/mcp-auto.md)",
    )
    mcp.add_argument("--transport", default="stdio", help="stdio (one server per client) or http (one shared server)")
    mcp.add_argument("--host", default="127.0.0.1", help="http: address to bind; there is no authentication")
    mcp.add_argument("--port", type=int, default=serve.MCP_HTTP_PORT, help="http: TCP port")
    mcp.add_argument("--allowed-host", action="append", default=[], help="http: Host header to accept (repeatable)")
    mcp.add_argument("--read-only", action="store_true", help="never write the library and never fetch")
    return parser


def collection_server(collection: registry.Collection) -> Any:
    """The `MCPServer` a collection's own module builds; a factory such as itu's `build()` is called."""
    server = registry.attribute(collection, collection.server, "server")
    if not hasattr(server, "run") and callable(server):
        server = server()
    return server


def run_tool(collection_name: str, tool_name: str, argument: str, options: Mapping[str, str] | None = None) -> str:
    """Call `tool_name` of the collection's own server with its first argument and `options`, the other arguments
    by name as typed on the command line, and return its text."""
    server = collection_server(registry.load(collection_name))
    # most collections name their tools `<collection>_read`; some keep the bare name
    tools = server._tool_manager
    tool = tools.get_tool(tool_name) or tools.get_tool(f"{collection_name}_{tool_name}")
    if tool is None:
        known = ", ".join(sorted(t.name for t in server._tool_manager.list_tools()))
        raise LibError(f"{collection_name} has no {tool_name} tool", f"its tools are: {known}")
    keywords = _tool_arguments(tool.fn, options or {}, f"{collection_name} {tool_name}")
    try:
        result = tool.fn(argument, **keywords)
        if inspect.isawaitable(result):
            result = asyncio.run(_await(result))
    except Exception as exc:
        # a guarded tool raises the SDK's ToolError; print the collection's own error lines instead
        refusal = getattr(exc, "lib_error", None)
        if isinstance(refusal, LibError):
            raise refusal from None
        raise
    return str(result)


def _tool_arguments(fn: Callable[..., Any], options: Mapping[str, str], what: str) -> dict[str, Any]:
    """`options` as keyword arguments of `fn`, each converted to the type its parameter declares. The first
    parameter is the positional one and cannot be given again."""
    if not options:
        return {}
    parameters = dict(list(inspect.signature(fn, eval_str=True).parameters.items())[1:])
    known = ", ".join(f"--{name.replace('_', '-')}" for name in parameters) or "none"
    keywords: dict[str, Any] = {}
    for option, text in options.items():
        name = option.replace("-", "_")
        if name not in parameters:
            raise LibError(f"{what} takes no option --{option}", f"its options are: {known}")
        keywords[name] = _convert(option, text, parameters[name].annotation)
    return keywords


def _convert(option: str, text: str, annotation: Any) -> Any:
    """`text` as the int, float or bool `annotation` names (`int | None` included), else as it is."""
    kinds = get_args(annotation) if get_origin(annotation) in (Union, types.UnionType) else (annotation,)
    if bool in kinds:
        if text.lower() in ("true", "1", "yes"):
            return True
        if text.lower() in ("false", "0", "no"):
            return False
        raise LibError(f"--{option} takes true or false, not {text!r}", "")
    for kind in (int, float):
        if kind in kinds:
            try:
                return kind(text)
            except ValueError:
                raise LibError(f"--{option} takes a number, not {text!r}", "") from None
    return text


def _split_options(args: Sequence[str]) -> tuple[list[str], dict[str, str]]:
    """The words of a `search`, `read` or `cite` line, and its `--name value` or `--name=value` options. Which
    names exist is the tool's to say, so argparse is not asked."""
    words: list[str] = []
    options: dict[str, str] = {}
    rest = iter(args)
    for arg in rest:
        if not arg.startswith("--") or arg == "--help":
            words.append(arg)
            continue
        name, equals, value = arg[2:].partition("=")
        if not equals:
            following = next(rest, None)
            if following is None or following.startswith("--"):
                raise LibError(f"--{name} needs a value", f"write --{name} <value>")
            value = following
        options[name] = value
    return words, options


async def _await(awaitable: Any) -> Any:
    return await awaitable


class _Held(io.TextIOWrapper):
    """Stands in for a stream while a command runs: text is kept as written, so the real stream applies its own
    newlines when it is replayed, and what goes to `.buffer` is kept as bytes."""

    def __init__(self, like: Any) -> None:
        self.raw_bytes = io.BytesIO()
        super().__init__(self.raw_bytes, encoding=like.encoding or "utf-8", errors=like.errors)
        self.text: list[str] = []

    def write(self, text: str) -> int:
        self.text.append(text)
        return len(text)

    def replay(self, stream: Any) -> None:
        # a command may have switched what it wrote to UTF-8; the real stream then has to be switched too
        if (self.encoding, self.errors) != (stream.encoding or "utf-8", stream.errors):
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure is not None:
                reconfigure(encoding=self.encoding, errors=self.errors)
        stream.write("".join(self.text))
        stream.flush()
        if self.raw_bytes.getvalue():
            stream.buffer.write(self.raw_bytes.getvalue())
            stream.buffer.flush()


@dataclass(frozen=True, slots=True)
class _Run:
    """One run of a collection's own command: its exit code and what it wrote."""

    code: int
    out: _Held
    err: _Held

    def said(self) -> tuple[int, str, bytes]:
        return self.code, "".join(self.out.text), self.out.raw_bytes.getvalue()

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Run) and self.said() == other.said()

    def replay(self) -> None:
        self.out.replay(sys.stdout)
        self.err.replay(sys.stderr)


class _Refused(LibError):
    """A collection's command exited non-zero: a refusal it has already worded itself."""

    def __init__(self, run: _Run) -> None:
        super().__init__("the command refused the ref", "")
        self.run = run


def _captured(entry: Callable[[list[str]], Any], argv: list[str]) -> _Run:
    """Run `entry(argv)` with its output held back. If it raises (`SystemExit` from argparse included), what it
    wrote is let through first."""
    out, err = _Held(sys.stdout), _Held(sys.stderr)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = entry(argv)
    except BaseException:
        _Run(1, out, err).replay()
        raise
    return _Run(int(result or 0), out, err)


def _run_ref_command(entry: Callable[[list[str]], Any], verb: str, ref: str, options: list[str]) -> int:
    """A collection's own `read` or `cite`, with `scaffold.accept_loose` around it. Each collection's command
    prints its refusal and returns non-zero, so output is held back until it is known which spelling answers; a
    ref no spelling rescues shows the first run's own lines and exit code."""

    def attempt(ref: str) -> _Run:
        run = _captured(entry, [verb, ref, *options])
        if run.code:
            raise _Refused(run)
        return run

    attempt.__name__ = verb  # accept_loose picks read and cite tools by name
    try:
        run = scaffold.accept_loose(attempt)(ref)
    except _Refused as refused:
        run = refused.run
    run.replay()
    return run.code


def build_server(
    names: Sequence[str],
    *,
    bare: bool = False,
    exclude: Sequence[str] = (),
    only_tools: Sequence[str] = (),
    generic: bool = False,
) -> Any:
    """The one server for `names`, in the order given; a name given twice is served once.

    `auto` among the names adds every registered collection that has local data (`autoserve`); one of those that
    cannot be built is skipped and reported by the `primarysource_collections` tool, where a named one is an error.
    With `auto` the server also has `primarysource_reload`, which looks for data again (`reload`).
    `exclude` takes collections out of `auto` (reported as excluded); `only_tools` keeps tools by unprefixed name.
    `generic` replaces the collections' tools with the fixed set of `generic.install`; it has no reload."""
    unique = list(dict.fromkeys(names))
    if generic and (bare or only_tools):
        raise LibError("--generic does not take --bare-names or --only-tools", "its tool list is fixed")
    if exclude and autoserve.AUTO not in unique:
        raise LibError("--exclude-collection only applies with --collection auto", "name the collections instead")
    unknown = sorted(set(exclude) - set(registry.available()))
    if unknown:
        raise LibError(
            f"--exclude-collection names no collection called {', '.join(unknown)}",
            f"the collections are: {', '.join(registry.available())}",
        )
    keep = frozenset(t.strip() for item in only_tools for t in item.split(",") if t.strip())
    if only_tools and not keep:
        raise LibError("--only-tools names no tool", "give a list such as search,read,cite")
    auto = autoserve.AUTO in unique
    started = revision.head() if auto else None  # before the collections' modules are loaded
    detection = autoserve.detect(exclude=exclude) if auto else None
    skipped = dict(detection.skipped) if detection else {}
    wanted = [n for n in unique if n != autoserve.AUTO]
    wanted += [n for n in (detection.served if detection else ()) if n not in wanted]
    named = frozenset(unique)

    def make(name: str, known: Mapping[str, Any] | None = None) -> scaffold.Served | None:
        collection = registry.load(name, known)  # without `known` (a reload) the registry is read afresh
        # A sync-only collection declares no server: it has no MCP tools, so it is not served.
        if not collection.server:
            return None
        return scaffold.Served(collection.name, collection.title, collection_server(collection))

    served: list[scaffold.Served] = []
    known = registry.targets()  # read once: `load` alone would read every distribution again for each name
    for name in wanted:
        try:
            item = make(name, known)
        except Exception as exc:  # noqa: BLE001 - an auto-detected collection must never stop the others
            if name in named:
                raise
            skipped[name] = f"cannot start: {getattr(exc, 'message', None) or exc}"
            continue
        if item is not None:
            served.append(item)
    if not served:
        raise LibError(
            f"none of {', '.join(unique)} serves MCP tools",
            "name a collection that serves tools, or import data for one so that auto finds it",
        )
    server = scaffold.compose_dropping(served, named, skipped, bare=bare, only_tools=keep)
    for item in served:
        skipped.pop(item.name, None)
    if generic:
        from primarysource import generic as generic_tools

        generic_tools.install(server, served, skipped)
    elif auto:
        reload.install(
            reload.Live(
                server,
                served,
                skipped,
                make,
                named,
                exclude=tuple(exclude),
                bare=bare,
                keep=keep,
                started=started,
            )
        )
    return server


def main(argv: Sequence[str] | None = None) -> int:
    args_in = list(sys.argv[1:] if argv is None else argv)
    utf8_console(args_in)
    try:
        # A stdio client often starts this process without the user-account environment. The checkout `.env`
        # supplies PRIMARYSOURCE_HOME and the webstore accounts; a variable the client already set is kept.
        load_env()
        # `primarysource <collection> ...` hands the rest of the line to that collection's own command
        if args_in and args_in[0] in registry.available():
            collection = registry.load(args_in[0])
            entry = registry.attribute(collection, collection.cli, "command line")
            rest, accept = terms.take_flag(args_in[1:])
            if accept:
                terms.grant_collection(collection.name)
            terms.require_fetch(args_in[0], rest, collection_home(args_in[0]))
            # `read <ref>` and `cite <ref>`, the ref alone or followed by options; several words are left as typed
            if (
                len(rest) > 1
                and rest[0] in ("read", "cite")
                and not rest[1].startswith("-")
                and (len(rest) == 2 or rest[2].startswith("-"))
            ):
                return _run_ref_command(entry, rest[0], rest[1], rest[2:])
            result = entry(rest)
            return int(result or 0)
        if args_in and args_in[0] == "fetch":
            from primarysource import fetchall

            return fetchall.main(args_in[1:])
        if args_in and args_in[0] == "manual":
            from primarysource import manual

            return manual.main(args_in[1:])
        if args_in and args_in[0] == "validate":
            from primarysource import validate

            return validate.main(args_in[1:])
        options: dict[str, str] = {}
        if args_in and args_in[0] in ("search", "read", "cite"):
            args_in, options = _split_options(args_in)
        args = _parser().parse_args(args_in)
        if args.command == "collections":
            for name in registry.available():
                print(name)
            return 0
        if args.command == "identify":
            from primarysource import identify

            hooks = identify.registered_hooks()
            for path in identify.pdfs(args.paths):
                try:
                    print(identify.describe(path, identify.identify(identify.probe_pdf(path), hooks)))
                except LibError as exc:
                    print(f"{path.name}: {exc.message}")
            return 0
        if args.command == "status":
            from primarysource import status as status_report

            return status_report.run(args.collections, args.json, upstream=args.upstream)
        if args.command in ("search", "read", "cite"):
            argument = " ".join(getattr(args, "query", None) or getattr(args, "ref", []))
            print(run_tool(args.collection, args.command, argument, options))
            return 0
        transport = serve.normalise_transport(args.transport)
        if args.read_only:
            os.environ["PRIMARYSOURCE_READONLY"] = "1"
        server = build_server(
            args.collection,
            bare=args.bare_names,
            exclude=args.exclude_collection,
            only_tools=args.only_tools,
            generic=args.generic,
        )
        if autoserve.AUTO in args.collection and transport == "stdio" and not args.generic:
            reload.advertise_tool_changes(server)
        checkout = Path(__file__).resolve().parents[1]
        if "worktrees" in checkout.parts:
            print(
                "WARNING: primarysource mcp is running from a git worktree "
                f"({checkout}). NEVER serve primarysource from a working tree: point the MCP server at the "
                "main checkout, so the owner's .env and the shared collections are the ones it reads.",
                file=sys.stderr,
            )
        if transport == "http":
            names = ", ".join(dict.fromkeys(args.collection))
            print(f"primarysource mcp: {names} at http://{args.host}:{args.port}/mcp", file=sys.stderr)
        serve.run(server, transport, host=args.host, port=args.port, allowed_hosts=args.allowed_host)
        return 0
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
