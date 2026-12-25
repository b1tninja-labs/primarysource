"""The polite transport of the ethertypes importer: robots.txt, pacing, a body ceiling, no redirects.

Two hosts, https only, named in `HOSTS`. Before the first request to a host the importer reads that host's
`/robots.txt` (RFC 9309, `robots.py`): a 4xx answer other than 401, 403 or 429 means no rules, a 200 is parsed and
the path must be allowed for this program's agent token (`AGENT`), and any other answer or an unreachable host means
"do not crawl", never "go ahead". 401, 403 and 429 are stricter than the RFC, as in `fetch.Fetcher`: a host that
refuses the robots.txt request is refusing automated clients. A `Crawl-delay` the file asks for raises the spacing,
and one over `MAX_CRAWL_WAIT` refuses the host. Requests are
paced (`MIN_INTERVAL` between any two, robots.txt included), the User-Agent names
the program and its version, and a body over `MAX_BYTES` is refused, not truncated.

The transport is a parameter, so tests inject one; the default uses `urllib`.
"""

from __future__ import annotations

import math
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from primarysource import __version__
from primarysource.errors import LibError
from primarysource.robots import RobotRules, parse_robots

AGENT = "primarysource"
USER_AGENT = f"{AGENT}/{__version__} (+https://github.com/b1tninja-labs/primarysource; local copy of a registry file)"
HOSTS = ("standards-oui.ieee.org", "www.iana.org")
MIN_INTERVAL = 5.0
MAX_CRAWL_WAIT = 86_400.0  # a day; `time.sleep` overflows on the far longer values a file can write
MAX_BYTES = 8_000_000
MAX_ROBOTS_BYTES = 512_000


@dataclass(frozen=True, slots=True)
class Response:
    status: int
    headers: Mapping[str, str]
    body: bytes


Transport = Callable[[str, Mapping[str, str]], Response]
"""`transport(url, request_headers) -> Response`. It must not follow redirects and must bound the body."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


def check_url(url: str, hosts: tuple[str, ...] = HOSTS) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in hosts:
        raise LibError(f"refusing to fetch {url!r}", f"https only, and only from {', '.join(hosts)}")


def urllib_transport(url: str, headers: Mapping[str, str]) -> Response:
    """The default transport: one GET to a listed https host, no redirects, body capped at MAX_BYTES + 1."""
    check_url(url)
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, headers=dict(headers))  # noqa: S310 - https and a listed host (check_url)
    try:
        with opener.open(request, timeout=60) as reply:
            return Response(reply.status, {k.lower(): v for k, v in reply.headers.items()}, reply.read(MAX_BYTES + 1))
    except urllib.error.HTTPError as exc:
        return Response(exc.code, {k.lower(): v for k, v in exc.headers.items()}, b"")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LibError(f"could not reach {url}: {exc}", "check the network and try again") from exc


@dataclass(slots=True)
class Pacer:
    """Spaces requests at least `interval` seconds apart, and robots.txt rules per host."""

    transport: Transport = urllib_transport
    interval: float = MIN_INTERVAL
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    requests: int = 0
    _last: float | None = None
    _robots: dict[str, RobotRules] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.interval < MIN_INTERVAL:
            raise LibError(
                f"an interval under {MIN_INTERVAL:g} seconds is refused", "the sources are fetched politely"
            )

    def _get(self, url: str, headers: Mapping[str, str]) -> Response:
        if self._last is not None:
            wait = self.interval - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        self._last = self.clock()
        self.requests += 1
        return self.transport(url, headers)

    def _rules(self, host: str) -> RobotRules:
        """The host's parsed robots.txt, empty when it has none (a 4xx answer other than 401, 403 or 429). Refuses on
        those three, on any other answer that is not 200, an unreachable host or a body too large to be a robots
        file."""
        if host in self._robots:
            return self._robots[host]
        url = f"https://{host}/robots.txt"
        reply = self._get(url, {"User-Agent": USER_AGENT, "Accept": "text/plain"})
        if 400 <= reply.status < 500 and reply.status not in (401, 403, 429):
            rules = RobotRules()
        elif reply.status == 200:
            if len(reply.body) > MAX_ROBOTS_BYTES:
                raise LibError(
                    f"{url} is over {MAX_ROBOTS_BYTES:,} bytes", "this is not a robots file; nothing fetched"
                )
            text = reply.body.decode("utf-8", errors="replace")
            rules = parse_robots(text, token=AGENT, max_delay=math.inf)
        else:
            raise LibError(
                f"{url} answered HTTP {reply.status}, so crawling {host} is not allowed",
                "try again later; nothing was fetched",
            )
        self._robots[host] = rules
        return rules

    def fetch(self, url: str, headers: Mapping[str, str] | None = None) -> Response:
        """GET `url` once after checking robots.txt for its host. A disallowed path is a `LibError`."""
        check_url(url)
        parts = urlsplit(url)
        host = parts.hostname or ""
        rules = self._rules(host)
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        if not rules.allows(target):
            raise LibError(f"{host}/robots.txt disallows {parts.path} for {AGENT}", "nothing was fetched")
        if rules.crawl_delay > MAX_CRAWL_WAIT:
            raise LibError(
                f"{host}/robots.txt asks for {rules.crawl_delay:g} seconds between requests", "nothing was fetched"
            )
        if rules.crawl_delay > self.interval:
            self.interval = rules.crawl_delay
        sent = {"User-Agent": USER_AGENT, "Accept": "text/plain", **(headers or {})}
        reply = self._get(url, sent)
        if len(reply.body) > MAX_BYTES:
            raise LibError(f"{url} is over {MAX_BYTES:,} bytes", "the size ceiling refused it; nothing was written")
        return reply
