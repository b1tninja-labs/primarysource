"""`primarysource <name> fetch`: a confirmed, polite download of one publisher PDF into a local-PDF home.

What it does, in this order, and where it stops:

1. the collection's terms gate (`terms.require_accepted`): without the owner's assertion nothing touches the network;
2. the document must have a `Source` with no `refusal`, and a URL on that source's `hosts` (`--url` for a source the
   collection could not name a verified URL for); anything else is refused with the reason;
3. `robots.txt` of the host is read and obeyed, then one `HEAD` request reports the size and type. A login, a
   registration form, a paywall, a CAPTCHA or a members-only page is recognised by its status, its redirect, or by
   serving a page where a PDF was promised, and is refused with an explanation, never worked around;
4. the file name, the URL and the size are printed, and **nothing is downloaded** until `--yes` is on the command
   line or the owner answers yes at an interactive prompt (a non-interactive run without `--yes` stops here);
5. the body is streamed to `<name>.part`, must start `%PDF-` and match the size the `HEAD` reported, and is moved
   into the home; `sources.json` in the home records the URL, the UTC time, the size and the sha256;
6. the file is imported (`store.import_file`).

One process, one request at a time, at most one request per second to the host (`MIN_INTERVAL`). The network
settings (`PRIMARYSOURCE_NETWORK`, `PRIMARYSOURCE_<NAME>_NETWORK`) apply as everywhere else.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from http.client import HTTPMessage
from pathlib import Path
from typing import IO, Any

from primarysource import terms
from primarysource.errors import LibError
from primarysource.fetch import MIN_INTERVAL, TIMEOUT, USER_AGENT, _Guard, check_url
from primarysource.fsutil import atomic_write, bulk_lock
from primarysource.localpdf import store
from primarysource.localpdf.sources import Source
from primarysource.localpdf.spec import LocalPdfSpec
from primarysource.settings import require_network

MANIFEST = "sources.json"
MAX_BYTES = 1 << 30
"""A ceiling no standard reaches; a longer body is refused rather than stored."""
CHUNK = 1 << 16
WALL_WORDS = frozenset(
    {
        "login",
        "signin",
        "logon",
        "register",
        "signup",
        "captcha",
        "sso",
        "idp",
        "cas",
        "members",
        "member",
        "cart",
        "checkout",
        "paywall",
        "subscribe",
    }
)
"""Whole words of a redirect target's path (split at anything that is not a letter or digit) that mark a wall."""
PDF_TYPES = ("application/pdf", "application/octet-stream")


@dataclass(frozen=True, slots=True)
class Reply:
    """What an `Opener` returns: the status, the lower-cased headers, the URL after redirects, and the body."""

    status: int
    headers: Mapping[str, str]
    final_url: str
    body: IO[bytes]


Opener = Callable[[str, str], Reply]
"""(method, url) -> a reply. A 4xx or 5xx is a reply with that status, not an exception."""


class _KeepMethod(_Guard):
    """`_Guard`, and a redirected HEAD stays a HEAD on every supported Python (an older urllib sent a GET)."""

    def redirect_request(
        self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: HTTPMessage, newurl: str
    ) -> urllib.request.Request | None:
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and req.get_method() == "HEAD":
            new.method = "HEAD"
        return new


def urllib_opener(hosts: tuple[str, ...]) -> Opener:
    """The real opener: urllib over https, every redirect checked against `hosts`, no cookies, no credentials."""
    director = urllib.request.build_opener(_KeepMethod(hosts))

    def open_url(method: str, url: str) -> Reply:
        check_url(url, hosts)
        request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})  # noqa: S310
        try:
            response = director.open(request, timeout=TIMEOUT)
        except urllib.error.HTTPError as exc:
            headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
            return Reply(exc.code, headers, url, exc)
        except (urllib.error.URLError, OSError) as exc:
            raise LibError(f"{url}: {exc}", "check the network and try again") from exc
        headers = {k.lower(): v for k, v in response.headers.items()}
        return Reply(int(response.status), headers, str(response.geturl()), response)

    return open_url


@dataclass(frozen=True, slots=True)
class Preflight:
    """What is known about a file before any byte of it is requested."""

    url: str
    size: int
    content_type: str


class Pacer:
    """At most one request per `interval` seconds, whichever kind it is."""

    def __init__(
        self,
        interval: float = MIN_INTERVAL,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._interval, self._clock, self._sleep = interval, clock, sleep
        self._last: float | None = None
        self.requests = 0

    def wait(self) -> None:
        if self._last is not None:
            gap = self._last + self._interval - self._clock()
            if gap > 0:
                self._sleep(gap)
        self._last = self._clock()
        self.requests += 1


def _wall(name: str, source: Source, why: str) -> LibError:
    return LibError(
        f"{source.label}: the publisher does not offer it without a step this tool will not take ({why})",
        f"get the PDF yourself from the publisher, then: primarysource {name} import <file> --accept-terms",
    )


def resolve(spec: LocalPdfSpec, key: str, url: str | None) -> tuple[Source, str]:
    """The source called `key` and the URL to fetch, or a `LibError` that says why nothing can be fetched."""
    found = next((s for s in spec.sources if s.key == key), None)
    if found is None:
        keys = ", ".join(s.key for s in spec.sources) or "none"
        raise LibError(f"the {spec.name} collection has no source called {key!r} (known: {keys})", "")
    if found.refusal:
        raise LibError(
            f"{found.label} is not fetched: {found.refusal}",
            f"import your own copy: primarysource {spec.name} import <file> --accept-terms",
        )
    chosen = url or found.url
    if chosen is None:
        raise LibError(
            f"{found.label}: this collection holds no verified public URL for it",
            f"open the publisher's page, and if it offers the PDF without a login, pass its address: "
            f"primarysource {spec.name} fetch {found.key} --url <https://...> "
            f"(hosts: {', '.join(found.hosts) or 'none'}); "
            f"otherwise import your own copy: primarysource {spec.name} import <file> --accept-terms",
        )
    check_url(chosen, found.hosts)
    return found, chosen


def _robots_allows(opener: Opener, pacer: Pacer, url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    robots = f"{parts.scheme}://{parts.netloc}/robots.txt"
    pacer.wait()
    reply = opener("GET", robots)
    with reply.body:
        if reply.status in (404, 410):
            return
        if reply.status != 200:
            raise LibError(
                f"{robots}: HTTP {reply.status}", "robots.txt could not be read, so nothing is fetched from this host"
            )
        lines = reply.body.read(512 * 1024).decode("utf-8", "replace").splitlines()
    rules = urllib.robotparser.RobotFileParser()
    rules.parse(lines)
    if not rules.can_fetch(USER_AGENT, url):
        raise LibError(f"{robots} forbids fetching {url}", "this tool obeys robots.txt; get the file in a browser")


def preflight(name: str, source: Source, url: str, opener: Opener, pacer: Pacer) -> Preflight:
    """Read robots.txt, then `HEAD` the URL. Refuse a wall; report the size and type of a PDF."""
    _robots_allows(opener, pacer, url)
    pacer.wait()
    reply = opener("HEAD", url)
    reply.body.close()
    final = urllib.parse.urlsplit(reply.final_url)
    check_url(reply.final_url, source.hosts)
    if reply.status in (401, 402, 403, 407):
        raise _wall(name, source, f"HTTP {reply.status}: sign-in, payment or membership is required")
    if reply.status != 200:
        raise LibError(f"{url}: HTTP {reply.status}", "nothing was downloaded; check the address")
    if WALL_WORDS & set(re.split(r"[^a-z0-9]+", (final.path + " " + final.query).lower())):
        raise _wall(name, source, f"it redirects to {final.path}, which looks like a sign-in or registration page")
    content_type = reply.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in PDF_TYPES:
        raise _wall(name, source, f"it serves {content_type or 'something that is not declared'}, not a PDF")
    length = reply.headers.get("content-length", "").strip()
    if not length.isdigit():
        raise LibError(
            f"{url}: the publisher did not report a size",
            "nothing was downloaded: a size must be shown before you confirm",
        )
    if reply.final_url != url:
        _robots_allows(opener, pacer, reply.final_url)
    return Preflight(reply.final_url, int(length), content_type)


def describe(source: Source, url: str, pre: Preflight) -> str:
    size = f"{pre.size:,} bytes"
    note = f"\n  terms: {source.terms_note}" if source.terms_note else ""
    return f"  file: {source.file_name}\n  from: {pre.url}\n  size: {size}{note}"


def _read(reply: Reply, url: str) -> bytes:
    try:
        return reply.body.read(CHUNK)
    except (OSError, http.client.HTTPException) as exc:
        raise LibError(f"{url}: the transfer failed ({exc})", "nothing was stored; run the command again") from exc


def _download(opener: Opener, pacer: Pacer, url: str, pre: Preflight, dest: Path) -> tuple[int, str]:
    part = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    size = 0
    pacer.wait()
    reply = opener("GET", url)
    try:
        if reply.status != 200:
            raise LibError(f"{url}: HTTP {reply.status}", "nothing was stored")
        if reply.final_url != url:
            raise LibError(f"{url} redirected to {reply.final_url}, which was not checked", "nothing was stored")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with part.open("wb") as out:
            head = b""
            while chunk := _read(reply, url):
                if len(head) < 5:
                    head += chunk[: 5 - len(head)]
                    if len(head) >= 5 and head != b"%PDF-":
                        raise LibError(f"{url} did not send a PDF", "it may be a page behind a login; nothing stored")
                size += len(chunk)
                if size > MAX_BYTES or size > pre.size:
                    raise LibError(f"{url} sent more than the {pre.size} bytes it announced", "")
                digest.update(chunk)
                out.write(chunk)
        if head != b"%PDF-" and size:
            raise LibError(f"{url} did not send a PDF", "it may be a page behind a login; nothing was stored")
        if size == 0 or size != pre.size:
            raise LibError(f"{url} sent {size} bytes, the HEAD reply said {pre.size}", "run the command again")
        os.replace(part, dest)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    finally:
        reply.body.close()
    return size, digest.hexdigest()


def _manifest(home: Path) -> dict[str, Any]:
    """The records so far. A manifest that cannot be read is an error, never an empty one: it would be overwritten."""
    path = home / MANIFEST
    if not path.exists():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LibError(
            f"{path} cannot be read ({exc})", "repair or move it; it holds the record of earlier fetches"
        ) from exc
    if not isinstance(loaded, dict) or not isinstance(loaded.get("files", {}), dict):
        raise LibError(f"{path} is not a manifest this tool wrote", "repair or move it")
    return loaded


def _record(home: Path, source: Source, url: str, size: int, sha256: str) -> None:
    manifest = _manifest(home)
    manifest.setdefault("files", {})[source.file_name] = {
        "url": url,
        "fetched": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "size": size,
        "sha256": sha256,
    }
    atomic_write(home / MANIFEST, (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def listing(spec: LocalPdfSpec) -> str:
    """What `fetch` with no key says: each source and whether it can be fetched."""
    if not spec.sources:
        return f"the {spec.name} collection has no download source: primarysource {spec.name} import <file>"
    rows = []
    for s in spec.sources:
        if s.refusal:
            state = f"never fetched: {s.refusal}"
        elif s.url:
            state = f"{s.url}"
        else:
            state = "no verified URL; pass --url (see the error for hosts)"
        rows.append(f"{s.key}\t{s.file_name}\t{s.label}\n    {state}")
    return "\n".join(rows)


def _stdout(text: str) -> None:
    sys.stdout.write(text + "\n")


def run_fetch(
    spec: LocalPdfSpec,
    home: Path,
    key: str | None,
    *,
    url: str | None = None,
    yes: bool = False,
    opener: Opener | None = None,
    pacer: Pacer | None = None,
    interactive: bool | None = None,
    ask: Callable[[str], str] = input,
    out: Callable[[str], None] = _stdout,
    environ: Mapping[str, str] | None = None,
) -> int:
    """The whole command. Returns 0; every refusal is a `LibError`."""
    if key is None:
        out(listing(spec))
        return 0
    terms.require_accepted(spec.terms, home, f"the {spec.name} fetch", environ)
    source, chosen = resolve(spec, key, url)
    require_network(chosen, spec.name, None, environ)
    with _locked(home):
        return _fetch_locked(
            spec,
            home,
            source,
            chosen,
            yes,
            opener or urllib_opener(source.hosts),
            pacer or Pacer(),
            interactive,
            ask,
            out,
            environ,
        )


def _fetch_locked(
    spec: LocalPdfSpec,
    home: Path,
    source: Source,
    chosen: str,
    yes: bool,
    opener: Opener,
    pacer: Pacer,
    interactive: bool | None,
    ask: Callable[[str], str],
    out: Callable[[str], None],
    environ: Mapping[str, str] | None,
) -> int:
    dest = home / source.file_name
    if dest.exists():
        raise LibError(
            f"{dest} already exists",
            f"it may be your own copy: primarysource {spec.name} import, or move it away and fetch again",
        )
    _manifest(home)
    pre = preflight(spec.name, source, chosen, opener, pacer)
    out(describe(source, chosen, pre))
    if not yes:
        tty = sys.stdin.isatty() if interactive is None else interactive
        if not tty:
            raise LibError(
                "nothing was downloaded: a download needs your explicit yes",
                "read the file name, source and size above; to download, run the same command with --yes",
            )
        if ask("download this file? [y/N] ").strip().lower() not in ("y", "yes"):
            raise LibError("nothing was downloaded: you did not answer yes", "")
    size, sha256 = _download(opener, pacer, pre.url, pre, dest)
    _record(home, source, pre.url, size, sha256)
    done = store.import_file(spec, home, dest, environ=environ)
    out(f"stored {dest.name}: {size:,} bytes, sha256 {sha256}")
    out(f"imported {spec.name}:{done.doc} ({done.label}): {done.sections} sections from {done.pages} pages")
    return 0


class _locked:
    """Create the home if need be, then hold its import lock for the whole fetch, requests included."""

    def __init__(self, home: Path) -> None:
        home.mkdir(parents=True, exist_ok=True)
        self._lock = bulk_lock(home, "import")

    def __enter__(self) -> object:
        return self._lock.__enter__()

    def __exit__(self, *exc: Any) -> bool | None:
        return self._lock.__exit__(*exc)
