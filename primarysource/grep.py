"""A regular-expression search over text units that cannot hang a tool for long.

Python's `re` cannot be interrupted: one `search` call on a pathological pattern and input runs to the end, and a
thread cannot be killed from outside. A worker process could be killed, but it must be spawned (not forked) on
Windows and macOS, the units would have to be pickled across, and the cost per call is tens of milliseconds, all
for a tool that normally answers in a few. So the bound is built from parts that work the same everywhere:

1. the pattern is bounded: a length cap, and the shapes that cause exponential backtracking in practice (a
   quantified group whose body ends in a quantifier, such as `(a+)+` or `(\\w*)*`, and a quantified group
   holding an alternation, such as `(a|ab)*`) are refused with a `LibError` that says how to rewrite it. The
   check is a cheap textual one and is not a proof: it misses some bad patterns and refuses a few harmless ones;
2. the input is bounded per unit: a unit longer than `max_unit_chars` is searched only in its first
   `max_unit_chars` characters, and the result counts the units this happened to, so one huge clause cannot
   make a single `search` call long;
3. a wall-clock deadline is checked between units, so a scan of many units stops at the deadline and the result
   says so (`GrepScan.stopped`), with the number of units scanned.

What remains is one catastrophic backtrack inside a single capped unit that slipped past the shape check; the
cap keeps that bounded by the unit size but cannot make it zero. A caller that must withstand hostile patterns
should run the tool in its own process.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

from primarysource.errors import LibError

MAX_PATTERN_CHARS = 300
MAX_UNIT_CHARS = 50_000
DEFAULT_SECONDS = 2.0

# A group whose last element is a quantified atom and which is itself quantified: (a+)+  (\w*)*  (x{2,})*
_NESTED = re.compile(r"\((?:\?:)?(?:[^()\\]|\\.)*(?:[+*]|\{\d+,\d*\})\)(?:[+*]|\{\d+,\d*\})")
# A quantified group that contains an alternation: (a|ab)*
_ALTERNATED = re.compile(r"\((?:\?:)?(?:[^()\\]|\\.)*\|(?:[^()\\]|\\.)*\)(?:[+*]|\{\d+,\d*\})")


def compile_pattern(
    pattern: str, flags: int = re.IGNORECASE, *, max_chars: int = MAX_PATTERN_CHARS
) -> re.Pattern[str]:
    """`re.compile` for a pattern a caller typed, refusing what is too long or shaped to backtrack without end.

    Raises `LibError` (with a hint naming the rewrite) for a bad expression, a pattern over `max_chars`, a
    quantified group ending in a quantifier, or a quantified group with an alternation inside.
    """
    if len(pattern) > max_chars:
        raise LibError(
            f"the pattern is {len(pattern)} characters; the limit is {max_chars}", "search for a shorter phrase"
        )
    if _NESTED.search(pattern):
        raise LibError(
            f"{pattern!r} nests a quantifier inside a quantified group, which can backtrack without end",
            "write (?:x)+ as x+, or put a literal between the two quantifiers",
        )
    if _ALTERNATED.search(pattern):
        raise LibError(
            f"{pattern!r} repeats a group that holds an alternation, which can backtrack without end",
            "move the repetition inside the alternatives or run one search per alternative",
        )
    try:
        return re.compile(pattern, flags)
    except re.error as error:
        raise LibError(
            f"{pattern!r} is not a regular expression: {error}", "escape punctuation with a backslash"
        ) from None


@dataclass
class GrepScan:
    """The state of one bounded scan, read after (or while) iterating `scan`."""

    scanned: int = 0
    truncated: int = 0
    stopped: str = ""
    capped_units: list[str] = field(default_factory=list)

    def note(self) -> str:
        """One line for the `partial:` footer, or "" when the scan covered every unit in full."""
        parts = []
        if self.stopped:
            parts.append(f"{self.stopped} after {self.scanned} units; the rest were not searched")
        if self.truncated:
            parts.append(f"{self.truncated} units longer than the cap were searched only in their first part")
        return " | ".join(parts)


def scan[T](
    units: Iterable[T],
    pattern: re.Pattern[str],
    text_of: Callable[[T], str],
    state: GrepScan,
    *,
    seconds: float = DEFAULT_SECONDS,
    max_unit_chars: int = MAX_UNIT_CHARS,
    clock: Callable[[], float] = time.monotonic,
) -> Iterator[tuple[T, re.Match[str]]]:
    """Yield (unit, first match) for each unit whose text matches, checking the deadline before each unit.

    `state` is filled in as the scan goes: `scanned` counts units examined, `truncated` those over
    `max_unit_chars`, and `stopped` says why the scan ended early ("" if it did not). The deadline is checked
    only between units, never inside one search (see the module docstring).
    """
    deadline = clock() + seconds
    for unit in units:
        if clock() > deadline:
            state.stopped = f"stopped at the {seconds:g}-second limit"
            return
        text = text_of(unit)
        if len(text) > max_unit_chars:
            text = text[:max_unit_chars]
            state.truncated += 1
        state.scanned += 1
        match = pattern.search(text)
        if match:
            yield unit, match
