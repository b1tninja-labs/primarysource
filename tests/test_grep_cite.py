"""The bounded regex scan (`primarysource/grep.py`) and the cite skeleton (`primarysource/cite.py`)."""

from __future__ import annotations

import re

import pytest

from primarysource import grep as bounded
from primarysource.cite import cite_result, cited_units
from primarysource.errors import LibError
from primarysource.model import span_hash


def test_a_nested_quantifier_is_refused_with_a_rewrite() -> None:
    for bad in ("(a+)+$", r"(\w*)*x", "(?:ab*)*c", "(x{2,})+"):
        with pytest.raises(LibError) as raised:
            bounded.compile_pattern(bad)
        assert raised.value.hint, bad


def test_a_repeated_alternation_is_refused() -> None:
    with pytest.raises(LibError):
        bounded.compile_pattern("(a|ab)*c")


def test_ordinary_patterns_compile_and_ignore_case_by_default() -> None:
    assert bounded.compile_pattern(r"gad(?:get)?s?\b").search("A GADGET here")
    assert bounded.compile_pattern(r"(ab)+c").search("ababc")
    assert bounded.compile_pattern(r"\(a+\)+").search("(aa)")


def test_a_long_or_malformed_pattern_is_a_lib_error() -> None:
    with pytest.raises(LibError):
        bounded.compile_pattern("a" * (bounded.MAX_PATTERN_CHARS + 1))
    with pytest.raises(LibError) as raised:
        bounded.compile_pattern("(unclosed")
    assert "not a regular expression" in raised.value.message


def test_the_scan_yields_matches_and_counts_units() -> None:
    state = bounded.GrepScan()
    units = ["alpha", "beta gadget", "gamma", "gadget again"]
    found = list(bounded.scan(units, re.compile("gadget"), str, state))
    assert [unit for unit, _ in found] == ["beta gadget", "gadget again"]
    assert state.scanned == 4 and state.stopped == "" and state.note() == ""


def test_the_deadline_stops_the_scan_between_units_and_says_so() -> None:
    ticks = iter(range(100))
    state = bounded.GrepScan()
    units = [f"unit {n} gadget" for n in range(10)]
    found = list(bounded.scan(units, re.compile("gadget"), str, state, seconds=3, clock=lambda: float(next(ticks))))
    assert 0 < len(found) < 10
    assert state.stopped and state.scanned == len(found)
    assert f"after {state.scanned} units" in state.note()


def test_a_long_unit_is_capped_and_counted() -> None:
    state = bounded.GrepScan()
    text = "x" * 100 + "needle"
    assert list(bounded.scan([text], re.compile("needle"), str, state, max_unit_chars=50)) == []
    assert state.truncated == 1 and "longer than the cap" in state.note()


def test_cited_units_picks_one_unit_or_names_the_range() -> None:
    assert cited_units(["a", "b"], None, "x§1", "block") == ("a", "b")
    assert cited_units(["a", "b"], 2, "x§1¶2", "block") == ("b",)
    with pytest.raises(LibError) as raised:
        cited_units(["a", "b"], 3, "x§1¶3", "block")
    assert "2 blocks" in raised.value.message and raised.value.hint == "use ¶1 to ¶2"
    with pytest.raises(LibError):
        cited_units(["a"], 0, "x§1¶0", "block")


def test_cite_result_is_label_then_cite_unit_span_in_order() -> None:
    out = cite_result("demo:d§1¶2", "Demo, section 1 ¶2", ["one", "two"], unit="block")
    assert (
        out
        == f"demo:d§1¶2\n\ncite: Demo, section 1 ¶2\nunit: block\nspan: {span_hash('one' + chr(10) * 2 + 'two')}\n"
    )
    single = cite_result("l", "c", ["one"], unit="sentence", joiner="\n")
    assert f"span: {span_hash('one')}" in single
