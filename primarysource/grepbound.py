"""A regular-expression scan with a time budget and a match budget.

`re` cannot be interrupted: a pattern that backtracks catastrophically holds the interpreter until it finishes,
and a thread cannot be killed. The scan therefore runs in a child process that streams each match back; when the
time is up the parent terminates the child and reports what had arrived, marked partial. A tool that greps with a
caller's pattern cannot hang on it.
"""

from __future__ import annotations

import multiprocessing
import re
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from multiprocessing.connection import Connection

from .errors import LibError

DEFAULT_SECONDS = 5.0


@dataclass(frozen=True)
class Match:
    """Item `index` of the input matched at text[start:end]."""

    index: int
    start: int
    end: int


@dataclass(frozen=True)
class GrepResult:
    matches: tuple[Match, ...]
    complete: bool
    reason: str = ""

    @property
    def partial(self) -> str:
        """The `partial:` footer value, or "" when the scan finished."""
        return "" if self.complete else self.reason


def compile_pattern(pattern: str, flags: int = re.IGNORECASE) -> re.Pattern[str]:
    try:
        return re.compile(pattern, flags)
    except re.error as error:
        raise LibError(f"{pattern!r} is not a regular expression: {error}", "escape the special characters") from None


def _scan(texts: Sequence[str], pattern: str, flags: int, send: Connection) -> None:
    compiled = re.compile(pattern, flags)
    for index, text in enumerate(texts):
        found = compiled.search(text)
        if found:
            send.send((index, found.start(), found.end()))
    send.send(None)
    send.close()


def grep_bounded(
    texts: Iterable[str],
    pattern: str,
    *,
    flags: int = re.IGNORECASE,
    seconds: float = DEFAULT_SECONDS,
    max_matches: int | None = None,
) -> GrepResult:
    """The first match in each text, in input order, until the texts end, `max_matches` are found or `seconds` pass.

    An invalid pattern raises LibError before anything starts. When a budget stops the scan the result is not
    complete and `reason` says which one.
    """
    compile_pattern(pattern, flags)
    if seconds <= 0:
        raise LibError(f"seconds={seconds} is not positive", "pass a time budget of at least a fraction of a second")
    if max_matches is not None and max_matches < 1:
        raise LibError(f"max_matches={max_matches} is not positive", "omit it for no limit")
    items = list(texts)
    context = multiprocessing.get_context("spawn")
    receive, send = context.Pipe(duplex=False)
    child = context.Process(target=_scan, args=(items, pattern, flags, send), daemon=True)
    deadline = time.monotonic() + seconds
    found: list[Match] = []
    complete, reason = False, ""
    child.start()
    send.close()
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not receive.poll(remaining):
                reason = (
                    f"grep stopped after {seconds:g}s; {len(found)} matches found so far, the rest was not searched"
                )
                break
            try:
                message = receive.recv()
            except EOFError:
                reason = "the search process ended without finishing"
                break
            if message is None:
                complete = True
                break
            found.append(Match(*message))
            if max_matches is not None and len(found) >= max_matches:
                reason = f"grep stopped at {max_matches} matches; the rest was not searched"
                break
    finally:
        receive.close()
        if child.is_alive():
            child.terminate()
        child.join(5)
    return GrepResult(tuple(found), complete, reason)
