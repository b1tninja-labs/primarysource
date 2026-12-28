"""`primarysource mcp --generic`: a small, fixed tool list in place of five tools per collection.

The server is composed as usual (`scaffold.compose`), then its tools are replaced: the collections' own tool
functions are kept and called through `collections`, `search`, `read`, `outline`, `cite`, `docs`, `info`,
`describe` and `call`. Nothing is read or parsed differently; a ref gets its collection in front
(`nist:sp800-53r5§3.2`) on the way out and loses it on the way in. The list is fixed at startup.

A collection tool is reached through these only when it is annotated read-only, or its collection is read-only
(`--read-only`), so that it cannot fetch or write. Every other tool (`accept_terms`, a tool that fetches on first
use) stays listed under its own name with its own annotations.
"""

from __future__ import annotations

import asyncio
import difflib
import inspect
import json
import math
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from primarysource import registry, scaffold, settings
from primarysource.errors import LibError

SEARCH_SECONDS = 20.0
"""How long `search` across all collections waits. A search still running then is reported as skipped and goes on
in the background, so that the collection is loaded for the next call."""
WORKERS = 6
"""Searches running at once. They are mostly Python, so more of them slow each other down and fewer finish in
time."""
FIRST = 12
"""Collections the query is most about, searched first; the others follow, the quickest first."""
PER_COLLECTION = 3
MAX_LIMIT = 50
LINE_CHARS = 260
INSTRUCTIONS_MAX = 4096
"""Claude Code cuts a server's instructions off here."""

SHARED = ("search", "read", "outline", "cite", "docs", "info")

_FOOTER = re.compile(r"(cite|status|unit|span|next|relaxed|defaulted|confidence|partial|warning|hint|action|error):")
_HIT = re.compile(r'(?P<number>\d+\. )?(?P<ref>\S.*?)(?=: |:?\s{2,}| "|:?$)')
_QUALIFIED = re.compile(r"\s*([a-z][a-z0-9-]*):(?!\d+-\d+\s*$)(.*)", re.DOTALL)
_REF = re.compile(r"[A-Za-z0-9][^\s\[\]()<>'\"]*?(?:[§#]|(?<=[a-z0-9]):(?!:))\S")
_BARE = (
    (re.compile(r"\s*(?i:rfc|bcp|std|fyi)\s?\d"), "rfc"),
    (re.compile(r"\s*[XT]\.\d"), "itu"),
    (re.compile(r"\s*CVE-\d"), "cve"),
    (re.compile(r"\s*draft-"), "draft"),
)
_STOPWORDS = frozenset(
    (
        *(
            "a",
            "an",
            "and",
            "are",
            "as",
            "at",
            "be",
            "by",
            "can",
            "do",
            "does",
            "for",
            "from",
            "how",
            "i",
            "if",
            "in",
        ),
        *("is", "it", "its", "of", "on", "or", "the", "this", "to", "what", "when", "where", "which", "who", "why"),
        "with",
    )
)


def terms(query: str) -> tuple[str, ...]:
    """The words of `query` worth matching, lower case, each once."""
    words = re.findall(r"[a-z0-9]+", query.lower())
    return tuple(dict.fromkeys(w for w in words if len(w) > 1 and w not in _STOPWORDS))


def _has(term: str, text: str) -> bool:
    """Whether a word of `text` starts as `term` does (so `tables` is found by `table`)."""
    stem = term[: max(4, len(term) - 2)] if len(term) > 4 else term
    return re.search(rf"(?<![a-z0-9]){re.escape(stem)}", text) is not None


def is_ref(text: str) -> bool:
    """Whether the first field of an output line reads as a ref rather than as prose."""
    first = text.split(" ", 1)[0]
    if "://" in first:
        return False
    return bool(_REF.match(first) or re.fullmatch(r"CVE-\d+-\d+", first))


def qualify(collection: str, ref: str) -> str:
    """`ref` with `collection:` in front, unless it already names the collection (`arm:reg/X`, and a namespace of
    its own such as `redfish-schema:X`)."""
    own = re.match(rf"{re.escape(collection)}(-[a-z]+)?:", ref)
    return ref if own else f"{collection}:{ref}"


def verbs(tools: Iterable[str], verb: str) -> list[str]:
    """`verb` and the further tools of its kind (`data_search`, `schema_read`), `verb` first."""
    return sorted((t for t in tools if t == verb or t.endswith(f"_{verb}")), key=lambda t: (t != verb, t))


@dataclass(slots=True)
class Hit:
    ref: str
    title: str
    snippet: str = ""

    def line(self) -> str:
        rest = " ".join(part for part in (self.title, self.snippet) if part)
        room = max(LINE_CHARS - len(self.ref), 80)
        return f"{self.ref}  {rest if len(rest) <= room else rest[: room - 1] + '…'}"


def _match(line: str) -> re.Match[str] | None:
    """The match of a line that starts a hit: not indented, not a footer line, and beginning with a ref."""
    if not line or line[0].isspace() or _FOOTER.match(line):
        return None
    found = _HIT.match(line)
    return found if found and is_ref(found["ref"]) else None


def parse_hits(collection: str, text: str) -> list[Hit]:
    """The hits of a collection's own search result, refs qualified. An indented line belongs to the hit above."""
    hits: list[Hit] = []
    open_hit = False
    for line in text.split("\n"):
        found = _match(line)
        if found:
            title = line[found.end() :].lstrip(": ").strip()
            hits.append(Hit(qualify(collection, found["ref"]), title))
            open_hit = True
        elif open_hit and line[:1].isspace() and line.strip():
            if not hits[-1].snippet:
                hits[-1].snippet = line.strip()
        else:
            open_hit = False
    return hits


def qualify_text(collection: str, text: str, *, hits: bool = True) -> str:
    """A collection's own result with the ref of the `next:` footer qualified, and with `hits` that of every hit
    line too. A passage that was read is left as it is, but for its footer."""
    lines = []
    for line in text.split("\n"):
        found = _match(line) if hits else None
        if found:
            line = line[: found.start("ref")] + qualify(collection, found["ref"]) + line[found.end("ref") :]
        elif line.startswith("next: "):
            value = line[len("next: ") :].strip()
            if not value.startswith(("start=", "read(")):
                line = f"next: {qualify(collection, value)}"
        lines.append(line)
    return "\n".join(lines)


def _first_parameter(tool: Any) -> str:
    return next(iter(tool.parameters.get("properties", {})), "")


def _run(tool: Any, arguments: Mapping[str, Any]) -> str:
    """Validate `arguments` as the tool's own schema says and call it, on this thread."""
    known = tool.parameters.get("properties", {})
    unknown = sorted(set(arguments) - set(known))
    if unknown:
        raise LibError(f"{tool.name} takes no argument {', '.join(unknown)}", f"its arguments: {', '.join(known)}")
    try:
        validated = tool.fn_metadata.validate_arguments(dict(arguments))
    except ValueError as exc:
        raise LibError(f"bad arguments for {tool.name}: {exc}", "describe(collection, tool) shows them") from exc
    result = tool.fn(**{name: value for name, value in validated.items()})
    if inspect.isawaitable(result):

        async def wait() -> Any:
            return await result

        result = asyncio.run(wait())
    return str(result)


def _reason(exc: BaseException) -> str:
    """One short line saying why a collection's search failed."""
    refusal = getattr(exc, "lib_error", None)
    text = refusal.message if isinstance(refusal, LibError) else str(exc).strip() or type(exc).__name__
    text = text.removeprefix("error: ").split("\n")[0]
    if "_ACCEPT_TERMS" in text or "terms acknowledgement" in text:
        return "publisher's terms not accepted"
    if "schema version" in text:
        return "index from another version: import again"
    return text if len(text) <= 100 else text[:99] + "…"


def _label(collection: str, verb: str) -> str:
    """How a search source is named in results: the collection, and the tool when it is not plain `search`."""
    return collection if verb == "search" else f"{collection}.{verb}"


@dataclass(slots=True)
class Member:
    """One served collection and its tools by unprefixed name."""

    name: str
    title: str
    instructions: str
    tools: dict[str, Any]
    held: dict[str, str] = field(default_factory=dict)
    """Unprefixed name -> listed name, for the tools that are only reachable under their own name."""

    def about(self) -> str:
        docs = " ".join(tool.description for tool in self.tools.values())
        return f"{self.name} {self.title} {self.instructions} {docs}".lower()

    def example(self) -> str:
        """A ref as this collection's own texts write one, else the shape of a qualified ref."""
        texts = [self.instructions] + [self.tools[v].description for v in ("read", "cite") if v in self.tools]
        quoted = r"'([^'\s<>]*[§#][^'\s<>]*|[a-z0-9-]+:[^'\s<>]+)'"
        bare = r"(?<![\w'.-])([A-Za-z0-9][\w.-]*§(?=[\w./-]*\d)[A-Za-z0-9][\w./-]*[A-Za-z0-9])"
        for pattern in (quoted, bare):
            for found in re.finditer(pattern, " ".join(texts)):
                if not found[1].startswith((".", "§", "¶", "#", "...")):
                    return qualify(self.name, found[1])
        return f"{self.name}:<ref as search returns it>"


@dataclass(slots=True)
class Router:
    """The generic tools' state: the served collections, why the others are not, and the searches still running."""

    members: dict[str, Member]
    skipped: dict[str, str]
    seconds: float = SEARCH_SECONDS
    _running: set[str] = field(default_factory=set)
    _durations: dict[str, float] = field(default_factory=dict)
    _slots: threading.Semaphore = field(default_factory=lambda: threading.Semaphore(WORKERS))
    _lock: threading.Lock = field(default_factory=threading.Lock)

    # -- finding the collection

    def member(self, name: str) -> Member:
        found = self.members.get(name)
        if found is not None:
            return found
        if name in self.skipped:
            raise LibError(f"collection {name!r} is not served: {self.skipped[name]}", "collections() lists the rest")
        known = [*self.members, *self.skipped]
        close = difflib.get_close_matches(name, known, n=4, cutoff=0.5)
        hint = f"close matches: {', '.join(close)}; " if close else ""
        raise LibError(f"no collection named {name!r}", f"{hint}collections(query='...') finds one by topic")

    def resolve(self, ref: str, collection: str | None) -> tuple[Member, list[str]]:
        """The collection of `ref`, and the spellings to try: as given, then without its collection prefix."""
        prefix = _QUALIFIED.match(ref)
        if collection:
            member = self.member(collection)
            own = prefix is not None and prefix[1] == collection
            return member, [ref, prefix[2]] if prefix and own else [ref]
        if prefix:
            name = prefix[1]
            if name not in self.members and name.split("-")[0] in self.members:
                return self.members[name.split("-")[0]], [ref]  # a namespace of the collection's own
            return self.member(name), [ref, prefix[2]]
        for pattern, name in _BARE:
            if pattern.match(ref) and name in self.members:
                return self.members[name], [ref]
        raise LibError(
            f"{ref!r} does not say which collection it is from",
            "write <collection>:<ref> as search returns it, or pass collection=",
        )

    def tool(self, member: Member, verb: str) -> Any:
        found = member.tools.get(verb)
        if found is not None:
            return found
        if verb in member.held:
            raise LibError(
                f"{member.name} {verb} is not read-only, so it is not reached from here",
                f"call the tool {member.held[verb]}",
            )
        raise LibError(
            f"{member.name} has no {verb} tool", f"its tools: {', '.join(sorted(member.tools))}; see describe()"
        )

    def by_ref(self, verb: str, ref: str, collection: str | None, extra: Mapping[str, Any]) -> tuple[Member, str]:
        """Call the `verb` tool of the collection `ref` is from; when it refuses the ref, its further tools of that
        kind (`data_read` for a register ref) are asked too. A refusal is the one of the `verb` tool itself."""
        member, spellings = self.resolve(ref, collection)
        self.tool(member, verb)
        refused: Exception | None = None
        for name in verbs(member.tools, verb):
            tool = member.tools[name]
            first = _first_parameter(tool)
            taken = {k: v for k, v in extra.items() if k in tool.parameters.get("properties", {})}
            for spelling in spellings:
                try:
                    return member, _run(tool, {first: spelling, **taken})
                except Exception as exc:  # noqa: BLE001 - another spelling or tool may take it
                    if name == verb:
                        refused = exc
        raise refused or LibError(f"{member.name} could not take {ref!r}", "")

    # -- collections

    def ranked(self, query: str) -> list[tuple[float, str]]:
        """Every registered collection this server knows of that matches `query`, best first."""
        abouts = {name: member.about() for name, member in self.members.items()}
        abouts |= {name: name for name in self.skipped}
        words = terms(query)
        weights = {w: math.log(1 + len(abouts) / (1 + sum(_has(w, t) for t in abouts.values()))) for w in words}
        scores = []
        for name, about in abouts.items():
            member = self.members.get(name)
            head = f"{name} {member.title}".lower() if member else name
            score = sum(weights[w] * (1 + 3 * _has(w, head)) for w in words if _has(w, about))
            if score > 0:
                scores.append((score, name))
        return sorted(scores, key=lambda item: (-item[0], item[1]))

    def collections(self, query: str | None = None) -> str:
        if not query:
            lines = [f"{name}  {member.title}" for name, member in sorted(self.members.items())]
            body = f"served ({len(lines)}):\n" + "\n".join(lines)
            if self.skipped:
                body += f"\n\nnot served ({len(self.skipped)}): {', '.join(sorted(self.skipped))}"
            return body + "\n\ncollections(query='...') gives ref syntax and status for those matching a topic\n"
        ranked = self.ranked(query)[:12]
        if not ranked:
            close = difflib.get_close_matches(query.lower(), [*self.members, *self.skipped], n=5, cutoff=0.4)
            return f"no collection matches {query!r}" + (f"; close names: {', '.join(close)}" if close else "") + "\n"
        lines = []
        for _, name in ranked:
            member = self.members.get(name)
            if member is None:
                lines.append(f"{name}  status: not served ({self.skipped[name]})")
                continue
            lines.append(f"{name}  {member.title}\n  ref: {member.example()}  status: served")
        return "\n".join(lines) + "\n"

    # -- search

    def _fan_out(self, query: str, sources: Sequence[tuple[str, str]]) -> tuple[dict[str, str], dict[str, str]]:
        """The result of each (collection, search tool), by label, and why there is none for the others."""
        results: dict[str, str] = {}
        failed: dict[str, str] = {}
        deadline = time.monotonic() + self.seconds
        started: set[str] = set()
        done: dict[str, threading.Event] = {}

        def work(label: str, tool: Any, event: threading.Event) -> None:
            self._slots.acquire()
            try:
                if time.monotonic() >= deadline:
                    return
                started.add(label)
                begun = time.monotonic()
                try:
                    results[label] = _run(tool, {_first_parameter(tool): query, "limit": PER_COLLECTION})
                except Exception as exc:  # noqa: BLE001 - one collection must not fail the search
                    failed[label] = _reason(exc)
                finally:
                    self._durations[label] = time.monotonic() - begun
            finally:
                self._slots.release()
                with self._lock:
                    self._running.discard(label)
                event.set()

        for name, verb in sources:
            label = _label(name, verb)
            with self._lock:
                if label in self._running:
                    failed[label] = "still running from an earlier search"
                    continue
                self._running.add(label)
            done[label] = threading.Event()
            tool = self.members[name].tools[verb]
            threading.Thread(target=work, args=(label, tool, done[label]), daemon=True).start()
        for event in done.values():
            event.wait(max(0.0, deadline - time.monotonic()))
        # copies: a search still running writes to the originals later
        answered, errors = dict(results), dict(failed)
        for label in done:
            if label not in answered and label not in errors:
                state = "finished" if label in started else "started"
                late = f"not {state} in {self.seconds:g}s"
                errors[label] = f"{late}; search it alone or ask again"
        return answered, errors

    def search(self, query: str, collection: str | None = None, limit: int = 10, start: int = 0) -> str:
        limit = max(1, min(limit, MAX_LIMIT))
        if collection:
            member = self.member(collection)
            tool = self.tool(member, "search")
            arguments: dict[str, Any] = {_first_parameter(tool): query, "limit": limit}
            if start and "start" in tool.parameters.get("properties", {}):
                arguments["start"] = start
            return qualify_text(member.name, _run(tool, arguments))
        if not query.strip():
            raise LibError("the query is empty", "give some words to search for")
        order = [name for _, name in self.ranked(query) if name in self.members]
        order = order[:FIRST]

        def took(name: str) -> float:
            found = verbs(self.members[name].tools, "search")
            return max((self._durations.get(_label(name, v), 0.0) for v in found), default=0.0)

        rest = sorted(set(self.members) - set(order), key=lambda n: (took(n), n))
        # with a deadline, the last are the ones left out
        sources = [(n, v) for n in order + rest for v in verbs(self.members[n].tools, "search")]
        results, failed = self._fan_out(query, sources)
        for name, member in self.members.items():
            if not verbs(member.tools, "search"):
                held = "search" in member.held
                failed[name] = "not read-only: call its own tool" if held else "no keyword search: see describe()"
        return self._merge(query, limit, results, failed)

    def _merge(self, query: str, limit: int, results: Mapping[str, str], failed: Mapping[str, str]) -> str:
        """Round-robin over the collections that have hits: each one's best hit, then each one's second. Within a
        round, hits holding more of the query's rarer words come first."""
        words = terms(query)
        hits = {label: parse_hits(label.split(".")[0], text) for label, text in results.items()}
        hits = {name: found for name, found in hits.items() if found}
        texts = [f"{h.ref} {h.title} {h.snippet}".lower() for found in hits.values() for h in found]
        weights = {w: math.log(1 + len(texts) / (1 + sum(_has(w, t) for t in texts))) for w in words}
        total = sum(weights.values()) or 1.0
        scope = {name: value for value, name in self.ranked(query)}
        best = max(scope.values(), default=0.0) or 1.0

        def score(name: str, hit: Hit) -> float:
            head, body = f"{hit.ref} {hit.title}".lower(), hit.snippet.lower()
            found = sum(weights[w] * (1.0 if _has(w, head) else 0.6 if _has(w, body) else 0.0) for w in words)
            relaxed = re.search(r"^relaxed:", results[name], re.MULTILINE) is not None
            return found / total * (0.7 if relaxed else 1.0) + 0.6 * scope.get(name.split(".")[0], 0.0) / best

        merged: list[tuple[str, Hit]] = []
        for rank in range(PER_COLLECTION):
            turn = [(name, found[rank]) for name, found in hits.items() if rank < len(found)]
            merged += sorted(turn, key=lambda item: (-score(*item), item[0]))
        shown = merged[:limit]
        lines = [hit.line() for _, hit in shown] or ["no hits"]
        lines += ["", f"searched {len(results)} collections; {len(hits)} had hits. Pass a ref to read or cite as is."]
        others = sorted(set(hits) - {name for name, _ in shown}, key=lambda n: -score(n, hits[n][0]))
        if others:
            lines.append(f"also with hits (search with collection=): {', '.join(others)}")
        reasons: dict[str, list[str]] = {}
        for name, why in sorted(failed.items()):
            reasons.setdefault(why, []).append(name)
        for why, names in reasons.items():
            lines.append(f"skipped {', '.join(names)}: {why}")
        return "\n".join(lines) + "\n"

    # -- the other shared tools

    def listed(self, verb: str, collection: str, arguments: Mapping[str, Any]) -> str:
        member = self.member(collection)
        tool = self.tool(member, verb)
        known = tool.parameters.get("properties", {})
        taken = {k: v for k, v in arguments.items() if v not in (None, "", 0) and k in known}
        ignored = sorted(k for k, v in arguments.items() if v not in (None, "", 0) and k not in known)
        if ignored:
            raise LibError(
                f"{member.name} {verb} takes no {', '.join(ignored)}",
                f"its arguments: {', '.join(known) or 'none'}",
            )
        return _headed(member.name, _run(tool, taken), hits=False)

    def describe(self, collection: str, tool: str | None = None) -> str:
        member = self.member(collection)
        if tool is None:
            lines = [f"{member.name}: {member.title}. Call these with call(collection, tool, arguments)."]
            for verb, found in sorted(member.tools.items()):
                required = set(found.parameters.get("required", []))
                known = found.parameters.get("properties", {})
                parameters = ", ".join(p if p in required else f"{p}?" for p in known)
                first = " ".join(found.description.split("\n\n")[0].split())
                lines.append(f"{verb}({parameters})  {first[:160]}")
            for verb, name in sorted(member.held.items()):
                lines.append(f"{verb}: not read-only; call the tool {name}")
            return "\n".join(lines) + "\n"
        found = self.tool(member, tool.removeprefix(f"{member.name}_"))
        schema = json.dumps(found.parameters, separators=(",", ":"), ensure_ascii=False)
        return f"{found.name}\n{found.description.strip()}\n\narguments: {schema}\n"

    def call(self, collection: str, tool: str, arguments: Mapping[str, Any] | None = None) -> str:
        member = self.member(collection)
        verb = tool.removeprefix(f"{member.name}_")
        if member.name == "primarysource" or verb == "accept_terms":
            raise LibError("accepting terms is not done through call", f"call the tool {member.name}_accept_terms")
        given = dict(arguments or {})
        found = self.tool(member, verb)
        first = _first_parameter(found)
        value = given.get(first)
        if first in ("ref", "doc", "set_ref") and isinstance(value, str) and value.startswith(f"{member.name}:"):
            try:
                return _headed(member.name, _run(found, given))
            except Exception:  # noqa: BLE001 - try without the collection in front
                given[first] = value.removeprefix(f"{member.name}:")
        return _headed(member.name, _run(found, given))


def _headed(collection: str, text: str, *, hits: bool = True) -> str:
    """A result whose lines hold refs of one collection, with a line saying how to pass them back."""
    head = f"[{collection}] a ref from here is passed back as {collection}:<ref>"
    return f"{head}\n\n{qualify_text(collection, text, hits=hits)}"


def instructions(names: Iterable[str]) -> str:
    head = (
        "Primary sources (standards, specifications, manuals, source trees, registries) in many collections, "
        "read and cited by ref.\n"
        "Loop: search('<words>') -> read(ref) -> cite(ref). Every search hit starts with a ref '<collection>:...'; "
        "pass it unchanged. Quote only text you have read, and give the cite: line.\n"
        "search without collection asks every collection and takes a few seconds; name one when you know it. "
        "Its 'skipped' lines say which were not asked and why, so no hits there is not proof of absence.\n"
        "collections(query='topic') finds a collection and its ref syntax. outline, docs and info list what one "
        "holds. describe(collection) lists its other operations (registry lookups, grep, compare, status); run "
        "them with call(collection, tool, arguments).\n"
        "A missing corpus or index is an error whose 'action:' line is the command the owner runs.\n"
        "Collections: "
    )
    listed = ", ".join(sorted(names))
    room = INSTRUCTIONS_MAX - len(head) - 1
    if len(listed) > room:
        listed = listed[: room - 30].rsplit(", ", 1)[0] + ", and more: see collections()"
    return head + listed + "\n"


def install(
    server: Any, served: Sequence[scaffold.Served], skipped: Mapping[str, str], *, seconds: float = SEARCH_SECONDS
) -> Router:
    """Replace the tools of the composed `server` with the generic ones, keeping under their own names the tools
    that may not be reached through them."""
    from mcp.types import ToolAnnotations

    members: dict[str, Member] = {}
    held: dict[str, Any] = {}
    listed = {tool.name: tool for tool in server._tool_manager.list_tools()}
    for item in served:
        member = Member(item.name, item.title, str(item.server.instructions or ""), {})
        read_only = settings.read_only(item.name)
        for own in item.server._tool_manager.list_tools():
            name = scaffold.public_name(item.name, own.name)
            verb = name.removeprefix(f"{item.name}_")
            tool = listed[name]
            safe = tool.annotations is not None and tool.annotations.read_only_hint
            if verb != "accept_terms" and (safe or read_only):
                member.tools[verb] = tool
            else:
                member.held[verb] = name
                held[name] = tool
        members[item.name] = member
    others = {n: why for n, why in skipped.items() if n not in members}
    for name in registry.available():
        if name not in members:
            others.setdefault(name, "not named with --collection")
    router = Router(members, others, seconds)

    def collections(query: str | None = None) -> str:
        """Find a collection: those matching the topic words, with its ref syntax and status. Without query, every
        served collection's id and title."""
        return router.collections(query)

    def search(query: str, collection: str | None = None, limit: int = 10, start: int = 0) -> str:
        """Search by keywords. Without collection, every collection is searched and their best hits are interleaved.
        Each hit starts with a ref for read and cite. start pages one collection's results ('next: start=N')."""
        return router.search(query, collection, limit, start)

    def read(ref: str, collection: str | None = None, max_tokens: int = 2000) -> str:
        """Read the text a ref names, e.g. 'rfc:RFC9110§15.5'. collection is only needed for a ref without its
        '<collection>:' in front. A 'next:' line holds the ref of the next page: pass it as ref."""
        member, text = router.by_ref("read", ref, collection, {"max_tokens": max_tokens})
        return qualify_text(member.name, text, hits=False)

    def outline(ref: str, collection: str | None = None, start: int = 0) -> str:
        """List the sections of a document: ref is '<collection>:<document>', or a document with collection."""
        member, text = router.by_ref("outline", ref, collection, {"start": start} if start else {})
        return _headed(member.name, text, hits=False)

    def cite(ref: str, collection: str | None = None) -> str:
        """The citation string for a ref, with the hash of the text cited where the collection gives one."""
        return router.by_ref("cite", ref, collection, {})[1]

    def docs(collection: str, filter: str | None = None, start: int = 0) -> str:
        """List a collection's documents. filter narrows by id prefix or words where the collection allows it."""
        tools = router.member(collection).tools
        # a fetched-document collection lists what it holds with `status`
        status = tools.get("status")
        verb = "status" if "docs" not in tools and status and not status.parameters.get("required") else "docs"
        known = tools[verb].parameters.get("properties", {}) if verb in tools else {}
        key = next((k for k in ("prefix", "filter") if k in known), "filter")
        return router.listed(verb, collection, {key: filter, "start": start})

    def info(collection: str, doc: str | None = None) -> str:
        """A document's title, date, status, address and hash. Check the status before quoting."""
        found = router.member(collection).tools.get("info")
        first = _first_parameter(found) if found else "doc"
        if doc and doc.startswith(f"{collection}:"):
            doc = doc.removeprefix(f"{collection}:")
        return router.listed("info", collection, {first or "doc": doc})

    def describe(collection: str, tool: str | None = None) -> str:
        """List a collection's operations (lookups, grep, compare, status and the rest), or with tool the full
        description and argument schema of one. Run them with call."""
        return router.describe(collection, tool)

    def call(collection: str, tool: str, arguments: dict[str, Any] | None = None) -> str:
        """Run one operation that describe(collection) lists, with its arguments as an object. Read-only ones only."""
        return router.call(collection, tool, arguments)

    functions: tuple[Callable[..., str], ...] = (
        collections,
        search,
        read,
        outline,
        cite,
        docs,
        info,
        describe,
        call,
    )
    server._tool_manager._tools.clear()
    scaffold.add_tools(
        server,
        functions,
        annotations=ToolAnnotations(
            read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False
        ),
    )
    server._tool_manager._tools.update(held)
    server._lowlevel_server.instructions = instructions(members)
    return router
