"""`primarysource manual`: sources the owner fetches on purpose, one command at a time (docs/manual-sources.md).

Some publishers' terms or robots rules do not allow a script to collect their files for you, and some say nothing
about it. For those, nothing is fetched by a collection, by a test or by an agent. This module is the owner's own
tool, with two ways in:

- `manual fetch NAME` for a source whose robots.txt and terms leave a plain, polite fetch open: it reads the
  host's robots.txt first, honours its rules and its `Crawl-delay`, makes one request per interval through the
  pinned `fetch.Fetcher`, and records the size and sha256 of what arrived;
- `manual add NAME FILE` for a source that must be fetched by hand in a browser: it takes the file you saved,
  records its size and sha256, and puts it in the same place.

Both refuse until you set the source's own `PRIMARYSOURCE_MANUAL_<NAME>_ACCEPT_TERMS` (`terms.py`), and both write
under `<home>/manual/<name>/` beside a `manifest.json`. Nothing here parses a document; it says which collection
reads it, if one does.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from primarysource import fetch, terms
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write, sha256, sha256_file
from primarysource.home import collection_home

__all__ = ["SOURCES", "File", "RobotRules", "Source", "add", "fetch_source", "main", "parse_robots", "safe_name"]

MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_CRAWL_DELAY = 60.0
"""A longer `Crawl-delay` than this is read as this: a robots.txt cannot park the importer for a day."""
ROBOTS_AGENT = "primarysource-importer"
"""The product token the User-Agent starts with, which is what a robots.txt group is matched against."""


@dataclass(frozen=True, slots=True)
class File:
    """One file a source consists of: where it is, what to call it on disk, and its size if known (for the report)."""

    url: str
    name: str
    size: int | None = None


@dataclass(frozen=True, slots=True)
class Source:
    """`mode` is `fetch` (a plain, polite fetch is open) or `by-hand` (`why` says what stands in the way).
    `collection` is the collection that reads the files, or empty when none does yet."""

    name: str
    title: str
    publisher: str
    page: str
    files: tuple[File, ...]
    mode: str
    why: str
    collection: str = ""

    @property
    def terms(self) -> terms.Terms:
        return terms.Terms(f"manual_{self.name}", self.publisher, None)

    @property
    def hosts(self) -> tuple[str, ...]:
        return tuple(sorted({urllib.parse.urlsplit(f.url).hostname or "" for f in self.files}))


SOURCES: dict[str, Source] = {
    s.name: s
    for s in (
        Source(
            "ecma424",
            "ECMA-424: CycloneDX bill of materials specification, 2nd edition (December 2025)",
            "Ecma International",
            "https://ecma-international.org/publications-and-standards/standards/ecma-424/",
            (
                File(
                    "https://ecma-international.org/wp-content/uploads/ECMA-424_2nd_edition_december_2025.pdf",
                    "ECMA-424_2nd_edition_december_2025.pdf",
                    4_111_756,
                ),
            ),
            "fetch",
            "its robots.txt asks only for a crawl delay (read 2026-12-16); its terms were not read",
            collection="",
        ),
        Source(
            "upnp_arch",
            "UPnP Device Architecture 2.0 (Open Connectivity Foundation)",
            "Open Connectivity Foundation",
            "https://openconnectivity.org/developer/specifications/upnp-resources/upnp/",
            (),
            "by-hand",
            "the site's terms of use bar a robot or other automatic device, and the legal notice prohibits copying",
        ),
        Source(
            "pcsc",
            "PC/SC Workgroup specifications, parts 1 to 10",
            "PC/SC Workgroup",
            "https://pcscworkgroup.com/specifications/download/",
            (),
            "by-hand",
            "its legal page withholds reproduction without written consent and grants no licence",
        ),
        Source(
            "sec",
            "SECG SEC 1 and SEC 2 (elliptic curve cryptography)",
            "Standards for Efficient Cryptography Group",
            "https://www.secg.org/",
            (),
            "by-hand",
            "the site shows no licence text and the terms inside the PDFs were not read",
        ),
        Source(
            "c706",
            "DCE 1.1: Remote Procedure Call (C706)",
            "The Open Group",
            "https://pubs.opengroup.org/onlinepubs/9629399/",
            (),
            "by-hand",
            "its front matter withholds storage in a retrieval system without permission",
        ),
        Source(
            "linux_abi",
            "GNU and Linux extensions to the System V gABI",
            "the x86-psABIs maintainers",
            "https://gitlab.com/x86-psABIs/Linux-ABI",
            (),
            "by-hand",
            "the repository has no licence file and GitLab's robots.txt disallows raw file paths",
        ),
    )
}


@dataclass(frozen=True, slots=True)
class RobotRules:
    """The rules of the robots.txt group that applies to `ROBOTS_AGENT`: the groups that name it exactly, else `*`."""

    rules: tuple[tuple[bool, str], ...] = ()
    crawl_delay: float = 0.0

    def allows(self, target: str) -> bool:
        """RFC 9309: `target` is the path and query, the longest matching rule wins, and Allow wins a tie. `*` and
        a final `$` are patterns. Both sides are compared as percent-encoded octets."""
        wanted = _octets(target)
        best, allowed = -1, True
        for allow, pattern in self.rules:
            if not pattern or not _pattern(pattern).match(wanted):
                continue
            if len(pattern) > best or (len(pattern) == best and allow):
                best, allowed = len(pattern), allow
        return allowed


_SAFE = "".join(chr(c) for c in range(33, 127))


def _octets(text: str) -> str:
    """Percent-encode what is not printable ASCII and upper-case the hex of what already is encoded."""
    return urllib.parse.quote(re.sub(r"%[0-9a-fA-F]{2}", lambda m: m.group().upper(), text), safe=_SAFE)


def _pattern(rule: str) -> re.Pattern[str]:
    body = re.escape(_octets(rule)).replace(r"\*", ".*")
    return re.compile(body[:-2] + "$" if body.endswith(r"\$") else body)


def parse_robots(text: str | None) -> RobotRules:
    """The rules that bind us. No robots.txt (`None`) leaves everything open (RFC 9309 §2.3.1.3)."""
    if text is None:
        return RobotRules()
    groups: list[tuple[list[str], list[tuple[bool, str]], float]] = []
    agents: list[str] = []
    rules: list[tuple[bool, str]] = []
    delay = 0.0
    open_group = False
    for raw in text.lstrip("\ufeff").splitlines():
        line = raw.split("#", 1)[0].strip()
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if open_group:
                groups.append((agents, rules, delay))
                agents, rules, delay, open_group = [], [], 0.0, False
            agents.append(value.lower())
        elif key in ("allow", "disallow"):
            open_group = True
            rules.append((key == "allow", value))
        elif key == "crawl-delay":
            open_group = True
            try:
                delay = float(value)
            except ValueError:
                delay = 0.0
            if not math.isfinite(delay) or delay < 0:
                delay = 0.0
            delay = min(delay, MAX_CRAWL_DELAY)
    if agents:
        groups.append((agents, rules, delay))
    named = [g for g in groups if ROBOTS_AGENT in g[0]]
    chosen = named or [g for g in groups if "*" in g[0]]
    if not chosen:
        return RobotRules()
    return RobotRules(tuple(r for g in chosen for r in g[1]), max(g[2] for g in chosen))


def read_robots(fetcher: fetch.Fetcher, url: str) -> str | None:
    """The host's robots.txt through `fetcher` (same host only, network switches and interval applied), or None
    when it has none (a 4xx). A 5xx or no answer is an error: RFC 9309 treats an unreachable file as a refusal."""
    parts = urllib.parse.urlsplit(url)
    robots = f"https://{parts.hostname}/robots.txt"
    try:
        return fetcher.get(robots, 512 * 1024).decode("utf-8", "replace")
    except LibError as exc:
        code = re.search(r"HTTP (\d{3})", exc.message)
        if code and 400 <= int(code.group(1)) < 500:
            return None
        raise LibError(
            exc.message, "the host's robots.txt is unreachable, so nothing is fetched; try again later"
        ) from exc


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is refused, not followed: robots.txt was read for the address you gave, not for where it points."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def direct_transport(hosts: Sequence[str]) -> fetch.Transport:
    """urllib over https to `hosts`, following no redirect."""
    opener = urllib.request.build_opener(_NoRedirect)

    def get(url: str, max_bytes: int) -> bytes:
        fetch.check_url(url, hosts)
        request = urllib.request.Request(url, headers={"User-Agent": fetch.USER_AGENT})  # noqa: S310 - checked above
        try:
            with opener.open(request, timeout=fetch.TIMEOUT) as response:
                body: bytes = response.read(max_bytes + 1)
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400:
                raise LibError(
                    f"{url} redirects (HTTP {exc.code}); redirects are not followed",
                    "give the address it redirects to with --url, or save the file and run: primarysource manual add",
                ) from exc
            raise LibError(
                f"{url}: HTTP {exc.code}", "retry later, or save the file and run: primarysource manual add"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LibError(f"{url}: {exc}", "check the network, then run the command again") from exc
        return body

    return get


def manual_home(environ: Mapping[str, str] | None = None) -> Path:
    return collection_home("manual", environ=environ)


def _stored(folder: Path) -> dict[str, dict[str, object]]:
    """The manifest's files: name -> size, sha256 and where they came from."""
    path = folder / "manifest.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LibError(f"{path} is unreadable: {exc}", "delete it and run the command again") from exc
    files = data.get("files") if isinstance(data, dict) else None
    return {str(k): v for k, v in files.items() if isinstance(v, dict)} if isinstance(files, dict) else {}


def _record(folder: Path, name: str, entry: dict[str, object]) -> None:
    files = _stored(folder)
    files[name] = entry
    atomic_write(folder / "manifest.json", (json.dumps({"files": files}, indent=2, sort_keys=True) + "\n").encode())


def _source(name: str) -> Source:
    try:
        return SOURCES[name]
    except KeyError:
        raise LibError(f"no manual source named {name!r}", f"one of: {', '.join(SOURCES)}") from None


def _gate(source: Source, home: Path, what: str, environ: Mapping[str, str] | None) -> None:
    terms.require_accepted(source.terms, home, what, environ)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


_RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?")


def safe_name(name: str) -> str:
    """`name` if it can be a file in a source's folder on any system; else a `LibError`. The manifest, a dot file, a
    partial download and a Windows device name are not usable."""
    bad = (
        not name
        or name != name.strip()
        or name.startswith(".")
        or name.endswith(".")
        or any(c in name for c in '<>:"/\\|?*\x00')
        or name.lower() in ("manifest.json",)
        or name.lower().endswith((".part", ".lock"))
        or _RESERVED.fullmatch(name) is not None
    )
    if bad:
        raise LibError(
            f"{name!r} is not a usable file name",
            "save the file under another name and use: primarysource manual add",
        )
    return name


def _target(url: str) -> tuple[str, str, str]:
    """The host, the file name and the path-and-query that robots.txt is matched against. A dot segment is refused:
    the server would resolve it to a different path than the one robots.txt was checked for."""
    parts = urllib.parse.urlsplit(url)
    path = parts.path or "/"
    if any(urllib.parse.unquote(segment) in (".", "..") for segment in path.split("/")):
        raise LibError(f"{url} has a dot segment in its path", "give the address without . or .. in it")
    name = safe_name(urllib.parse.unquote(path.rsplit("/", 1)[-1]))
    return parts.hostname or "", name, path + (f"?{parts.query}" if parts.query else "")


def fetch_source(
    name: str,
    *,
    environ: Mapping[str, str] | None = None,
    transport: fetch.Transport | None = None,
    robots: Callable[[str], str | None] | None = None,
    home: Path | None = None,
    sleep: Callable[[float], None] = time.sleep,
    urls: Sequence[str] = (),
) -> list[str]:
    """Fetch every file of a `fetch` source, politely. Returns report lines. Refuses a `by-hand` source with no
    address from the owner, an unaccepted one, a file robots.txt disallows (checked for every file before the first
    is fetched), a redirect, and a body larger than `MAX_FILE_BYTES`.

    `urls` are file addresses the owner supplies: a `by-hand` source is fetched from them (never from addresses this
    module guesses), because fetching a file you could have saved from the page is the owner's call. robots.txt and
    the terms variable still apply; the publisher's own terms are the owner's to weigh. A `fetch` source takes
    addresses on its own hosts only."""
    source = _source(name)
    base = home if home is not None else manual_home(environ)
    if source.mode != "fetch" and not urls:
        raise LibError(
            f"{name} is not fetched without an address from you: {source.why}",
            "give the file's address with --url (your call; robots.txt is still checked), or save it from "
            f"{source.page} and run: primarysource manual add {name} <file>",
        )
    _gate(source, base / name, f"fetching {name}", environ)
    folder = base / name
    files = tuple(File(u, "") for u in urls) or source.files
    plan: list[tuple[File, str, str, str]] = []
    for item in files:
        host, file_name, target = _target(item.url)
        if urls and source.files and host not in source.hosts:
            raise LibError(
                f"{host} is not a host of {name}", f"use an address on {', '.join(source.hosts)}, or: manual add"
            )
        plan.append((item, host, item.name or file_name, target))
    names = [entry[2] for entry in plan]
    if len(set(names)) != len(names):
        raise LibError(
            "two of the addresses end in the same file name",
            "fetch them one at a time, or save them under other names",
        )
    hosts = tuple(sorted({entry[1] for entry in plan}))
    transport = transport or direct_transport(hosts)
    rules: dict[str, RobotRules] = {}
    fetchers: dict[str, fetch.Fetcher] = {}
    for item, host, _file_name, target in plan:
        if host not in rules:
            probe = fetch.Fetcher(hosts, transport, sleep=sleep, environ=environ)
            text = robots(item.url) if robots is not None else read_robots(probe, item.url)
            rules[host] = parse_robots(text)
            interval = max(fetch.MIN_INTERVAL, rules[host].crawl_delay)
            fetchers[host] = fetch.Fetcher(hosts, transport, sleep=sleep, min_interval=interval, environ=environ)
            if robots is None:
                sleep(interval)
        if not rules[host].allows(target):
            raise LibError(
                f"{host}/robots.txt disallows {target} for {ROBOTS_AGENT}",
                f"nothing was fetched; get it from {source.page}, then: primarysource manual add {name} <file>",
            )
    out: list[str] = []
    for item, host, file_name, _target_path in plan:
        body = fetchers[host].get(item.url, MAX_FILE_BYTES)
        digest = sha256(body)
        seen = _stored(folder).get(file_name)
        atomic_write(folder / file_name, body)
        _record(folder, file_name, {"url": item.url, "size": len(body), "sha256": digest, "fetched": _now()})
        changed = isinstance(seen, dict) and seen.get("sha256") not in (None, digest)
        out.append(
            f"{file_name}: {len(body)} bytes, sha256 {digest}"
            + (" (differs from the copy fetched before)" if changed else "")
        )
    out.append(f"stored in {folder}")
    out.append(_next_step(source))
    return out


def add(
    name: str,
    file: Path,
    *,
    environ: Mapping[str, str] | None = None,
    home: Path | None = None,
) -> list[str]:
    """Record a file the owner saved by hand: copied into the source's folder, with its size and sha256."""
    source = _source(name)
    base = home if home is not None else manual_home(environ)
    _gate(source, base / name, f"adding a file to {name}", environ)
    if not file.is_file():
        raise LibError(f"{file} is not a file", "give the path of the file you saved")
    file_name = safe_name(file.name)
    if file.stat().st_size > MAX_FILE_BYTES:
        raise LibError(f"{file.name} is over {MAX_FILE_BYTES} bytes", "")
    folder = base / name
    target = folder / file_name
    try:
        if not (target.exists() and target.samefile(file)):
            atomic_write(target, file.read_bytes())
        digest = sha256_file(target)
        size = target.stat().st_size
        _record(folder, file_name, {"source": "by hand", "size": size, "sha256": digest, "added": _now()})
    except OSError as exc:
        raise LibError(
            f"could not store {file_name}: {exc}", "check the folder is writable and the disk has room"
        ) from exc
    return [f"{file_name}: {size} bytes, sha256 {digest}", f"stored in {folder}", _next_step(source)]


def _next_step(source: Source) -> str:
    if source.collection:
        return f"import with: primarysource {source.collection} import"
    return "no collection reads this yet: it is stored, and nothing more happens to it"


def describe(source: Source, home: Path) -> list[str]:
    stored = _stored(home / source.name)
    lines = [f"{source.name}: {source.title}", f"  publisher: {source.publisher}", f"  page: {source.page}"]
    if source.mode == "fetch":
        lines.append(f"  mode: fetch (a script may fetch it, politely; {source.why})")
        lines += [f"  file: {f.url}" + (f" ({f.size} bytes)" if f.size else "") for f in source.files]
        lines.append(f"  run: primarysource manual fetch {source.name}")
    else:
        lines.append(f"  mode: by hand ({source.why})")
        lines.append(
            f"  run: primarysource manual fetch {source.name} --url <address> (your call; robots.txt is checked)"
        )
        lines.append(f"  or:  save the file from the page, then primarysource manual add {source.name} <file>")
    lines.append(f"  before either: read the publisher's terms, then set {source.terms.variable}=1")
    lines.append(f"  stored: {len(stored)} file(s) in {home / source.name}" if stored else "  stored: nothing yet")
    lines.append(f"  then: {_next_step(source)}")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="primarysource manual", description=__doc__.split("\n\n")[0] if __doc__ else ""
    )
    commands = parser.add_subparsers(dest="verb", required=True)
    commands.add_parser("list", help="the sources you fetch yourself, and whether each is stored")
    show = commands.add_parser("show", help="where a source is, why it is manual, and what to run")
    show.add_argument("name")
    get = commands.add_parser(
        "fetch", help="fetch a source politely (robots.txt first); you run this, nothing else does"
    )
    get.add_argument("name")
    get.add_argument("--url", action="append", default=[], help="a file's address (needed for a by-hand source)")
    put = commands.add_parser("add", help="record a file you saved by hand from the source's page")
    put.add_argument("name")
    put.add_argument("file", type=Path)
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        home = manual_home()
        if args.verb == "list":
            for source in SOURCES.values():
                stored = _stored(home / source.name)
                print(f"{source.name:10} {source.mode:8} {'stored' if stored else '-':7} {source.title}")
        elif args.verb == "show":
            print("\n".join(describe(_source(args.name), home)))
        elif args.verb == "fetch":
            print("\n".join(fetch_source(args.name, urls=args.url)))
        else:
            print("\n".join(add(args.name, args.file)))
    except LibError as exc:
        print(exc.as_text())
        return 1
    return 0
