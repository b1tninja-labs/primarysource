"""`primarysource <name> fetch`: a confirmed, polite download of one publisher PDF into a local-PDF home.

What it does, in this order, and where it stops:

1. the collection's terms gate (`terms.require_accepted`): without the owner's assertion nothing touches the network;
2. the document must have a `Source` with no `refusal`, and a URL on that source's `hosts` (`--url` for a source the
   collection could not name a verified URL for); anything else is refused with the reason;
3. `robots.txt` of the host is read and obeyed (`robots.py`), then one `HEAD` request reports the size and type. A
   login, a registration form, a paywall, a CAPTCHA or a members-only page is recognised by its status, its redirect,
   or by serving a page where a PDF was promised, and is refused with an explanation, never worked around;
4. the file name, the URL and the size are printed, and **nothing is downloaded** until `--yes` is on the command
   line or the owner answers yes at an interactive prompt (a non-interactive run without `--yes` stops here);
5. the body is streamed to `<name>.part`, must start `%PDF-` and match the size the `HEAD` reported, and is moved
   into the home; `sources.json` in the home records the URL, the UTC time, the size and the sha256;
6. the file is imported (`store.import_file`).

One process, one request at a time, at most one request per second to the host (`MIN_INTERVAL`). Requests to a host
are also spaced by the `Crawl-delay` of its `robots.txt`, redirects included, and one that asks for more than
`MAX_CRAWL_DELAY` seconds is refused, as `fetch.Fetcher` does. The network settings (`PRIMARYSOURCE_NETWORK`,
`PRIMARYSOURCE_<NAME>_NETWORK`) apply as everywhere else.
"""

from __future__ import annotations

import hashlib
import http.client
import http.cookiejar
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from http.client import HTTPMessage
from pathlib import Path
from typing import IO, Any

from primarysource import terms
from primarysource.errors import LibError
from primarysource.fetch import MIN_INTERVAL, TIMEOUT, USER_AGENT, Fetcher, _Guard, check_url, checking_redirects
from primarysource.fsutil import atomic_write, bulk_lock
from primarysource.localpdf import store
from primarysource.localpdf.sources import GuestForm, Source
from primarysource.localpdf.spec import LocalPdfSpec
from primarysource.robots import RobotRules, parse_robots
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
Poster = Callable[[str, bytes], Reply]
"""(url, form-encoded body) -> a reply, sharing the opener's cookies."""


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
    """The real opener: urllib over https, every redirect checked against `hosts`, no credentials."""
    return urllib_session(hosts)[0]


def urllib_session(hosts: tuple[str, ...]) -> tuple[Opener, Poster]:
    """An opener and a poster that share one in-memory cookie jar (a guest sign-in is a cookie); nothing is saved."""
    jar = http.cookiejar.CookieJar()
    director = urllib.request.build_opener(_KeepMethod(hosts), urllib.request.HTTPCookieProcessor(jar))

    def post(url: str, data: bytes) -> Reply:
        check_url(url, hosts)
        request = urllib.request.Request(  # noqa: S310
            url, data=data, method="POST", headers={"User-Agent": USER_AGENT}
        )
        return _send(director, request, url)

    def open_url(method: str, url: str) -> Reply:
        check_url(url, hosts)
        request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})  # noqa: S310
        return _send(director, request, url)

    return open_url, post


def _send(director: urllib.request.OpenerDirector, request: urllib.request.Request, url: str) -> Reply:
    try:
        response = director.open(request, timeout=TIMEOUT)
    except urllib.error.HTTPError as exc:
        headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
        return Reply(exc.code, headers, url, exc)
    except (urllib.error.URLError, OSError) as exc:
        raise LibError(f"{url}: {exc}", "check the network and try again") from exc
    headers = {k.lower(): v for k, v in response.headers.items()}
    return Reply(int(response.status), headers, str(response.geturl()), response)


@dataclass(frozen=True, slots=True)
class Preflight:
    """What is known about a file before any byte of it is requested."""

    url: str
    size: int | None
    """None only when the publisher sends no length and the source names a `max_bytes` cap."""
    content_type: str
    cap: int = 0


class Pacer:
    """The pace of a `fetch.Fetcher`, for this module's own requests: at most one per `interval` seconds, whichever
    kind it is, and a host's `Crawl-delay` between those to it."""

    def __init__(
        self,
        interval: float = MIN_INTERVAL,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._fetcher = Fetcher((), min_interval=interval, clock=clock, sleep=sleep)
        self.robots: dict[str, RobotRules] = {}
        """The parsed robots.txt of each host already read in this run (empty rules: the host has none)."""
        self.rejected_forms: set[str] = set()
        """The guest forms that were posted in this run and did not grant access: not posted again."""

    @property
    def requests(self) -> int:
        return self._fetcher.requests

    def wait(self, url: str) -> None:
        self._fetcher.pace(url)

    def pace_redirect(self, url: str) -> None:
        self._fetcher.pace_redirect(url)

    def heed_crawl_delay(self, url: str, seconds: float) -> None:
        self._fetcher.heed_crawl_delay(
            url, seconds, "nothing was requested; get the file in a browser and import your own copy"
        )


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
    if url and found.url and url != found.url:
        raise LibError(
            f"{found.label}: it has its own verified address, so --url is not accepted for it",
            f"leave out --url; a file from another address is imported: primarysource {spec.name} import <file>",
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
    host = parts.hostname or ""
    robots = f"{parts.scheme}://{parts.netloc}/robots.txt"
    rules = pacer.robots.get(host)
    if rules is None:
        pacer.wait(robots)
        with checking_redirects(pacer.pace_redirect):  # robots.txt itself is allowed, wherever it moved
            reply = opener("GET", robots)
        with reply.body:
            if reply.status in (404, 410):
                rules = RobotRules()
            elif reply.status == 200:
                text = reply.body.read(512 * 1024).decode("utf-8", "replace")
                rules = parse_robots(text, max_delay=math.inf)
            else:
                raise LibError(
                    f"{robots}: HTTP {reply.status}",
                    "robots.txt could not be read, so nothing is fetched from this host",
                )
        pacer.robots[host] = rules
    if not rules.allows((parts.path or "/") + (f"?{parts.query}" if parts.query else "")):
        raise LibError(f"{robots} forbids fetching {url}", "this tool obeys robots.txt; get the file in a browser")
    pacer.heed_crawl_delay(url, rules.crawl_delay)


class GuestSignIn:
    """The publisher's guest form, completed once from the owner's own environment variables.

    Used only when a `HEAD` answers with a page instead of a PDF and the source has a `GuestForm`: the page is read
    and must carry the form's marker; the owner's details and agreement are then read from `environ` (never
    invented, never printed, never written to the manifest); the owner must have said `--yes`; one POST follows.
    """

    def __init__(
        self, form: GuestForm, poster: Poster, environ: Mapping[str, str], yes: bool, file_name: str
    ) -> None:
        self._form, self._poster, self._environ, self._yes, self._file = form, poster, environ, yes, file_name
        self.sent = False

    def _value(self, variable: str) -> str:
        return (self._environ.get(variable) or "").strip()

    def sign_in(self, opener: Opener, pacer: Pacer, url: str, out: Callable[[str], None]) -> bool:
        form = self._form
        if self.sent:
            return False
        pacer.wait(url)
        page = opener("GET", url)
        with page.body:
            text = page.body.read(65536).decode("utf-8", "replace")
        if form.marker not in text:
            return False
        if form.action in pacer.rejected_forms:
            raise LibError(
                f"{form.action} did not grant access earlier in this run, so your details were not sent again",
                "get the file in a browser, then import it",
            )
        missing = [var for _f, var, needed in form.personal if needed and not self._value(var)]
        if missing:
            raise LibError(
                "the publisher asks for a guest sign-in and these of your details are not set: " + ", ".join(missing),
                "set them (environment or .env) to your own details: this tool never invents a person",
            )
        if self._value(form.agree_env).lower() not in terms.ACCEPT:
            raise LibError(
                f"the publisher asks you to agree to its guest notice ({form.notice_url}): {form.agree_env} is unset",
                f"read the notice; if you agree, set {form.agree_env}=1",
            )
        sent = [field for field, var, _n in form.personal if self._value(var)]
        out(f"  the publisher asks for a guest sign-in; your own details ({', '.join(sent)}) go to {form.action}")
        if not self._yes:
            raise LibError(
                "nothing was sent: submitting your details needs your explicit yes",
                "run the same command with --yes",
            )
        fields = [(k, v.replace("{file}", self._file)) for k, v in form.fixed]
        fields += [(field, self._value(var)) for field, var, _n in form.personal if self._value(var)]
        fields.append((form.agree_field, "on"))
        pacer.wait(form.action)
        reply = self._poster(form.action, urllib.parse.urlencode(fields).encode("ascii"))
        reply.body.close()
        if reply.status >= 400:
            raise LibError(
                f"{form.action}: HTTP {reply.status}", "the guest form was not accepted; nothing was stored"
            )
        self.sent = True
        return True


def preflight(
    name: str,
    source: Source,
    url: str,
    opener: Opener,
    pacer: Pacer,
    guest: GuestSignIn | None = None,
    out: Callable[[str], None] = lambda _text: None,
) -> Preflight:
    """Read robots.txt, then `HEAD` the URL. Refuse a wall; report the size and type of a PDF."""
    _robots_allows(opener, pacer, url)
    pacer.wait(url)
    reply = opener("HEAD", url)
    reply.body.close()
    if (
        guest is not None
        and reply.status == 200
        and reply.headers.get("content-type", "").lower().startswith("text/html")
        and guest.sign_in(opener, pacer, url, out)
    ):
        pacer.wait(url)
        reply = opener("HEAD", url)
        reply.body.close()
        if reply.headers.get("content-type", "").lower().startswith("text/html") and source.form is not None:
            pacer.rejected_forms.add(source.form.action)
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
        # Some servers leave the size out of a HEAD answer: ask for the headers of a GET and read no body.
        pacer.wait(reply.final_url)
        probe = opener("GET", reply.final_url)
        probe.body.close()
        check_url(probe.final_url, source.hosts)
        if probe.status == 200 and probe.headers.get("content-type", "").split(";")[0].strip().lower() in PDF_TYPES:
            length = probe.headers.get("content-length", "").strip()
    if not length.isdigit() and source.max_bytes is None:
        raise LibError(
            f"{url}: the publisher did not report a size",
            "nothing was downloaded: a size must be shown before you confirm",
        )
    if reply.final_url != url:
        _robots_allows(opener, pacer, reply.final_url)
    if not length.isdigit():
        return Preflight(reply.final_url, None, content_type, min(source.max_bytes or 0, MAX_BYTES))
    return Preflight(reply.final_url, int(length), content_type)


def describe(source: Source, url: str, pre: Preflight) -> str:
    size = (
        f"{pre.size:,} bytes"
        if pre.size is not None
        else f"not reported by the publisher (it sends the file in chunks); at most {pre.cap:,} bytes are accepted"
    )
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
    pacer.wait(url)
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
                if (
                    size > MAX_BYTES
                    or (pre.size is None and size > pre.cap)
                    or (pre.size is not None and size > pre.size)
                ):
                    raise LibError(
                        f"{url} sent more than the {pre.size or pre.cap} bytes allowed", "nothing was stored"
                    )
                digest.update(chunk)
                out.write(chunk)
        if head != b"%PDF-" and size:
            raise LibError(f"{url} did not send a PDF", "it may be a page behind a login; nothing was stored")
        if size == 0 or (pre.size is not None and size != pre.size):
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


def _no_post(url: str, data: bytes) -> Reply:
    raise LibError(f"{url}: no way to submit a form was supplied", "")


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
    poster: Poster | None = None,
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
    if opener is None:
        opener, real_poster = urllib_session(source.hosts)
        poster = poster or real_poster
    pacer = pacer or Pacer()
    with _locked(home):
        return _fetch_locked(
            spec,
            home,
            source,
            chosen,
            yes,
            opener,
            poster or _no_post,
            pacer,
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
    poster: Poster,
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
    guest = (
        GuestSignIn(source.form, poster, os.environ if environ is None else environ, yes, source.file_name)
        if source.form is not None
        else None
    )

    def check(target: str) -> None:
        _robots_allows(opener, pacer, target)
        pacer.pace_redirect(target)

    with checking_redirects(check):
        return _ask_and_store(spec, home, source, chosen, yes, opener, pacer, guest, interactive, ask, out, environ)


def _ask_and_store(
    spec: LocalPdfSpec,
    home: Path,
    source: Source,
    chosen: str,
    yes: bool,
    opener: Opener,
    pacer: Pacer,
    guest: GuestSignIn | None,
    interactive: bool | None,
    ask: Callable[[str], str],
    out: Callable[[str], None],
    environ: Mapping[str, str] | None,
) -> int:
    dest = home / source.file_name
    pre = preflight(spec.name, source, chosen, opener, pacer, guest, out)
    out(describe(source, chosen, pre))
    if not yes:
        tty = sys.stdin.isatty() if interactive is None else interactive
        if not tty:
            raise LibError(
                "nothing was downloaded: a download needs your explicit yes",
                "read the file name, source and size above; to download, run the same command with --yes",
            )
        try:
            answer = ask("download this file? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            raise LibError("nothing was downloaded: you did not answer yes", "")
    size, sha256 = _download(opener, pacer, pre.url, pre, dest)
    _record(home, source, pre.url, size, sha256)
    done = store.import_file(spec, home, dest, environ=environ)
    out(f"stored {dest.name}: {size:,} bytes, sha256 {sha256}")
    out(f"imported {spec.name}:{done.doc} ({done.label}): {done.sections} sections from {done.pages} pages")
    return 0


def run_fetch_all(
    spec: LocalPdfSpec,
    home: Path,
    *,
    yes: bool = False,
    opener: Opener | None = None,
    poster: Poster | None = None,
    pacer: Pacer | None = None,
    out: Callable[[str], None] = _stdout,
    environ: Mapping[str, str] | None = None,
) -> int:
    """Every fetchable source, in one process: one session (a guest sign-in is made once), one `robots.txt` read per
    host, one request a second. A file already in the home is skipped; a refusal or failure of one does not stop the
    others. Returns 0 only if every one is done."""
    terms.require_accepted(spec.terms, home, f"the {spec.name} fetch", environ)
    wanted = [s for s in spec.sources if not s.refusal and s.url]
    if not wanted:
        raise LibError(
            f"the {spec.name} collection has no source that can be fetched",
            f"primarysource {spec.name} import <file>",
        )
    if opener is None:
        opener, real_poster = urllib_session(tuple(sorted({h for s in wanted for h in s.hosts})))
        poster = poster or real_poster
    pacer = pacer or Pacer()
    problems: list[str] = []
    for source in wanted:
        dest = home / source.file_name
        if dest.exists():
            try:
                _import_if_fetched(spec, home, dest, out, environ)
                out(f"{source.key}: {source.file_name} is already in {home}; skipped")
            except LibError as exc:
                problems.append(source.key)
                out(f"{source.key}: {exc.as_text()}")
            continue
        try:
            run_fetch(
                spec,
                home,
                source.key,
                yes=yes,
                opener=opener,
                poster=poster,
                pacer=pacer,
                interactive=False,
                out=out,
                environ=environ,
            )
        except LibError as exc:
            problems.append(source.key)
            out(f"{source.key}: {exc.as_text()}")
    out(
        f"{len(wanted) - len(problems)} of {len(wanted)} done"
        + (f"; not done: {', '.join(problems)}" if problems else "")
    )
    return 1 if problems else 0


def _import_if_fetched(
    spec: LocalPdfSpec, home: Path, dest: Path, out: Callable[[str], None], environ: Mapping[str, str] | None
) -> None:
    """Import a file an earlier fetch stored but could not import. A file the owner put there is left alone."""
    fetched = _manifest(home).get("files", {}).get(dest.name)
    if fetched is None:
        return
    documents = store.read_record(home)["documents"].values()
    if any(entry.get("sha256") == fetched.get("sha256") for entry in documents):
        return
    with _locked(home):
        done = store.import_file(spec, home, dest, environ=environ)
    out(f"imported {spec.name}:{done.doc} ({done.label}): {done.sections} sections from {done.pages} pages")


class _locked:
    """Create the home if need be, then hold its import lock for the whole fetch, requests included."""

    def __init__(self, home: Path) -> None:
        home.mkdir(parents=True, exist_ok=True)
        self._lock = bulk_lock(home, "import")

    def __enter__(self) -> object:
        return self._lock.__enter__()

    def __exit__(self, *exc: Any) -> bool | None:
        return self._lock.__exit__(*exc)
