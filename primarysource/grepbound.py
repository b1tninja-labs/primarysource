"""A regular-expression scan with a time budget and a match budget.

`re` cannot be interrupted: a pattern that backtracks catastrophically holds the interpreter until it finishes,
and a thread cannot be killed. The scan therefore runs in a child process that streams each match back; when the
time is up the parent terminates the child and reports what had arrived, marked partial. A tool that greps with a
caller's pattern cannot hang on it.

Starting that child costs a new interpreter, which takes seconds on a loaded machine. The time budget is for the
search, so its clock starts when the child says it is ready; the start has a limit of its own.
"""

from __future__ import annotations

import contextlib
import multiprocessing
import re
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from multiprocessing.connection import Connection

from .errors import LibError

DEFAULT_SECONDS = 5.0
STARTUP_SECONDS = 60.0
_READY = "ready"
_NOTHING_MORE = "nothing more"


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
    searched_seconds: float = 0.0
    """Time from the search process being ready to the scan ending; its startup is not in it."""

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
    send.send(_READY)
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

    `seconds` is counted from when the search process is ready, so the whole call takes at most that plus
    STARTUP_SECONDS. An invalid pattern raises LibError before anything starts, and a search process that is not
    ready within STARTUP_SECONDS raises it too. When a budget stops the scan the result is not complete and
    `reason` says which one.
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
    found: list[Match] = []
    complete, reason = False, ""
    child.start()
    send.close()
    try:
        if not receive.poll(STARTUP_SECONDS):
            raise LibError(
                f"the search process did not start within {STARTUP_SECONDS:g}s; nothing was searched",
                "the machine is very busy; try again",
            )
        started = time.monotonic()
        deadline = started + seconds
        with contextlib.suppress(EOFError):
            receive.recv()  # _READY; a child that died instead leaves EOF, which the loop reports
        expired = False
        while True:
            try:
                if not expired:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not receive.poll(remaining):
                        # Stop the search, then read what it had already sent: this process may be the late one.
                        expired = True
                        child.terminate()
                        child.join(5)
                message = _NOTHING_MORE if expired and not receive.poll(0) else receive.recv()
            except (EOFError, OSError):  # the child is gone and the pipe is empty, or it was stopped mid-message
                message = _NOTHING_MORE
            if message == _NOTHING_MORE:
                reason = (
                    f"grep stopped after {seconds:g}s; {len(found)} matches found so far, the rest was not searched"
                    if expired
                    else "the search process ended without finishing"
                )
                break
            if message is None:
                complete = True
                break
            found.append(Match(*message))
            if max_matches is not None and len(found) >= max_matches:
                reason = f"grep stopped at {max_matches} matches; the rest was not searched"
                break
        searched = time.monotonic() - started
    finally:
        receive.close()
        if child.is_alive():
            child.terminate()
        child.join(5)
    return GrepResult(tuple(found), complete, reason, searched)
