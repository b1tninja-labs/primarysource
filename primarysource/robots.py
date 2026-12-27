"""`robots.txt` rules as RFC 9309 reads them, for `fetch.Fetcher` and `primarysource manual`.

Every group that names the caller's token (`ROBOTS_TOKEN` unless it says) is combined into one; only when none does,
every `*` group is (§2.2.1). Among the rules that match, the longest wins and Allow wins a tie, with `*` and a final
`$` as patterns (§2.2.2, §2.2.3).

The standard library's `urllib.robotparser` is not used: it keeps the first `*` group only, takes the first rule
that matches and reads `*` and `$` in a path as ordinary characters.

`Crawl-delay` is not part of the RFC. It is read for callers that pace by it. As another record it must not interfere
with the RFC's own (§2.2.4), so it does not end a group's `User-agent` lines: the agents above and below it share the
rules that follow, even across a blank line, which can close a site more widely than its author meant. The delay is
the group's (the longest it states); before the first `User-agent` line it belongs to no group and is ignored.
"""

from __future__ import annotations

import math
import re
import urllib.parse
from dataclasses import dataclass

__all__ = ["MAX_CRAWL_DELAY", "ROBOTS_TOKEN", "RobotRules", "parse_robots"]

ROBOTS_TOKEN = "primarysource-importer"  # noqa: S105 - a robots.txt product token, not a secret
"""The product token the User-Agent starts with, which is what a robots.txt group is matched against."""
MAX_CRAWL_DELAY = 60.0
"""A longer `Crawl-delay` than this is read as this: a robots.txt cannot park the importer for a day."""

_SAFE = "".join(chr(c) for c in range(33, 127))
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


@dataclass(frozen=True, slots=True)
class RobotRules:
    """The combined rules that apply to `ROBOTS_TOKEN`, each `(allow, path pattern)`."""

    rules: tuple[tuple[bool, str], ...] = ()
    crawl_delay: float = 0.0

    def allows(self, target: str) -> bool:
        """Whether `target`, a path with its query, may be requested. Both sides are compared as percent-encoded
        octets, and a rule's length is its length in that form. `/robots.txt` is always allowed."""
        # `*` and `$` are pattern characters, so a rule writes a literal one encoded (§2.2.3): encode the path's too
        wanted = _octets(target).replace("*", "%2A").replace("$", "%24")
        if wanted == "/robots.txt":
            return True
        best, allowed = -1, True
        for allow, pattern in self.rules:
            if not pattern:
                continue
            encoded = _octets(pattern)
            if (len(encoded), allow) > (best, allowed) and _matches(encoded, wanted):
                best, allowed = len(encoded), allow
        return allowed


def _escape(match: re.Match[str]) -> str:
    char = chr(int(match.group(1), 16))
    return char if char in _UNRESERVED else match.group().upper()


def _octets(text: str) -> str:
    """Percent-encode what is not printable ASCII, decode an encoded unreserved character, and upper-case the hex of
    what stays encoded."""
    return urllib.parse.quote(re.sub(r"%([0-9a-fA-F]{2})", _escape, text), safe=_SAFE)


def _matches(pattern: str, target: str) -> bool:
    """Whether `pattern` matches `target` from its first octet. Searched piece by piece, not compiled to a regular
    expression: a host's file with many `*` must not make the match backtrack."""
    anchored = pattern.endswith("$")
    first, *rest = (pattern[:-1] if anchored else pattern).replace("$", "%24").split("*")
    if not target.startswith(first):
        return False
    at = len(first)
    if not rest:
        return not anchored or at == len(target)
    for piece in rest[:-1]:
        found = target.find(piece, at)
        if found < 0:
            return False
        at = found + len(piece)
    last = rest[-1]
    if anchored:
        return len(target) - len(last) >= at and target.endswith(last)
    return target.find(last, at) >= 0


def parse_robots(text: str | None, *, token: str = ROBOTS_TOKEN, max_delay: float = MAX_CRAWL_DELAY) -> RobotRules:
    """The rules that bind us. No robots.txt (`None`) leaves everything open (RFC 9309 §2.3.1.3). `token` is the
    caller's product token, in lower case; `max_delay` is the longest `Crawl-delay` it is read as."""
    if text is None:
        return RobotRules()
    groups: list[tuple[list[str], list[tuple[bool, str]], float]] = []
    agents: list[str] = []
    rules: list[tuple[bool, str]] = []
    delay = 0.0
    open_group = False
    # not `splitlines`, which also breaks at form feeds and U+2028 and would turn part of a comment into a rule
    for raw in re.split(r"\r\n|\r|\n", text.lstrip("\ufeff")):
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
        elif key == "crawl-delay" and agents:
            try:
                asked = float(value)
            except ValueError:
                continue
            if math.isfinite(asked):
                delay = max(delay, min(asked, max_delay))
    if agents:
        groups.append((agents, rules, delay))
    named = [g for g in groups if token in g[0]]
    chosen = named or [g for g in groups if "*" in g[0]]
    if not chosen:
        return RobotRules()
    return RobotRules(tuple(r for g in chosen for r in g[1]), max(g[2] for g in chosen))
