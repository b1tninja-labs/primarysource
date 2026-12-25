"""The bounded grep: a time budget and a match budget, over invented text."""

from __future__ import annotations

import multiprocessing
import re
import time
from types import SimpleNamespace

import pytest

from primarysource import grepbound
from primarysource.errors import LibError
from primarysource.grepbound import STARTUP_SECONDS, grep_bounded

TEXTS = ["alpha gadget", "beta", "gamma gadget gadget", "delta", "epsilon gadget"]


def _arrive_late(text: str, delay: float) -> str:
    time.sleep(delay)
    return text


class _LateText(str):
    """A text that holds up the search process while it is being received, before the search begins: a slow start
    made on purpose, without loading the machine."""

    delay: float

    def __new__(cls, text: str, delay: float) -> _LateText:
        made = super().__new__(cls, text)
        made.delay = delay
        return made

    def __reduce__(self) -> tuple[object, tuple[str, float]]:
        return _arrive_late, (str(self), self.delay)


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
    # The second text never finishes, so the budget only decides how long the ready search process has to get
    # through the first. On a loaded machine it can go unscheduled for more than a second.
    result = grep_bounded(texts, "gadget|(a+)+$", seconds=10.0)
    assert 9.9 <= result.searched_seconds < 25, "the caller got control back at the budget, not before"
    assert not multiprocessing.active_children(), "the runaway search was stopped, not left behind"
    assert not result.complete and result.partial.startswith("grep stopped after 10s")
    assert [m.index for m in result.matches] == [0], "what arrived before the stall is kept"


def test_matches_already_sent_are_kept_when_the_caller_resumes_after_the_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    readings: list[float] = []

    def clock() -> float:
        # The first reading starts the budget. Before the next, the search finishes and the budget passes, as when
        # this process is not scheduled for a while.
        if readings:
            for child in multiprocessing.active_children():
                child.join(STARTUP_SECONDS)
        readings.append(100.0 if readings else 0.0)
        return readings[-1]

    monkeypatch.setattr(grepbound, "time", SimpleNamespace(monotonic=clock))
    result = grep_bounded(TEXTS, "gadget", seconds=1.0)
    assert result.complete and [m.index for m in result.matches] == [0, 2, 4]


def test_the_time_budget_does_not_pay_for_starting_the_search_process() -> None:
    result = grep_bounded([_LateText("a gadget", 3.0)], "gadget", seconds=2.0)
    assert result.complete and [m.index for m in result.matches] == [0]
    assert result.searched_seconds < 3.0, "the late start is not counted as search time"


def test_a_search_process_that_never_gets_ready_is_an_error_not_a_hang(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(grepbound, "STARTUP_SECONDS", 0.5)
    with pytest.raises(LibError, match="did not start within 0.5s") as stuck:
        grep_bounded([_LateText("a gadget", 3600.0)], "gadget", seconds=30)
    assert stuck.value.hint
    assert not multiprocessing.active_children()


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
