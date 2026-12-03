"""The bounded grep: a time budget and a match budget, over invented text."""

from __future__ import annotations

import re
import time

import pytest

from primarysource.errors import LibError
from primarysource.grepbound import grep_bounded

TEXTS = ["alpha gadget", "beta", "gamma gadget gadget", "delta", "epsilon gadget"]


def test_every_match_is_reported_in_input_order_with_its_span() -> None:
    result = grep_bounded(TEXTS, "gadget", seconds=30)
    assert result.complete and result.partial == ""
    assert [(m.index, TEXTS[m.index][m.start : m.end]) for m in result.matches] == [
        (0, "gadget"),
        (2, "gadget"),
        (4, "gadget"),
    ]
    assert result.matches[1].start == 6, "the first match in a text, not the last"


def test_the_match_budget_stops_the_scan_and_says_so() -> None:
    result = grep_bounded(TEXTS, "gadget", seconds=30, max_matches=2)
    assert [m.index for m in result.matches] == [0, 2]
    assert not result.complete and "stopped at 2 matches" in result.partial


def test_a_pattern_that_backtracks_forever_is_cut_off_at_the_time_budget() -> None:
    texts = ["gadget here", "a" * 40 + "b", "gadget after"]
    started = time.monotonic()
    result = grep_bounded(texts, "gadget|(a+)+$", seconds=1.0)
    assert time.monotonic() - started < 15, "the caller got control back"
    assert not result.complete and result.partial.startswith("grep stopped after 1s")
    assert [m.index for m in result.matches] == [0], "what arrived before the stall is kept"


def test_no_matches_in_a_finished_scan_is_complete_and_empty() -> None:
    result = grep_bounded(TEXTS, "zebra", seconds=30)
    assert result.matches == () and result.complete


def test_flags_apply() -> None:
    assert grep_bounded(["GADGET"], "gadget", seconds=30).complete
    assert grep_bounded(["GADGET"], "gadget", flags=0, seconds=30).matches == ()
    assert grep_bounded(["GADGET"], "gadget", flags=re.IGNORECASE, seconds=30).matches[0].end == 6


def test_a_bad_pattern_or_budget_is_refused_with_a_hint_before_anything_runs() -> None:
    with pytest.raises(LibError) as bad:
        grep_bounded(TEXTS, "(unclosed")
    assert "not a regular expression" in str(bad.value) and bad.value.hint
    with pytest.raises(LibError, match="seconds"):
        grep_bounded(TEXTS, "x", seconds=0)
    with pytest.raises(LibError, match="max_matches"):
        grep_bounded(TEXTS, "x", max_matches=0)
